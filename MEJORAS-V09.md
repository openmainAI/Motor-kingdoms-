# Mejoras v09 — rostro libre frame a frame y gloria medida
30 dic 2026. Boabdil v08 NO APROBADO por Alejandro/GPT.

## Defectos corregidos
1. Objeto sobre rostro: recolocar solo lateral fallaba (escudo desde
   19.6s, espada 25.6-29.4s en v08) y se dibujaba invadiendo.
   Ahora rejilla lateral+vertical con margen 12px, reducción de
   escala 1.0->0.44 si aún invade, cy actualizado, registro
   frames_invadiendo. Garantía en render.objeto por frame.
2. QA sin inspección de rostro: qa_postrender ahora inspecciona la
   trazabilidad completa (991 frames en Boabdil), BLOQUEADO si
   escudo/tabardo o espada intersectan caja facial ojos/nariz/boca
   en cualquier instante, invasión transitoria incluida. Escena con
   objeto y sin trazabilidad también bloquea.
3. Gloria declarada 1020px: ahora medida sobre píxeles, bbox alfa>16
   de la capa gloria redimensionada/posicionada recortado al lienzo,
   px y % máximo/mediana por escena en qa-postrender.json.
   <821px (76%) bloquea; sin medición bloquea.
4. Trazabilidad: render escribe trazabilidad-frames.json con cajas
   personaje/rostro, objeto y gloria medida por frame.

## Regresión
test_v09_rostro_gloria.py, 6 tests: objeto sobre rostro bloquea,
invasión transitoria 1 de 30 frames detectada, recolocar baja bajo
rostro (caso escudo v08), gloria descuenta márgenes transparentes,
gloria recorta al lienzo, gloria px/% por escena.
Suite completa 92/92 OK.

## Evidencia Boabdil v09
mp4 33.033s 1080x1920 30fps 27,324,440 bytes
sha256 5d79c5bd19ea62cd2fdb60481af899f0ec0217b5730b7fb26d82222044dc503e
991 frames inspeccionados, 0 invasiones. Gloria medida escena
0: 1048px 97.0%, 2: 1044px 96.7%, 3: 1044px 96.7%,
4: 1044px 96.7%, 5: 1061px 98.2%; escenas 1 y 6 sin gloria
llamada, null honesto. QA ORO técnico 100, ninguna escena <85.
Comparativa v07/v08/v09 y contacto en producciones/boabdil-v09/.
Sin publicar; Felipe IV espera.
