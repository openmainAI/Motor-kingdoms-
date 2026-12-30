#!/usr/bin/env python3
"""Kingdoms motor disparadores v5.
Guion VOZ/LLAMA -> timeline JSON para plantilla Remotion/paper-cutout.
Arreglos v1: tipo manda profundidad/escala (lugar=fondo 760px, no personaje),
actores persisten entre bloques, desplazamiento centro->izquierda al entrar
rival, fin = inicio siguiente bloque, alias con acentos, encime solo misma
profundidad, keyframes x/y/escala/opacidad por actor.
"""
import json, re, sys, unicodedata

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')

# tipo: (profundidad/zIndex, alto_objetivo, ancho_max)
TIPO = {
    'personaje': (3, 1250, 760),
    'lugar':     (1, 700, 1400),
    'objeto':    (4, 350, 520),
    'efecto':    (5, 500, 1080),
    'fondo':     (0, 1920, 1080),
    'titulo':    (6, 120, 980),
}
# zona -> x base (y se calcula apoyado abajo salvo titulo/objeto arriba)
ZONA_X = {'centro': 280, 'izquierda': 40, 'derecha': 600,
          'fondo-izquierda': -70, 'fondo-derecha': 510, 'arriba': 400, 'completo': 0}
# lugar en izquierda/derecha se traduce a fondo, nunca a plano personaje
ZONA_LUGAR = {'izquierda': 'fondo-izquierda', 'derecha': 'fondo-derecha', 'centro': 'fondo-derecha'}

CANCELADOS = {'dos-coronas', 'coronas', 'anillo', 'pamplona'}
ZONAS_OK = set(ZONA_X) | {'fondo'}
ENTRA_OK = {'crece','avanza','castillo-gloria','desplaza','bajan-brillo','cae','brilla','polvo','luz','golpe','oscurece','aclara','estampa','entra','aparece'}
SALE_OK = {'sale','queda','desvanece',None}

def caja(tipo, nombre, zona, reg):
    if tipo == 'lugar':
        zona = ZONA_LUGAR.get(zona, zona)
    prof, alto_obj, ancho_max = TIPO[tipo]
    info = reg.get(norm(nombre), {})
    alto_src = info.get('alto', alto_obj)
    ancho_src = info.get('ancho', 500)
    esc = round(alto_obj / alto_src, 3)
    ancho = int(ancho_src * esc)
    if ancho > ancho_max:  # castillo ancho no se come la pantalla
        esc = round(esc * ancho_max / ancho, 3)
        ancho = ancho_max
    alto = int(alto_src * esc)
    x = ZONA_X.get(zona, 280)
    if tipo == 'lugar':  # castillo grande anclado al lado, recortado por borde
        x = -ancho + 580 if zona == 'fondo-izquierda' else 1080 - 580
    if tipo == 'titulo':
        x, y = (1080 - min(ancho, 980)) // 2, 70
    elif zona == 'arriba':
        y = 150
    elif tipo == 'fondo':
        x, y, ancho, alto, esc = 0, 0, 1080, 1920, 1.0  # plantilla estira a pantalla, escala neutra
    else:
        y = 1920 - 140 - alto  # pies apoyados
    return {'x': x, 'y': y, 'ancho': ancho, 'alto': alto,
            'escala': esc, 'z': prof, 'zona': zona}

def encime(a, b):
    if a['z'] != b['z']:
        return False
    ox = max(0, min(a['x']+a['ancho'], b['x']+b['ancho']) - max(a['x'], b['x']))
    oy = max(0, min(a['y']+a['alto'], b['y']+b['alto']) - max(a['y'], b['y']))
    return ox > 200 and oy > 200

def parse_bloques(texto):
    bloques = []
    for parte in re.split(r'\n(?=\[)', texto):
        m = re.match(r'\[(\d+(?:\.\d+)?)\]\s*VOZ:\s*"([^"]+)"', parte)
        if not m:
            continue
        llamadas = []
        for tipo, nombre, zona, entra, reac, sale in re.findall(
                r'LLAMA (\w+):([\w"áéíóúñ -]+?)(?: zona=([\w-]+))?(?: entra=([\w-]+))?(?: reaccion=([\w-]+))?(?: sale=([\w-]+))?(?:\n|$)', parte):
            llamadas.append({'tipo': norm(tipo), 'nombre': nombre.strip().strip('"'),
                             'zona': norm(zona) if zona else 'centro',
                             'entra': norm(entra) if entra else 'desplaza',
                             'reaccion': norm(reac) if reac else None,
                             'sale': norm(sale) if sale else None})
        bloques.append({'inicio': float(m.group(1)), 'voz': m.group(2), 'llamadas': llamadas})
    for i, b in enumerate(bloques):
        b['fin'] = bloques[i+1]['inicio'] if i+1 < len(bloques) else b['inicio'] + 3.0
    return bloques

