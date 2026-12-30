#!/usr/bin/env python3
"""Sincronizador robusto Kingdoms: registro por aparicion.

Cada llamada LLAMA obligatoria (personaje/lugar/objeto) se resuelve contra
la voz: nombres completos y alias, menciones repetidas en orden, una
aparicion por llamada. Con Whisper la entrada es el segundo exacto de la
mencion; sin Whisper se estima por reparto de palabras y se declara
estimado con incertidumbre, nunca exacto inventado. Sin tiempo posible:
error, el render bloquea o declara.
"""
from __future__ import annotations
import json, pathlib
import motor as motor_v6
import timestamps_palabra as tp

ALIAS_BASE = {
    "boabdil": ["boabdil", "muhammad xii", "rey chico"],
    "isabel": ["isabel", "isabel la catolica", "reina isabel"],
    "fernando": ["fernando", "fernando el catolico", "rey fernando"],
    "granada": ["granada"],
    "alhambra": ["alhambra", "la alhambra"],
    "escudo": ["escudo", "llaves de la alhambra", "llaves"],
    "juana": ["juana", "juana la loca", "juana de castilla"],
    "felipe": ["felipe", "felipe el hermoso", "felipe iv"],
    "carlos": ["carlos", "carlos v", "carlos i"],
}


def _tokens(texto: str) -> list[str]:
    return [tp.norm(p).strip(".,;:¿?¡!()«»\"") for p in str(texto).split()]


def _alias_de(nombre: str, inventory: dict) -> list[str]:
    alias = list(ALIAS_BASE.get(tp.norm(nombre), []))
    for res in inventory.get("resources", {}).values():
        if tp.norm(res.get("nombre", "")) == tp.norm(nombre):
            extra = res.get("alias", [])
            alias += [extra] if isinstance(extra, str) else list(extra)
    if tp.norm(nombre) not in [tp.norm(a) for a in alias]:
        alias.insert(0, nombre)
    # alias largos primero: nombre completo gana a primera palabra
    return sorted({tp.norm(a) for a in alias if tp.norm(a)}, key=len, reverse=True)


def _menciones(palabras: list[dict], alias: list[str]) -> list[dict]:
    toks = [_tokens(p["palabra"])[0] if _tokens(p["palabra"]) else "" for p in palabras]
    out, usadas = [], set()
    for a in alias:
        seq = _tokens(a)
        if not seq:
            continue
        for i in range(len(toks) - len(seq) + 1):
            if toks[i:i + len(seq)] == seq and i not in usadas:
                usadas.update(range(i, i + len(seq)))
                out.append({"inicio": palabras[i]["inicio"],
                            "fin": palabras[i + len(seq) - 1]["fin"], "alias": a})
    return sorted(out, key=lambda m: m["inicio"])


def registro(guion: str, inventory: dict, palabras: list[dict] | None = None,
             duracion: float = 0, voz: str | pathlib.Path | None = None) -> dict:
    bloques = motor_v6.parse_bloques(guion)
    if bloques and duracion:
        bloques[-1]["fin"] = float(duracion)
    fuente, hueco = "whisper-palabras", None
    if palabras is None and voz is not None:
        try:
            palabras = tp.whisper_groq(voz)
            fuente = "whisper-groq-word"
        except Exception as error:  # sin clave o 403: estimado declarado
            hueco, palabras = str(error), None
    if palabras is None:
        fuente = "reparto-por-palabras-estimado"
    menciones_cache, contador = {}, {}
    apariciones, errores = [], []
    for idx, bloque in enumerate(bloques):
        fin_bloque = bloque["fin"] if bloque["fin"] is not None else duracion
        for call in bloque["llamadas"]:
            if call["tipo"] not in motor_v6.ASSET_TYPES:
                continue
            nombre, tipo = call["nombre"], call["tipo"]
            contador[nombre] = contador.get(nombre, 0) + 1
            n = contador[nombre]
            mencion = None
            if palabras:
                if nombre not in menciones_cache:
                    menciones_cache[nombre] = _menciones(palabras, _alias_de(nombre, inventory))
                lista = menciones_cache[nombre]
                # menciones repetidas en orden; preferir la de esta ventana
                en_ventana = [m for m in lista
                              if bloque["inicio"] - 1.0 <= m["inicio"] <= (fin_bloque or 1e9)]
                # sin mencion en ventana: primera aparicion puede usar la
                # siguiente; re-llamada es presencia continua, no consume
                # una mencion futura de otra escena
                mencion = en_ventana[0] if en_ventana else \
                    (lista[0] if n == 1 and lista else None)
                if mencion in lista:
                    lista.remove(mencion)
            if mencion:
                entrada = max(bloque["inicio"], mencion["inicio"]) \
                    if mencion["inicio"] >= bloque["inicio"] - 1.0 else mencion["inicio"]
                apariciones.append({
                    "entidad": nombre, "tipo": tipo, "mencion_numero": n,
                    "escena": idx, "inicio_voz": round(mencion["inicio"], 3),
                    "fin_voz": round(mencion["fin"], 3),
                    "entrada_visual": round(entrada, 3),
                    "confianza": 0.95, "fuente_tiempo": fuente,
                    "alias_usado": mencion["alias"], "recurso": nombre})
            elif fuente == "reparto-por-palabras-estimado":
                est = tp.reparto_por_palabras(
                    bloque["voz"], bloque["inicio"], fin_bloque or bloque["inicio"] + 3,
                    [nombre]).get(nombre)
                if est is None:  # no nombrado en el bloque: entra al inicio, declarado
                    est = bloque["inicio"]
                apariciones.append({
                    "entidad": nombre, "tipo": tipo, "mencion_numero": n,
                    "escena": idx, "inicio_voz": est, "fin_voz": None,
                    "entrada_visual": est, "confianza": 0.5,
                    "fuente_tiempo": fuente, "incertidumbre_s": 1.0,
                    "recurso": nombre})
            elif n > 1:
                # ya esta en escena: presencia continua, no necesita
                # mencion nueva para seguir actuando
                apariciones.append({
                    "entidad": nombre, "tipo": tipo, "mencion_numero": n,
                    "escena": idx, "inicio_voz": None, "fin_voz": None,
                    "entrada_visual": bloque["inicio"], "confianza": 0.9,
                    "fuente_tiempo": "presencia-continua", "recurso": nombre})
            else:
                errores.append(f"{nombre} escena {idx}: sin mencion en la voz, "
                               "entrada obligatoria sin tiempo")
                apariciones.append({
                    "entidad": nombre, "tipo": tipo, "mencion_numero": n,
                    "escena": idx, "inicio_voz": None, "fin_voz": None,
                    "entrada_visual": None, "confianza": 0.0,
                    "fuente_tiempo": fuente, "recurso": nombre})
    return {"fuente": fuente, "hueco": hueco, "apariciones": apariciones,
            "errores": errores,
            "estimado": fuente == "reparto-por-palabras-estimado"}


def cargar_o_generar(base: pathlib.Path, guion: str, inventory: dict,
                     duracion: float, voz: pathlib.Path) -> dict:
    whisper = base / "whisper-palabras.json"
    palabras = tp.cargar_whisper_json(whisper) if whisper.exists() else None
    reg = registro(guion, inventory, palabras, duracion, voz if palabras is None else None)
    (base / "sincronizacion.json").write_text(
        json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
    return reg
