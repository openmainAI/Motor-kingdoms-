"""Anti-repeticion v10: registro assets por escena, QA bloquea repetir
fondo/personaje/pose en beats seguidos y limita reutilizacion total.
Orden Alejandro 30 dic 2026: se repiten muchas imagenes."""
from collections import Counter
import pathlib

# P0 GPT: huella visual (dHash) + procedencia. Recortar, espejear o
# recolorar la misma obra no crea fondo/variante nueva.
UMBRAL_HUELLA = 10  # distancia Hamming /64: misma obra disfrazada


def _dhash(im) -> int:
    gris = im.convert("L").resize((9, 8))
    px = list(gris.getdata()); huella = 0
    for y in range(8):
        for x in range(8):
            huella = (huella << 1) | int(px[y * 9 + x] > px[y * 9 + x + 1])
    return huella


def huellas_visual(ruta) -> list[int]:
    """Conjunto de huellas: obra, espejada y recortes (centro 80/65%,
    mitades). Espejear/recortar la misma obra comparte huella con
    alguna variante del original; obra distinta no."""
    try:
        from PIL import Image
        with Image.open(ruta) as im0:
            im = im0.convert("RGB")
    except Exception:
        return []
    w, h = im.size; variantes = [im, im.transpose(Image.FLIP_LEFT_RIGHT)]
    for f in (0.8, 0.65):
        dx, dy = int(w * (1 - f) / 2), int(h * (1 - f) / 2)
        variantes.append(im.crop((dx, dy, w - dx, h - dy)))
        variantes.append(variantes[-1].transpose(Image.FLIP_LEFT_RIGHT))
    variantes += [im.crop((0, 0, w // 2, h)), im.crop((w // 2, 0, w, h)),
                  im.crop((0, 0, w, h // 2)), im.crop((0, h // 2, w, h))]
    return [_dhash(v) for v in variantes]


def huella_visual(ruta) -> int | None:
    hs = huellas_visual(ruta)
    return hs[0] if hs else None


def _distancia(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def distancia_huellas(ha: list[int], hb: list[int]) -> int:
    return min((_distancia(a, b) for a in ha for b in hb), default=64)


def _huellas_hermanas(items, base):
    errores, huellas = [], []
    for etiqueta, ruta, continuidad in items:
        if not ruta:
            continue
        completo = pathlib.Path(base) / ruta if base else pathlib.Path(ruta)
        hs = huellas_visual(completo) if completo.is_file() else []
        if hs:
            huellas.append((etiqueta, ruta, continuidad, hs))
    for i in range(len(huellas)):
        for j in range(i + 1, len(huellas)):
            ea, ra, ca, ha = huellas[i]
            eb, rb, cb, hb = huellas[j]
            d = distancia_huellas(ha, hb)
            if ra != rb and d <= UMBRAL_HUELLA and not (ca and cb):
                errores.append(
                    f"huella visual misma obra disfrazada: {ea} ({ra}) "
                    f"vs {eb} ({rb}), distancia {d}/64")
    return errores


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


def errores_repeticion(inventory: dict, base=None) -> list[str]:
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
    errores += _errores_misma_obra(inventory)
    if base is not None:
        fondos = [(f"fondo escena {esc}", f.get("path"),
                   bool(f.get("continuidad_declarada")))
                  for esc, f in (inventory.get("fondos_por_escena") or {}).items()
                  if isinstance(f, dict)]
        errores += _huellas_hermanas(fondos, base)
        for clave, res in (inventory.get("resources") or {}).items():
            variantes = [(f"{res.get('nombre', clave)} variante escena {esc}",
                          ruta, False)
                         for esc, ruta in
                         (res.get("variantes_por_escena") or {}).items()]
            errores += _huellas_hermanas(variantes, base)
    return errores


def _obra_de(recurso: dict) -> str:
    for campo in ("source_url", "obra", "fuente_url", "base_obra",
                  "obra_fuente", "original"):
        valor = str(recurso.get(campo) or "").strip()
        if valor:
            return valor
    contrato = recurso.get("visual_contract") or {}
    return str(contrato.get("source_url") or "").strip()


def _errores_misma_obra(inventory: dict) -> list[str]:
    """Misma obra fuente en escenas/recursos distintos y retrato base
    repetido sin variantes: espejear/recolorar no crea variante."""
    errores = []
    recursos = inventory.get("resources") or {}
    # Misma obra para dos recursos distintos (una Urraca para dos reinas)
    por_obra: dict[str, list[str]] = {}
    for clave, res in recursos.items():
        obra = _obra_de(res)
        if obra:
            por_obra.setdefault(obra, []).append(res.get("nombre", clave))
    for obra, nombres in por_obra.items():
        if len(nombres) > 1:
            # Detalle declarado de objeto (escudo/corona recortados de
            # la obra del personaje) es detalle narrativo, no dos
            # identidades con la misma obra. Sin declarar, bloquea.
            detalle = [n for n in nombres
                       if recursos.get(n, {}).get("detalle_de_obra")]
            if len(detalle) < len(nombres) - 1:
                errores.append(f"misma obra fuente para {nombres}: {obra}")
    # Misma obra en variantes de escenas distintas
    for clave, res in recursos.items():
        nombre = res.get("nombre", clave)
        variantes = res.get("variantes_por_escena") or {}
        obras_var = {}
        for campo in ("variantes_source_url", "variantes_obra",
                      "variantes_fuente"):
            if isinstance(res.get(campo), dict):
                obras_var.update({str(k): str(v) for k, v in
                                  res[campo].items() if v})
        if obras_var:
            por_obra_esc: dict[str, list[str]] = {}
            for esc, obra in obras_var.items():
                por_obra_esc.setdefault(obra, []).append(esc)
            for obra, escenas in por_obra_esc.items():
                if len(escenas) > 1:
                    errores.append(
                        f"{nombre} misma obra fuente en escenas "
                        f"{sorted(escenas)}: {obra}")
        # Retrato base repetido: escenas>=2 y variantes no distintas
        escenas_res = res.get("escenas")
        n_escenas = len(escenas_res) if isinstance(escenas_res, list) \
            else len(variantes)
        distintas = {v for v in variantes.values() if v}
        if res.get("tipo") == "personaje" and n_escenas >= 2 \
                and len(distintas) < 2:
            errores.append(
                f"{nombre} retrato base repetido sin variantes en "
                f"{n_escenas} escenas: {res.get('asset')}")
    # Fondos: misma obra fuente en escenas distintas aunque cambie path
    fondos_obra: dict[str, list[str]] = {}
    for esc, fondo in (inventory.get("fondos_por_escena") or {}).items():
        if isinstance(fondo, dict):
            obra = _obra_de(fondo)
            if obra:
                fondos_obra.setdefault(obra, []).append(str(esc))
    for obra, escenas in fondos_obra.items():
        if len(escenas) > 1:
            errores.append(f"fondo misma obra fuente en escenas "
                           f"{sorted(escenas)}: {obra}")
    return errores