def canon(nombre, reg):
    n = norm(nombre)
    if n in reg: return n
    for clave, info in reg.items():
        if n in [norm(a) for a in info.get('alias', [])]: return clave
    return n

def validar(bloques, reg):
    errores = []
    tiempos = [b['inicio'] for b in bloques]
    if any(t < 0 for t in tiempos): errores.append('tiempo negativo en guion')
    if tiempos != sorted(tiempos): errores.append('bloques desordenados en el tiempo')
    if len(set(tiempos)) != len(tiempos): errores.append('marcas de tiempo duplicadas')
    for b in bloques:
        if not b['llamadas']:
            errores.append(f"sin llamada: {b['voz']}")
        llamados = {canon(l['nombre'], reg) for l in b['llamadas']}
        for clave, info in reg.items():
            alias = [clave] + [norm(a) for a in info.get('alias', [])]
            if any(re.search(r'\b' + re.escape(a).replace(r'\-', r'[- ]') + r'\b', norm(b['voz'])) for a in alias) and clave not in llamados:
                errores.append(f"nombrado sin llamada visual: {info.get('nombre', clave)} en '{b['voz']}'")
        llamados_txt = ' '.join(norm(l['nombre']) for l in b['llamadas'])
        for propio in re.findall(r'(?<!^)(?<![.!?] )\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\b', b['voz']):
            if norm(propio) not in llamados_txt:
                errores.append(f"nombrado sin llamada visual: {propio} en '{b['voz']}'")
        for l in b['llamadas']:
            if norm(l['nombre']) in CANCELADOS:
                errores.append(f"cancelado no debe llamarse: {l['nombre']}")
            if l['zona'] in ('fondo', 'completo') and l['tipo'] != 'fondo':
                errores.append(f"zona {l['zona']} solo para tipo fondo, no {l['tipo']}: {l['nombre']}")
            if l['zona'] not in ZONAS_OK:
                errores.append(f"zona desconocida: {l['zona']} en {l['nombre']}")
            if l['entra'] not in ENTRA_OK:
                errores.append(f"entra no catalogado: {l['entra']} en {l['nombre']}")
            if l['sale'] not in SALE_OK:
                errores.append(f"sale no catalogado: {l['sale']} en {l['nombre']}")
            if l['tipo'] not in TIPO:
                errores.append(f"tipo no soportado: {l['tipo']}")
            elif l['tipo'] in ('personaje', 'lugar', 'objeto') and canon(l['nombre'], reg) not in reg:
                errores.append(f"hueco sin asset ni busqueda declarada: {l['nombre']}")
    return errores


def _kf(t, pos, opacidad=1.0, dx=0, dy=0, esc_mult=1.0, easing='ease-out'):
    return {'t': round(t, 3), 'x': pos['x'] + dx, 'y': pos['y'] + dy,
            'escala': round(pos['escala'] * esc_mult, 3), 'opacidad': opacidad, 'easing': easing}

def _keyframes(b, l, pos, pos_previa):
    """Etiqueta -> movimiento: desde, hasta, cuando, curva."""
    t0, dur = b['inicio'], min(0.6, max(0.2, b['fin'] - b['inicio']))
    entra = l['entra'] if l else 'desplaza'
    if pos_previa and (pos_previa['x'] != pos['x'] or pos_previa['y'] != pos['y']):
        kf = [_kf(t0, pos_previa), _kf(t0 + dur, pos, easing='ease-in-out')]
    elif entra == 'crece':
        kf = [_kf(t0, pos, 0, dy=40, esc_mult=0.82), _kf(t0 + dur, pos)]
    elif entra == 'avanza':
        kf = [_kf(t0, pos, 0, dx=220 if pos['zona'] == 'derecha' else -220), _kf(t0 + dur, pos)]
    elif entra == 'castillo-gloria':
        kf = [_kf(t0, pos, 0, dy=90, esc_mult=0.9), _kf(t0 + dur, pos, easing='ease-out')]
    elif entra in ('cae', 'bajan-brillo'):
        kf = [_kf(t0, pos, 0, dy=-160), _kf(t0 + dur, pos, easing='ease-in')]
    elif entra == 'estampa':
        kf = [_kf(t0, pos, 0, esc_mult=1.35), _kf(t0 + 0.25, pos, easing='ease-in')]
    else:
        kf = [_kf(t0, pos, 0), _kf(t0 + dur, pos)]
    reac = l['reaccion'] if l else None
    if reac:  # reaccion mueve, no solo se guarda
        dx = 30 if reac.startswith('mira') else -70 if reac == 'retrocede' else 0
        esc_m = 1.05 if reac in ('bloquea', 'crece') else 1.0
        kf.append(_kf(min(b['fin'], t0 + dur + 0.4), pos, dx=dx, esc_mult=esc_m, easing='ease-in-out'))
    if l and l['sale'] == 'desvanece':
        kf.append(_kf(max(t0, b['fin'] - 0.4), pos))
        kf.append(_kf(b['fin'], pos, opacidad=0.0, easing='ease-in'))
    return kf

