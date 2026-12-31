#!/usr/bin/env python3
"""Puerta tecnica de MP4: video decodificado + loudness/true peak. No modifica fuente."""
from __future__ import annotations
import json, math, os, pathlib, re, select, shutil, subprocess, tempfile, time
from typing import BinaryIO

CONFIG = {
    "sample_fps": 30, "sample_width_px": 96,
    "black_luma_max": 16, "white_luma_min": 250,
    "extreme_pixel_ratio": 0.995, "max_black_or_white_run_s": 0.30,
    "freeze_mean_abs_diff_max": 0.0015, "max_freeze_run_s": 1.50,
    "transient_jump_mean_abs_diff_min": 0.18,
    "transient_jump_return_diff_max": 0.08,
    "abrupt_jump_neighbor_diff_max": 0.08,
    "scene_boundary_tolerance_s": 0.20,
    "loudness_min_lufs": -19.0, "loudness_max_lufs": -14.0,
    "true_peak_max_dbtp": -1.0, "subprocess_timeout_s": 300,
    "timeout_min_s": 60, "timeout_max_s": 1800, "black_mean_luma_max": 20,
    "max_reported_events_per_kind": 50,
}

class TechnicalQAError(RuntimeError):
    pass

def _float(value, default=None):
    try: n = float(value)
    except (TypeError, ValueError): return default
    return n if math.isfinite(n) else default

def _fraction(value):
    if not value or value == "0/0": return None
    try:
        a, b = str(value).split("/", 1); b = float(b)
        return float(a) / b if b else None
    except (ValueError, ZeroDivisionError): return _float(value)

