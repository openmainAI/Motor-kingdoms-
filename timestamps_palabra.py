#!/usr/bin/env python3
"""Timestamps por palabra: segundo exacto en que la voz nombra cada recurso.

Ruta: Whisper Groq (GROQ_API_KEY en ~/workspace/.env-ayl, nunca se imprime)
con timestamp_granularities word. Fallback: silencedetect de ffmpeg por
bloque, declarado como estimado. Sin clave ni ffmpeg: hueco declarado.
"""
from __future__ import annotations
import json, os, pathlib, re, subprocess, unicodedata, urllib.request, uuid


def norm(v: str) -> str:
    v = unicodedata.normalize("NFD", str(v).casefold())
    return "".join(c for c in v if unicodedata.category(c) != "Mn")


def _env(nombre: str) -> str:
    if os.environ.get(nombre):
        return os.environ[nombre]
    env_file = pathlib.Path.home() / "workspace/.env-ayl"
    if env_file.exists():
        for linea in env_file.read_text(encoding="utf-8").splitlines():
            if linea.startswith(nombre + "="):
                return linea.split("=", 1)[1].strip().strip('"\'')
    return ""


def whisper_groq(mp3: str | pathlib.Path, idioma: str = "es") -> list[dict]:
    """Devuelve [{palabra, inicio, fin}] o lanza RuntimeError con causa."""
    clave = _env("GROQ_API_KEY")
    if not clave:
        raise RuntimeError("GROQ_API_KEY no esta en env: hueco Whisper")
    datos = pathlib.Path(mp3).read_bytes()
    boundary = uuid.uuid4().hex
    partes = []
    for campo, valor in [("model", "whisper-large-v3-turbo"),
                         ("response_format", "verbose_json"),
                         ("timestamp_granularities[]", "word"),
                         ("language", idioma)]:
        partes.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{campo}\"\r\n\r\n{valor}\r\n".encode())
    partes.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voz.mp3\"\r\nContent-Type: audio/mpeg\r\n\r\n".encode())
    partes.append(datos)
    partes.append(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        data=b"".join(partes), method="POST",
        headers={"Authorization": f"Bearer {clave}",
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return [{"palabra": w["word"].strip(), "inicio": w["start"], "fin": w["end"]}
            for w in payload.get("words", [])]


def silencios(mp3: str | pathlib.Path) -> list[float]:
    """Inicios de frase estimados por silencedetect (fallback)."""
    r = subprocess.run(["ffmpeg", "-i", str(mp3), "-af",
                        "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True)
    fines = [float(m) for m in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return [0.0] + fines


def nombrar(palabras: list[dict], recursos: list[str]) -> dict:
    """Primer segundo en que cada recurso es nombrado."""
    out = {}
    for recurso in recursos:
        clave = norm(recurso).split()[0]
        for p in palabras:
            if norm(p["palabra"]).strip(".,;:¿?¡!") == clave:
                out[recurso] = round(p["inicio"], 3)
                break
        else:
            out[recurso] = None
    return out


def timestamps(mp3: str | pathlib.Path, recursos: list[str]) -> dict:
    try:
        palabras = whisper_groq(mp3)
        return {"fuente": "whisper-groq-word", "palabras": len(palabras),
                "nombrados_en": nombrar(palabras, recursos), "detalle": palabras}
    except Exception as error:
        return {"fuente": "silencedetect-estimado", "hueco": str(error),
                "inicios_frase": silencios(mp3), "nombrados_en": {}}


def cargar_whisper_json(path: str | pathlib.Path) -> list[dict]:
    """Palabras de un whisper-*.json ya generado (ruta local/Groq)."""
    datos = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return [{"palabra": w["word"].strip(), "inicio": w["start"], "fin": w["end"]}
            for w in datos.get("words", [])]


def reparto_por_palabras(texto_bloque: str, inicio: float, fin: float,
                         recursos: list[str]) -> dict:
    """Fallback sin Whisper: reparte el bloque por palabras del guion.

    Estima el segundo en que se nombra cada recurso proporcional a su
    posicion en el texto. Declarado estimado, no palabra exacta.
    """
    palabras = [norm(p).strip(".,;:¿?¡!") for p in texto_bloque.split()]
    out = {}
    for recurso in recursos:
        clave = norm(recurso).split()[0]
        if clave in palabras and palabras:
            frac = palabras.index(clave) / len(palabras)
            out[recurso] = round(inicio + frac * (fin - inicio), 3)
        else:
            out[recurso] = None
    return out


def desface(entradas: dict, nombrados: dict) -> dict:
    """Desface entrada-nombre por recurso; meta <0.2s."""
    out, maximo = {}, 0.0
    for recurso, t_entrada in entradas.items():
        t_nombre = nombrados.get(recurso)
        if t_nombre is None:
            out[recurso] = None
            continue
        d = round(abs(t_entrada - t_nombre), 3)
        out[recurso] = d
        maximo = max(maximo, d)
    return {"por_recurso": out, "maximo": maximo, "meta_0_2s": maximo < 0.2}