def coreografiar(bloques, reg):
    estado, escenas = {}, []
    for b in bloques:
        previos = {k: dict(a['pos']) for k, a in estado.items()}
        nuevos = [l for l in b['llamadas'] if l['tipo'] == 'personaje'
                  and ('personaje', canon(l['nombre'], reg)) not in estado]
        centro = [k for k, a in estado.items() if a['tipo'] == 'personaje' and a['pos']['zona'] == 'centro']
        lados = {l['zona'] for l in nuevos if l['zona'] in ('izquierda', 'derecha')}
        if nuevos and centro and lados:
            destino = 'izquierda' if 'derecha' in lados else 'derecha'
            for k in centro:
                a = estado[k]
                a['pos'] = caja('personaje', a['nombre'], destino, reg)
                a['animacion'] = f'desplaza-{destino}'
                a['keyframes'] = _keyframes(b, None, a['pos'], previos[k])
        salen = []
        for l in b['llamadas']:
            clave = (l['tipo'], canon(l['nombre'], reg))
            if l['sale'] == 'sale':
                estado.pop(clave, None); continue
            if l['tipo'] == 'titulo':
                for k in [k for k in estado if k[0] == 'titulo']: estado.pop(k)
            info = reg.get(clave[1], {})
            nombre = info.get('nombre', l['nombre'])
            pos = caja(l['tipo'], nombre, l['zona'], reg)
            estado[clave] = {
                'nombre': nombre, 'tipo': l['tipo'], 'asset': info.get('asset'),
                'origen': info.get('fuente'), 'estado_asset': info.get('estado', 'listo' if info else 'hueco-buscar'),
                'pos': pos, 'animacion': l['entra'], 'reaccion': l['reaccion'],
                'sale': l['sale'], 'keyframes': _keyframes(b, l, pos, previos.get(clave)),
                'titulo': l['nombre'] if l['tipo'] == 'titulo' else None}
            if l['sale'] == 'desvanece': salen.append(clave)
        pers = [a for a in estado.values() if a['tipo'] == 'personaje']
        if len(pers) >= 2:
            for a in pers:
                if any(encime(a['pos'], o['pos']) for o in pers if o is not a):
                    lado = 'izquierda' if a['pos']['x'] <= 320 else 'derecha'
                    a['pos'] = caja('personaje', a['nombre'], lado, reg)
        actores = list(estado.values())
        choques = [[a['nombre'], c['nombre']] for i, a in enumerate(actores)
                   for c in actores[i+1:] if encime(a['pos'], c['pos'])]
        escenas.append({'inicio': b['inicio'], 'fin': b['fin'], 'voz': b['voz'],
                        'actores': json.loads(json.dumps(actores)), 'encimes': choques})
        for k in salen: estado.pop(k, None)  # desvanece: se ve salir y no persiste
    return escenas

def motor(texto, reg):
    bloques = parse_bloques(texto)
    return {'errores': validar(bloques, reg), 'escenas': coreografiar(bloques, reg)}

if __name__ == '__main__':
    reg = {}
    if len(sys.argv) > 2:
        with open(sys.argv[2], encoding='utf-8') as f:
            bruto = json.load(f)
        # acepta {grupo:{nombre:info}} o plano {nombre:info}
        for nombre, info in bruto.items():
            if isinstance(info, dict) and info and all(isinstance(v, dict) for v in info.values()):
                for n2, i2 in info.items():
                    reg[norm(n2)] = {**i2, 'nombre': n2}
            elif isinstance(info, dict):
                reg[norm(nombre)] = {**info, 'nombre': nombre}
    with open(sys.argv[1], encoding='utf-8') as f:
        texto = f.read()
    print(json.dumps(motor(texto, reg), ensure_ascii=False, indent=1))
