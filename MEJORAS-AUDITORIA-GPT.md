# Auditoría GPT aplicada — 30 dic 2026

GPT auditó commit viejo d174b6a; ya existía 2b2409401080 con puerta
óleo, sincronizador INCIERTO/alias/timestamps y Boabdil v06. Verificado
punto por punto contra código actual; solo huecos reales implementados.

## Ya estaba (no rehecho)
- Gloria 940px = 87% ancho (GPT leyó 560px del commit viejo).
- Fondo vivido color 1.42/contraste 1.16 (GPT leyó 0.52/0.9 viejo).
- Variantes protagonista por escena en render.
- Sincronizador multipalabra/alias/repeticiones/INCIERTO/bloqueo.

## Huecos reales cerrados
1. visual_contract por recurso/variante/fondo en oleo_estricto.py:
   historical_oil, source_kind, medium óleo, source_url, rights
   verified, flags False explícito, style_score>=9, reviewer Muse,
   reviewed_asset_sha256 = archivo real. Fondo resolución >=1920
   BLOQUEA si baja. Preparador approve emite el contrato.
2. Fondo defaults: fuera blur y viñeta oscura; brillo 1.0, color
   1.35, textura conservada. QA saturación <0.15 bloquea.
3. Protagonista y gloria conectados al registro sincronizador;
   fuera nombrar() primera palabra. Excepción declarada: hook
   frame 0 escena 0 presente desde t=0 base Urraca.
4. Objeto sobre rostro: intersección contra caja facial, recoloca
   lateral o declara invasión. Tamaño por tipo (escudo 760, espada
   680, estandarte 840, corona 520) o cfg de llamada.
5. QA ok=True solo si ORO promedio>=90 y ninguna escena<85, en
   puerta geométrica y post-render. MEJORAR = ok False.
6. QA aparición real: diff de zona en frame del mp4 antes/después
   de la entrada sincronizada, primera aparición por entidad.
   Boabdil v06 medido: Granada 10.77, Isabel 37.71, Fernando 56.20,
   Alhambra 8.33, Escudo 3.87, Espada 29.68 (umbral 1.2).
7. Tests regresión GPT en test_auditoria_gpt.py: escudo vector v05,
   sin contrato, SHA cambiado, Flow óleo nota 9, fondo baja
   resolución, halo, objeto sobre rostro, gloria>75%, mejorar no
   es oro, variantes, alto objeto.
8. Prompts Flow GPT en producciones/boabdil-v06/prompts-flow-gpt.md
   con nota heráldica post-1492 y espada jineta hoja s.XVI.
   Flow sigue hueco VM, ninguna generación inventada.
9. REFERENCIAS-KINGDOMS.md: tablero Little Shadow Emperors + VIA
   History + HistoryMarche + Past in Color + Kings and Generals,
   arquitectura 6 capas y gramática de escenas.

## Inventarios
- boabdil-v06 migrado a visual_contract; la puerta lo BLOQUEA por
  fondo escena 2 Ciaglinski sin medium verificado en fuente.
- boabdil-v07: fondo escena 2 sustituido por Pradilla óleo
  verificado, pasa puerta, re-render con fondo vivido nuevo.