def _run(command, timeout):
    try: return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc: raise TechnicalQAError(f"No se encontro ejecutable: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc: raise TechnicalQAError(f"Tiempo agotado: {command[0]}") from exc

def _probe(path, ffprobe, timeout):
    r = _run([ffprobe, "-v", "error", "-show_entries",
              "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,sample_rate,channels",
              "-of", "json", str(path)], timeout)
    if r.returncode: raise TechnicalQAError("ffprobe no pudo leer MP4: " + r.stderr.strip()[-1000:])
    try: data = json.loads(r.stdout)
    except json.JSONDecodeError as exc: raise TechnicalQAError("ffprobe devolvio JSON invalido") from exc
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None: raise TechnicalQAError("MP4 sin stream de video")
    duration, w, h = _float((data.get("format") or {}).get("duration")), int(v.get("width") or 0), int(v.get("height") or 0)
    fps = _fraction(v.get("avg_frame_rate")) or _fraction(v.get("r_frame_rate"))
    if duration is None or duration <= 0: raise TechnicalQAError("Duracion ausente/invalida")
    if w < 2 or h < 2: raise TechnicalQAError("Resolucion ausente/invalida")
    if fps is None or fps <= 0: raise TechnicalQAError("FPS ausente/invalido")
    return {"duration_s": round(duration, 3), "width_px": w, "height_px": h,
            "fps": round(fps, 4), "video_codec": v.get("codec_name"),
            "audio_present": a is not None, "audio_codec": a.get("codec_name") if a else None,
            "audio_sample_rate_hz": int(a.get("sample_rate") or 0) if a else None,
            "audio_channels": int(a.get("channels") or 0) if a else None}

def _presupuesto_timeout(media, cfg):
    """Segundos segun duracion, resolucion y FPS, con piso y techo."""
    megapixeles = media["width_px"] * media["height_px"] / 1_000_000
    factor_res = max(1.0, megapixeles / 2.0)
    factor_fps = max(1.0, media["fps"] / 30.0)
    bruto = 30 + media["duration_s"] * 2.0 * factor_res * factor_fps
    return int(min(float(cfg["timeout_max_s"]), max(float(cfg["timeout_min_s"]), bruto)))

def _read_exact(stream: BinaryIO, size: int, deadline=None) -> bytes:
    chunks, remaining = [], size
    fd = stream.fileno()
    while remaining:
        if deadline is not None:
            resta = deadline - time.monotonic()
            if resta <= 0: raise TechnicalQAError("Tiempo agotado leyendo frames de ffmpeg (Popen)")
            listos, _, _ = select.select([fd], [], [], resta)
            if not listos: raise TechnicalQAError("Tiempo agotado leyendo frames de ffmpeg (Popen)")
        part = os.read(fd, remaining)
        if not part: break
        chunks.append(part); remaining -= len(part)
    return b"".join(chunks)

def _diff(a, b):
    return sum(abs(x-y) for x, y in zip(a, b)) / (len(a) * 255) if a else 0.0

def _ratio(frame, threshold, below):
    if not frame: return 0.0
    return sum((v <= threshold if below else v >= threshold) for v in frame) / len(frame)

def _finish_run(events, start, count, fps, tolerance, detail=None):
    duration = count / fps
    if duration > tolerance:
        item = {"start_s": round(start/fps, 3), "end_s": round((start+count)/fps, 3), "duration_s": round(duration, 3)}
        if detail: item.update(detail)
        events.append(item)

def _analyze_video(path, media, ffmpeg, cfg, scene_boundaries=(), timeout=None):
    fps, width = min(max(round(media["fps"]), 8), int(cfg["sample_fps"])), int(cfg["sample_width_px"])
    height = max(2, round(width * media["height_px"] / media["width_px"] / 2) * 2)
    frame_size = width * height
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
           "-map", "0:v:0", "-an", "-vf",
           f"fps={fps},scale={width}:{height}:flags=area,format=gray",
           "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    black, white, freezes, jumps, abrupt = [], [], [], [], []
    black_start = white_start = freeze_start = None
    black_n = white_n = freeze_n = decoded = 0
    older = previous = None
    delta_history = []
    boundaries = [float(x) for x in (scene_boundaries or [])]
    max_events = int(cfg["max_reported_events_per_kind"])
    with tempfile.TemporaryFile() as errfile:
        try: proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errfile)
        except FileNotFoundError as exc: raise TechnicalQAError(f"No se encontro ejecutable: {ffmpeg}") from exc
        deadline = time.monotonic() + (timeout or int(cfg["subprocess_timeout_s"]))
        try:
            while True:
                frame = _read_exact(proc.stdout, frame_size, deadline)
                if not frame: break
                if len(frame) != frame_size: raise TechnicalQAError("ffmpeg produjo un frame raw incompleto")
                idx = decoded; decoded += 1
                is_black = (_ratio(frame, int(cfg["black_luma_max"]), True) >= float(cfg["extreme_pixel_ratio"])
                            and sum(frame) / len(frame) <= float(cfg["black_mean_luma_max"]))
                is_white = _ratio(frame, int(cfg["white_luma_min"]), False) >= float(cfg["extreme_pixel_ratio"])
                if is_black:
                    if black_start is None: black_start = idx
                    black_n += 1
                elif black_start is not None:
                    _finish_run(black, black_start, black_n, fps, float(cfg["max_black_or_white_run_s"]), {"pixel_ratio_min": cfg["extreme_pixel_ratio"]})
                    black_start, black_n = None, 0
                if is_white:
                    if white_start is None: white_start = idx
                    white_n += 1
                elif white_start is not None:
                    _finish_run(white, white_start, white_n, fps, float(cfg["max_black_or_white_run_s"]), {"pixel_ratio_min": cfg["extreme_pixel_ratio"]})
                    white_start, white_n = None, 0

                if previous is not None:
                    delta_now = _diff(previous, frame)
                    if delta_now <= float(cfg["freeze_mean_abs_diff_max"]):
                        if freeze_start is None: freeze_start = idx - 1
                        freeze_n += 1
                    elif freeze_start is not None:
                        _finish_run(freezes, freeze_start, freeze_n, fps, float(cfg["max_freeze_run_s"]))
                        freeze_start, freeze_n = None, 0

                    # Detecta A->B->A transitorio (flash/jitter de un frame).
                    if older is not None and len(jumps) < max_events:
                        before, after, back = _diff(older, previous), delta_now, _diff(older, frame)
                        if (before >= float(cfg["transient_jump_mean_abs_diff_min"])
                                and after >= float(cfg["transient_jump_mean_abs_diff_min"])
                                and back <= float(cfg["transient_jump_return_diff_max"])):
                            jumps.append({"time_s": round((idx-1)/fps, 3),
                                          "before_diff": round(before, 4), "after_diff": round(after, 4),
                                          "return_diff": round(back, 4), "kind": "transient_single_frame_jump"})

                    # Detecta un salto de composicion en un solo frame que
                    # persiste. Los cortes declarados por el timeline se omiten.
                    if len(delta_history) >= 2 and len(abrupt) < max_events:
                        before_delta, transition_delta = delta_history[-2], delta_history[-1]
                        jump_time = (idx - 1) / fps
                        near_cut = any(abs(jump_time - cut) <= float(cfg["scene_boundary_tolerance_s"])
                                       for cut in boundaries)
                        neighbor_limit = float(cfg["abrupt_jump_neighbor_diff_max"])
                        if (transition_delta >= float(cfg["transient_jump_mean_abs_diff_min"])
                                and before_delta <= neighbor_limit and delta_now <= neighbor_limit
                                and not near_cut):
                            abrupt.append({"time_s": round(jump_time, 3),
                                           "transition_diff": round(transition_delta, 4),
                                           "kind": "isolated_abrupt_frame_transition"})
                    delta_history.append(delta_now)
                    if len(delta_history) > 2: delta_history.pop(0)
                older, previous = previous, frame
            proc.stdout.close()
            rc = proc.wait(timeout=max(1, deadline - time.monotonic()))
        except (OSError, subprocess.TimeoutExpired, TechnicalQAError) as exc:
            proc.kill(); proc.wait()
            raise TechnicalQAError(f"Fallo/timeout decodificando video: {exc}") from exc
        finally:
            if proc.stdout and not proc.stdout.closed: proc.stdout.close()
        errfile.seek(0); decode_error = errfile.read().decode("utf-8", errors="replace").strip()
    if rc: raise TechnicalQAError("ffmpeg no pudo decodificar video: " + decode_error[-1000:])
    if decoded < 2: raise TechnicalQAError("Video sin frames decodificables suficientes")
    if black_start is not None: _finish_run(black, black_start, black_n, fps, float(cfg["max_black_or_white_run_s"]))
    if white_start is not None: _finish_run(white, white_start, white_n, fps, float(cfg["max_black_or_white_run_s"]))
    if freeze_start is not None: _finish_run(freezes, freeze_start, freeze_n, fps, float(cfg["max_freeze_run_s"]))
    return {"sampled_frames": decoded, "sample_fps": fps, "sample_resolution": f"{width}x{height}",
            "black_runs": black[:max_events], "white_runs": white[:max_events],
            "freeze_runs": freezes[:max_events], "transient_jumps": jumps,
            "abrupt_jumps": abrupt}


