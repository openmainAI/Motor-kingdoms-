# Puerta óleo estricto + sincronizador (30 dic 2026)

Orden de Alejandro 1:41 pm: estrictamente estilo óleo real TODO.
Personaje, herramienta, espada, escudo, guerra, representación o fondo:
si no se encuentra exacto en óleo, se pide a Google Flow en estilo óleo
declarado. Nada vector moderno, foto moderna ni fondo azul digital.
Cada detalle vivo, experiencia premium que el espectador quiera ver
completa y pagar con buen contenido. Agregado AL MOTOR, no solo dicho.

## Análisis: por qué y dónde bloquea
- El defecto v05 no fue composición: fue origen. Escudo SVG vector,
  foto de espada con pomo gigante y fondo exilio azul moderno rompen el
  teatro de papel óleo aunque el recorte sea limpio. La puerta ataca la
  causa raíz: el metadato de origen de cada elemento en pantalla.
- `oleo_estricto.py`: estilos válidos `oleo_museo`, `pintura_historica`,
  `representacion_epoca`, `flow_declarado`, `hf_declarado`. Rechaza
  `vector`, `foto_moderna`, `digital_moderno`, `fondo_azul_digital` y
  recurso sin estilo declarado, con elemento culpable en el error.
  Archivo/fuente `.svg` o vectorial se rechaza aunque declare óleo.
  Generado Flow/HF exige QA visual 8+ y nunca se disfraza de museo.
- `preparador.py`: la selección exige `estilo` válido en prepare y lo
  revalida en approve; el inventario final lleva `estilo`/`origen`.
- `render.py`: `gate_inventario` bloquea el mp4 antes de renderizar si
  algún recurso, variante o fondo por escena no pasa. Objeto admite
  `objeto_render` (alto/cx/cy) para escala coherente sin tapar caras.
- `qa_postrender.py`: revalida óleo estricto sobre el mp4 terminado y
  suma señales visuales de apoyo (azul digital extremo bloquea,
  colores planos se reportan). La puerta principal es metadato
  verificado, no adivinanza visual.
- `director_visual.py`: complementario solo cuenta en inventario si
  pasa óleo estricto; si falta exacto, `plan-visual.json` trae
  `prompt_flow_oleo` listo por elemento faltante.

## Evidencia: v05 bloqueada, v06 pasa
- Inventario Boabdil v05 contra la puerta: bloqueado, sin estilo
  declarado en 7 recursos y 7 fondos; el escudo SVG de v05 bloquea
  además por vectorial aunque se le ponga `oleo_museo`
  (test `test_escudo_vector_v05_bloqueado`).
- Boabdil v06: escudo = tabardo del heraldo con castillos/leones en
  óleo Pradilla 1882, lateral abajo sin tapar cara; espada = detalle
  óleo Pradilla escala coherente; fondo exilio = óleo Pradilla, sin
  azul digital; cierre = retrato óleo digno, sin cabeza flotante;
  corona y grabado colorizado local descartados. Inventario v06 pasa
  la puerta con cero errores.

## Sincronizador contra auditoría ChatGPT (1:44 pm)
ChatGPT auditó/propuso; Muse verificó contra código, ejecutó y
commitea en main (sin rama motor-v6, GitHub le dio 403 a ChatGPT).
- Ya estaba: nombres completos multipalabra, alias y acentos
  (norm sin diacríticos), repeticiones en orden con inicio/fin,
  sincronizacion.json guardado por render.
- Faltaba y se implementó: alias ambiguos detectados y bloqueantes,
  timestamps inválidos rechazados (no numéricos, fin<inicio, fuera de
  duración, desorden grueso; solape Whisper real ≤0.32 s tolerado),
  sin Whisper estado INCIERTO sin fabricar tiempos y render bloquea
  (antes: estimado por reparto, ya no).
- Tests: `test_sincronizador.py` + `test_oleo_estricto.py`.

## Flow
Google Flow no accesible desde VM y HF pidió créditos en v05: hueco
declarado, cero gasto, ningún clip inventado. Prompts Flow óleo listos
en plan-visual.json y en la bitácora v06 para generar en el teléfono.
