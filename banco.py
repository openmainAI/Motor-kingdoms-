#!/usr/bin/env python3
"""Banco de assets aprobados Kingdoms con registro de quemados.

Indice JSON en banco/indice.json. Cada entrada: obra, autor, licencia,
fuente_url, sha256, recurso, archivo local, usado_en[].
Un sha usado en un reel queda quemado: no se repite en otro.
"""
from __future__ import annotations
import hashlib, json, pathlib, shutil, unicodedata

BASE = pathlib.Path(__file__).parent
BANCO_DIR = BASE / "banco"
INDICE = BANCO_DIR / "indice.json"


def norm(v: str) -> str:
    v = unicodedata.normalize("NFD", str(v).casefold())
    return "".join(c for c in v if unicodedata.category(c) != "Mn").strip()


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def cargar() -> dict:
    if INDICE.exists():
        return json.loads(INDICE.read_text(encoding="utf-8"))
    return {"version": "1.0.0", "assets": []}


def guardar(indice: dict) -> None:
    BANCO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = INDICE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(indice, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(INDICE)


def registrar(*, recurso: str, obra: str, autor: str, licencia: str,
              fuente_url: str, archivo: str | pathlib.Path,
              usado_en: list[str] | None = None, copiar: bool = True,
              origen: str = "museo", qa_visual: float = 0) -> dict:
    """origen: museo | flow_declarado | hf_declarado (fallback sin pintura
    exacta, declarado generado, nunca museo; exige qa_visual >= 8)."""
    if origen in ("flow_declarado", "hf_declarado") and qa_visual < 8:
        raise ValueError(f"{origen} exige QA visual 8+, recibido {qa_visual}")
    """Registra un asset aprobado. Si el sha ya existe, fusiona usado_en."""
    src = pathlib.Path(archivo)
    sha = sha256_file(src)
    indice = cargar()
    for entrada in indice["assets"]:
        if entrada["sha256"] == sha:
            for reel in usado_en or []:
                if reel not in entrada["usado_en"]:
                    entrada["usado_en"].append(reel)
            guardar(indice)
            return entrada
    destino = src
    if copiar:
        BANCO_DIR.mkdir(parents=True, exist_ok=True)
        destino = BANCO_DIR / f"{norm(recurso).replace(' ', '-')}-{sha[:10]}{src.suffix.lower()}"
        if not destino.exists():
            shutil.copy2(src, destino)
    entrada = {
        "recurso": recurso, "obra": obra, "autor": autor, "licencia": licencia,
        "fuente_url": fuente_url, "sha256": sha,
        "archivo": str(destino.relative_to(BASE)) if destino.is_relative_to(BASE) else str(destino),
        "bytes": destino.stat().st_size, "usado_en": list(usado_en or []),
        "origen": origen, "qa_visual": qa_visual,
    }
    indice["assets"].append(entrada)
    guardar(indice)
    return entrada


def buscar(recurso: str, reel_actual: str = "") -> list[dict]:
    """Assets del banco para el recurso, excluyendo quemados en otros reels."""
    clave = norm(recurso)
    out = []
    for e in cargar()["assets"]:
        if norm(e["recurso"]) != clave:
            continue
        quemado = [r for r in e["usado_en"] if r != reel_actual]
        out.append({**e, "quemado": bool(quemado), "quemado_en": quemado})
    return out


def disponibles(recurso: str, reel_actual: str = "") -> list[dict]:
    return [e for e in buscar(recurso, reel_actual) if not e["quemado"]]


def marcar_usado(sha256: str, reel: str) -> bool:
    indice = cargar()
    for e in indice["assets"]:
        if e["sha256"] == sha256:
            if reel not in e["usado_en"]:
                e["usado_en"].append(reel)
            guardar(indice)
            return True
    return False


def sha_quemado(sha256: str, reel_actual: str = "") -> list[str]:
    for e in cargar()["assets"]:
        if e["sha256"] == sha256:
            return [r for r in e["usado_en"] if r != reel_actual]
    return []