def _analyze_audio(path, ffmpeg, cfg, timeout=None):
    # loudnorm en modo analisis; no normaliza ni escribe sobre el MP4.
    cmd = [ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-vn",
           "-af", "loudnorm=I=-16:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"]
    r = _run(cmd, timeout or int(cfg["subprocess_timeout_s"]))
    if r.returncode: raise TechnicalQAError("No se pudo medir loudness: " + r.stderr.strip()[-1000:])
    matches = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', r.stderr, re.DOTALL)
    if not matches: raise TechnicalQAError("ffmpeg no devolvio medicion EBU R128/true peak")
    try: measured = json.loads(matches[-1])
    except json.JSONDecodeError as exc: raise TechnicalQAError("JSON loudnorm invalido") from exc
    lufs, peak, lra = _float(measured.get("input_i")), _float(measured.get("input_tp")), _float(measured.get("input_lra"))
    if lufs is None or peak is None: raise TechnicalQAError("Audio silencioso o medicion LUFS/true peak invalida")
    low, high, ceiling = float(cfg["loudness_min_lufs"]), float(cfg["loudness_max_lufs"]), float(cfg["true_peak_max_dbtp"])
    blockers = []
    if not low <= lufs <= high: blockers.append(f"loudness integrado {lufs:.1f} LUFS fuera de [{low:.1f}, {high:.1f}] LUFS")
    if peak > ceiling: blockers.append(f"true peak {peak:.1f} dBTP supera techo {ceiling:.1f} dBTP")
    return {"integrated_lufs": round(lufs, 2), "true_peak_dbtp": round(peak, 2),
            "loudness_range_lu": round(lra, 2) if lra is not None else None,
            "target_lufs_for_measurement": -16.0, "target_true_peak_for_measurement_dbtp": -1.0,
            "accepted_loudness_range_lufs": [low, high], "accepted_true_peak_max_dbtp": ceiling,
            "blockers": blockers, "measurement": "ffmpeg loudnorm EBU R128, measurement-only; source unchanged"}

