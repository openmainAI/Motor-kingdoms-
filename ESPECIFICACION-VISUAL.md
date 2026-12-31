# Especificación visual oficial KingdomsOfSteel (30 dic 2026)

Regla artística: cada elemento parece de la misma obra histórica y
cada segundo justifica su presencia.

## Dos objetivos sin mezclar ni retrasar producción
1. Perfeccionar la pieza en curso: escena, personajes, lugares en
   gloria, objetos heráldicos y composición.
2. Cartografía cinematográfica como capacidad del motor para narrar
   territorios con mapas históricos cuando la narración lo justifique.

## Cartografía condicional
No mapas en todas las escenas. Solo cuando la narración habla de
territorio, reino, frontera o pérdida territorial.
Secuencia: territorio histórico -> protagonista monumental ->
cambio territorial -> acontecimiento pictórico.
Mapa antiguo óleo/grabado de época exacto, territorio resaltado en
color cálido, protagonista lateral grande mirando su territorio,
fundido suave mapa-pintura. Fidelidad histórica: nunca mapa moderno
decorativo ni territorio inventado.

## Aprobación de pieza
- Lugar en gloria: silueta real monumental, integrada, color vivo,
  luz cálida, sin borde de pegatina ni montaña gris encima.
- Objeto heráldico: forma original de la obra, sin tapar rostro,
  nunca vector moderno.
- Variantes/encuadres del protagonista por acontecimiento.
- 3+ planos de profundidad, cámara 2.5D natural, movimiento y
  progresión visual por acontecimiento.
- Continuidad de luz, textura y perspectiva: una misma obra.
- QA 90+ promedio, ninguna escena <85, tabla por Alhambra/objeto/
  personaje/composición/movimiento/narración/continuidad/calidad.
- Comparativa versión anterior vs nueva en frames equivalentes.
- Evidencia en el mp4 terminado, no solo en código.
- Ningún plano se resuelve solo con personaje grande y fondo bonito:
  composición, profundidad, intención, detalle y evolución por escena
  (qa_postrender.escena_con_intencion).

## Regla obligatoria adquisicion/generacion (Alejandro 30 dic 2026, 4:00 pm)
No es sugerencia ni criterio del agente. Buscar primero pintura, oleo,
ilustracion historica o representacion artistica de cualquier epoca
correcta de personaje, objeto, ciudad o acontecimiento. Si es valida,
se usa como referencia y recorte. Si no existe, no se encuentra o la
calidad es insuficiente, reconstruccion Google Flow: oleo historico
cinematografico, textura pictorica autentica, iluminacion natural,
colorimetria equilibrada, arquitectura y vestuario coherentes,
composicion monumental documental. Flow pasa QA antes de entrar.
Nunca sustituir en silencio por generica, foto moderna o render digital.

## Narracion visual inteligente (Alejandro 30 dic 2026, 4:21 pm)
Motor muy inteligente: cuerpo completo NO es regla, depende del guion.
Se llama lo mencionado al nombrarlo: trono, reinos, banderas, caballos,
escudos, pueblos, batallas, paisajes. Si el guion habla de territorio
amplio (ej. rey de Europa y Africa), el mapa entra dando detalles en
ese momento. Ciudad que no esta a nivel de la obra se edita hasta
igualarla: detalle, luz, color, escala e integracion. Cada elemento
con funcion narrativa, nunca plantilla.

## Fondo Google Flow escenario vacio (Alejandro 30 dic 2026, 10:36 pm)
Fondo a fuerzas Google Flow exclusivamente escenario vacio estilo oleo,
sin personajes ni nada (ejemplos salon gotico y ventana piedra).
Nunca retrato protagonista como fondo. Puerta oleo_estricto.validar_fondo:
flow_declarado + escenario_vacio=true + sin_personajes=true +
visual_contract google_flow_oil; retrato/personaje en fondo bloquea.
