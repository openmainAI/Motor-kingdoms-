"""Anti-repeticion v10: registro assets por escena, QA bloquea repetir
fondo/personaje/pose en beats seguidos y limita reutilizacion total.
Orden Alejandro 30 dic 2026: se repiten muchas imagenes."""
from collections import Counter

MAX_REUSO_FONDO = 2
MAX_REUSO_VARIANTE = 2


def registro_por_escena(inventory: dict) -> list[dict]:
    fondos = inventory.get("fondos_por_escena", {})
    escenas = sorted({int(k) for k in fondos} |
                     {int(k) for r in inventory["resources"].values()
                      for k in (r.get("variantes_por_escena") or {})})
    reg = []
    for idx in escenas:
        f = fondos.get(str(idx), {})
        fila = {"escena": idx,
                "fondo": f.get("path"),
                "fondo_firma": (f.get("path"), f.get("shift"), f.get("zoom")),
                "variantes": {}}
        for nombre, r in inventory["resources"].items():
            var = (r.get("variantes_por_escena") or {}).get(str(idx))
            if var:
                enc = (r.get("encuadres_por_escena") or {}).get(str(idx), {})
                fila["variantes"][nombre] = (var, enc.get("zoom", 1.0))
        reg.append(fila)
    return reg


def errores_repeticion(inventory: dict) -> list[str]:
    reg = registro_por_escena(inventory)
    errores = []
    for a, b in zip(reg, reg[1:]):
        if a["fondo"] and a["fondo"] == b["fondo"]:
            errores.append(
                f"fondo repetido beats seguidos {a['escena']}-{b['escena']}: {a['fondo']}")
        for nombre in set(a["variantes"]) & set(b["variantes"]):
            if a["variantes"][nombre] == b["variantes"][nombre]:
                errores.append(
                    f"{nombre} misma variante/pose beats seguidos "
                    f"{a['escena']}-{b['escena']}: {a['variantes'][nombre][0]}")
    for fondo, n in Counter(r["fondo"] for r in reg if r["fondo"]).items():
        if n > MAX_REUSO_FONDO:
            errores.append(f"fondo reutilizado {n} veces (max {MAX_REUSO_FONDO}): {fondo}")
    variantes = Counter()
    for r in reg:
        for nombre, firma in r["variantes"].items():
            variantes[(nombre, firma)] += 1  # variante+encuadre: encuadre distinto cuenta distinto
    for (nombre, var), n in variantes.items():
        if n > MAX_REUSO_VARIANTE:
            errores.append(
                f"{nombre} variante reutilizada {n} veces (max {MAX_REUSO_VARIANTE}): {var}")
    return errores
