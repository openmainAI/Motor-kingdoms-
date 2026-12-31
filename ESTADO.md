# ESTADO Motor Kingdoms v6

Actualizado: 30 dic 2026. Base: Urraca v03 dorado. Regla dura: TODO
impecable y TODO recortado, inventario completo o no hay render, sin
visto de Alejandro no se publica.

## Que hace cada pieza
- `preparador.py`: busca en Met, Cleveland, Art Institute of Chicago,
  Smithsonian, Rijksmuseum y Commons con filtro de identidad exacta,
  descarga, recorta rembg, banco con quemados. Sin pintura exacta tras
  2 rondas: Google Flow o HF declarado generado, nunca museo.
- `motor.py`: guion VOZ/LLAMA -> timeline validado con coreografia de
  teatro Urraca y keyframes por actor. Bloquea inventario incompleto.
- `oleo_estricto.py`: puerta dura de estilo. Todo elemento en pantalla
  oleo_museo/pintura_historica/representacion_epoca/flow_declarado/
  hf_declarado; vector, foto moderna, fondo azul digital o sin estilo
  bloquea con culpable. visual_contract por recurso/variante/fondo:
  medium oleo, source_url, rights verified, flags False, style>=9,
  reviewer Muse, SHA aprobado; fondo <1920px bloquea.
- `sincronizador.py`: registro por aparicion contra la voz Whisper,
  nombres completos multipalabra, alias y acentos, repeticiones en
  orden con inicio/fin, alias ambiguos e invalidos rechazados. Sin
  Whisper: estado INCIERTO sin fabricar tiempos, render bloquea.
- `director_visual.py`: plan por acontecimiento, obligatorios,
  complementarios con funcion (heraldica, profundidad, objeto primer
  plano), evolucion del protagonista. Salida plan-visual.json.
- `render.py`: ejecuta timeline + keyframes interpolados + objeto +
  sincronizacion + plan visual = mp4 1080x1920 30fps. Objeto nunca
  invade caja facial: recoloca lateral/vertical y reduce escala si
  hace falta. Escribe trazabilidad-frames.json por frame.
- `qa_visual.py`: nota geometrica por escena (subnota).
- `qa_postrender.py`: QA sobre frames reales del mp4, nota por escena,
  promedio >=90 oro, ninguna <85, bloqueo si falta recurso.
  Inspeccion temporal rostro frame a frame (BLOQUEADO si objeto
  intersecta ojos/nariz/boca en cualquier instante) y gloria medida
  sobre pixeles alfa px/% por escena, nunca declarada.

## QA tecnico independiente — Mejora 1
- qa_tecnico.py analiza el MP4 decodificado después de renderizar; no normaliza ni modifica el archivo.
- Bloquea negros/blancos casi totales >0.30 s, congelación >1.50 s, saltos transitorios A-B-A y saltos de composición de un frame fuera de cortes declarados.
- Loudness EBU R128 admitido: -19 a -14 LUFS; true peak máximo: -1.0 dBTP.
- Registra duración, resolución, FPS, códec, audio, eventos y medidas en qa-tecnico.json.
- render.py solo devuelve ok=true si qa_postrender es ORO y qa_tecnico pasa.
- Estado: subida a motor-v6 NO equivale aprobación; mejora 1 pendiente revisión técnica, veto OpenCode y aprobación de Alejandro.

## Como correr
    .venv-kingdoms-assets/bin/python -m unittest discover -p 'test_*.py'
    .venv-kingdoms-assets/bin/python render.py producciones/<prod> \
      --voz producciones/<prod>/voz.mp3 \
      --salida producciones/<prod>/reel.mp4 --duracion <segundos>

## Producciones
- Boabdil v01/v02/v03: borradores sin publicar, v03 8.6/10 honesto.
- Boabdil v04: con sincronizador, objeto escudo Reyes Catolicos
  1492-1504 CC BY-SA 3.0, director visual y QA post-render.
- Boabdil v05 premium: variantes y gloria grande, pero escudo vector,
  foto espada y fondo azul: bloqueada por puerta oleo estricto.