def evaluar_mp4(mp4, *, ffmpeg_bin=None, ffprobe_bin=None, overrides=None, scene_boundaries=None):
    """Informe auditable. Falta de stream/metadata/herramienta = BLOQUEADO.

    overrides acepta solo claves de CONFIG y sirve para umbrales aprobados
    por producción; cualquier clave desconocida bloquea para evitar typos.
    """
    path, cfg = pathlib.Path(mp4), dict(CONFIG)
    if overrides:
        unknown = sorted(set(overrides) - set(cfg))
        if unknown:
            return {"ok": False, "veredicto": "BLOQUEADO",
                    "blockers": ["Configuracion desconocida: " + ", ".join(unknown)],
                    "configuration": cfg}
        cfg.update(overrides)
    if not path.is_file() or path.stat().st_size <= 0:
        return {"ok": False, "veredicto": "BLOQUEADO",
                "blockers": [f"MP4 inexistente o vacio: {path}"], "configuration": cfg}
    ffmpeg = shutil.which(ffmpeg_bin) if ffmpeg_bin else shutil.which("ffmpeg")
    ffprobe = shutil.which(ffprobe_bin) if ffprobe_bin else shutil.which("ffprobe")
    faltan = []
    if not ffmpeg: faltan.append(f"ffmpeg no encontrado o no ejecutable: {ffmpeg_bin or 'ffmpeg'}")
    if not ffprobe: faltan.append(f"ffprobe no encontrado o no ejecutable: {ffprobe_bin or 'ffprobe'}")
    if faltan:
        return {"ok": False, "veredicto": "BLOQUEADO",
                "blockers": faltan, "configuration": cfg}
    blockers, media, video, audio = [], None, None, None
    try:
        media = _probe(path, ffprobe, int(cfg["subprocess_timeout_s"]))
        presupuesto = _presupuesto_timeout(media, cfg)
        cfg["subprocess_timeout_s"] = presupuesto
        video = _analyze_video(path, media, ffmpeg, cfg, scene_boundaries, timeout=presupuesto)
        if not media["audio_present"]:
            blockers.append("MP4 sin stream de audio: no se pudieron medir LUFS ni true peak")
        else:
            audio = _analyze_audio(path, ffmpeg, cfg, timeout=presupuesto)
            blockers.extend(audio["blockers"])
        for name, events in (("negros", video["black_runs"]), ("blancos", video["white_runs"]),
                             ("congelaciones", video["freeze_runs"]),
                             ("saltos transitorios", video["transient_jumps"]),
                             ("saltos abruptos", video["abrupt_jumps"])):
            if events: blockers.append(f"Detectados {len(events)} eventos de {name}")
        expected = max(2, round(media["duration_s"] * video["sample_fps"] * 0.5))
        if video["sampled_frames"] < expected:
            blockers.append("Muestreo incompleto: menos de la mitad de frames esperados")
    except TechnicalQAError as exc:
        blockers.append(str(exc)); media, video, audio = None, None, None
    return {"ok": not blockers, "veredicto": "ORO" if not blockers else "BLOQUEADO",
            "media": media, "video": video, "audio": audio, "blockers": blockers,
            "warnings": [], "configuration": cfg,
            "scene_boundaries_used_s": sorted(round(float(x), 3) for x in (scene_boundaries or [])),
            "source_modified": False}

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="QA tecnico de MP4 Kingdoms")
    p.add_argument("mp4"); args = p.parse_args()
    report = evaluar_mp4(args.mp4)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 2)
