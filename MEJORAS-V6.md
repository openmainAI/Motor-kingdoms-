# Mejoras motor Kingdoms v6 — 30 dic 2026

Orden de Alejandro 11:03 am, aplicadas tras terminar Boabdil v01
(no se editó motor/preparador durante su render). Respaldos:
preparador-antes-mejoras.py, motor-antes-mejoras.py.
Pruebas: 50/50 OK (42 existentes + 8 nuevas test_mejoras.py).

## 4. Banco de assets aprobados + quemados
- banco.py (3,927 bytes, sha f6da6d2d) + banco/indice.json (7 assets).
- Semilla: Carlos Tiziano sentado CC BY 4.0 y Mühlberg PD (Juana v04),
  Urraca Múgica, Alfonso Pradilla, León Flow, Castilla Flow, placa
  (assets-aprobados, quemados en urraca-v03, procedencia NO VERIFICADO
  donde no constaba).
- Preparador revisa banco antes de APIs; sha quemado en otro reel se
  descarta con registro. Prueba real: Castilla del banco rechazada por
  quemada en urraca-v03; Carlos entró 2 veces desde banco sin API.

## 5. Proveedores fijos extra
- preparador.py 52,702 bytes sha 79888150: +Art Institute of Chicago,
  +Smithsonian Open Access (clave en env, nunca impresa), +Rijksmuseum
  Linked Art sin clave. Allowlist: www.artic.edu, ids.si.edu,
  edan.si.edu, iiif.micr.io, www.rijksmuseum.nl.
- Europeana/Harvard: sin clave en env, hueco declarado, no se pidió.
- AIC desde esta IP: 403/cierre de conexión en las 10 consultas, hueco
  declarado; proveedor implementado.
- Prueba real búsqueda Juana repetida (producciones/juana-v04-busqueda-mejoras):
  Carlos 6 candidatos identidad exacta (2 banco, Met, Rijksmuseum
  "Portrait of Charles V" nuevo). Juana/Castilla/Felipe/Tordesillas 0.
  Resultado real 1/5, meta 4/5 NO alcanzada: 50 descartes por identidad,
  9 Commons cirrussearch-busy, 14 cierres de conexión. Sin basura.

## Fallback Flow/HF declarado (orden 11:04 am)
- Sin pintura exacta tras rondas: Google Flow o HF, el de mejor calidad,
  declarado generado, nunca museo.
- Banco/inventario: origen flow_declarado o hf_declarado, exige QA
  visual 8+ para registrar y para pasar el gate de render.

## 2. Timestamps por palabra
- timestamps_palabra.py (3,744 bytes sha 85e7e545): Whisper Groq word
  timestamps; prueba con voz Juana Guille 30 s dio HTTP 403 de Groq y
  cierre de conexión: hueco declarado. Fallback silencedetect medido:
  inicios de frase 0 / 1.73 / 4.54 / 11.60 / 14.72 / 16.94 / 19.78 /
  21.48 / 23.56 / 24.71 / 26.40 / 28.09 s.

## 3. QA visual puerta dura
- qa_visual.py (3,545 bytes sha 92fccb48): protagonista 65-75% alto,
  encimes, halo blanco en alpha, título vs cara, nota 0-100,
  bajo 85 bloquea, 90+ oro.
- Prueba halo a propósito: ratio 1.0, nota 75, BLOQUEADO. Escena limpia
  de prueba: nota 95 ORO.

## 1. Render integrado
- render.py (11,117 bytes sha 88270360): comando único carpeta +
  voz + salida + duración; corre motor v6, gate inventario y origen
  generado, QA visual por escena, PIL/ffmpeg 1080x1920 30 fps,
  TMPDIR=~/workspace/tmp-render.
- Prueba: frame t=0.5 de Boabdil renderizado 1080x1920
  (render-integrado-frame0.jpg 267,696 bytes). Juana parcial: motor
  ok=false 14 errores, bloquea sin renderizar basura.
- Render completo con render.py: pendiente de correr sobre Boabdil
  (ya existe mp4 de su render.py de producción, 11,680,487 bytes).