- Boabdil v06 oleo estricto: escudo/espada/fondo exilio en oleo
  Pradilla, cierre retrato digno. Migrado a visual_contract: la
  puerta lo bloquea por fondo escena 2 Ciaglinski sin medium
  verificado en fuente (hueco declarado).
- Boabdil v07: fondo escena 2 Pradilla verificado, visual_contract
  completo, fondo vivido sin blur/oscurecer, protagonista y gloria
  sincronizados, objeto fuera de rostro, QA aparicion real y ok
  solo si ORO. Ver MEJORAS-AUDITORIA-GPT.md y REFERENCIAS-KINGDOMS.md.
- Boabdil v08: NO APROBADO, escudo/espada invadian rostro y gloria
  era declarada. Boabdil v09 corrige: 991 frames inspeccionados,
  0 invasiones, gloria medida 1044-1061px en escenas con gloria,
  QA ORO tecnico. Ver MEJORAS-V09.md. Sin publicar.
- Felipe IV v01: contacto presentado, espera visto; no renderizar
  hasta orden tras Boabdil.
- Juana v04: bloqueada inventario 1/5 exacto, huecos Flow/HF pendientes.
- Banco: indice en banco/indice.json (solo indice en repo, assets en VM).

## Huecos declarados
- Europeana/Harvard sin clave en env. Art Institute of Chicago 403
  desde IP de la VM. Groq Whisper dio 403 en una prueba y funciono en
  Boabdil; fallback estimado declarado cuando cae.
- Retratos Boabdil/Isabel/Fernando son busto, no cuerpo completo.
- Voz oficial: Speechify Guille es-ES simba-3.5.

## Validación VM Mejora 1 (30 dic 2026)
- SHA clon: 12f818c22eab114281872f0fb0bdfc6a1503233a
- 22 pruebas MP4: OK en 8.736s
- Suite completa: 152 tests OK (skipped=1) en 22.269s
- Boabdil v11 QA técnico: ok=true ORO, 991 frames, sin negros/blancos/congelados/saltos, -17.77 LUFS, true peak -1.69 dBTP, source_modified=false
- MP4 sha256 antes/después: f6bed6f4c6221b3234310f6b83f9f5fbdef28554a811f10bb7c59a8c350f1d2a
- Revisión técnica y veto OpenCode: APPROVE, ya no pendientes. Aprobación ejecutiva GPT/Alejandro registrada.
- Skipped=1: test_objeto_aparece_en_frame sin produccion boabdil-v04 en clon, justificado.
- Fondo Kingdoms: Google Flow escenario vacio oleo sin personajes, puerta en oleo_estricto.
- Correcciones editoriales aplicadas en motor-v6: búsqueda obligatoria/evidencia, LLAMA, sin óvalo/fondo retrato, QA editorial, recorte, repetición obra. Suite 177 OK skipped=1.
- Biblioteca M1-M12 implementada: movimientos.py catalogo seleccion por acontecimiento, director plan-visual movimientos con motivo, render consume parametros (camara/parallax/punch/pulso/whip/atmosfera/rehook) y qa_ejecucion bloquea no ejecutado/rostro cortado/encime. v03 autoridad, v9 no reactivado. Suite 193 OK skipped=1.
- Adquisicion obligatoria M1-M12: preparador 2 rondas, descartados con motivo, identidad contexto, anti-sustitucion personaje-escudo. Busqueda real Urraca 11 recursos x 6 proveedores x 2 rondas: 15 candidatos, 0 aprobados QA, inventario BLOQUEADO, fallback Flow/HF declarado. Evidencia producciones/urraca-adquisicion-v01 en VM.
- P0/P1 auditoria GPT (31 dic 2026): fuera oscilacion automatica
  (bob/deriva/pies/gloria/objeto sin math.sin en render, rehook solo
  M12 seleccionado, entrada spring amortiguada sin rebote, personaje
  en reposo estable, camara push-in, parallax monotono por
  profundidad); huella visual dHash misma obra disfrazada bloquea
  salvo continuidad_declarada; siluetas rectangulo/fantasma
  regresion; qa_movimiento_medido amplitud/velocidad/escala bloquea
  deriva sin M4/M6/M12. Suite 207 OK skipped=1 justificado.
  Muse unico escribe GitHub, GPT audita, OpenCode veto.
