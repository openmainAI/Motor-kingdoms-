# Mejoras director: 4 correcciones auditoria externa + director visual

Orden Alejandro 30 dic 2026 12:18 pm. Sin publicar.

## 1. Sincronizador robusto (sincronizador.py)
Registro por aparicion: entidad, tipo, mencion numero, inicio/fin voz,
entrada visual, confianza, recurso, alias usado. Nombres completos y
alias, menciones repetidas en orden, re-llamada sin mencion nueva =
presencia continua declarada. Sin whisper-palabras.json: Whisper Groq
si clave en env; si cae, reparto por palabras estimado con
incertidumbre, nunca exacto inventado. Primera aparicion obligatoria
sin tiempo bloquea el render. Boabdil v04: 17 apariciones, fuente
whisper-palabras, Escudo entra 19.42 s al decir llaves de la Alhambra.

## 2. Objetos renderizables (render.py objeto)
Escudo/espada/estandarte con entrada sincronizada, primer plano
lateral, punch-zoom de enfasis, sombra de papel y salida suave.
Lugar/objeto solo actuan en escenas donde fueron llamados
(llamado_en_escena en motor), no persisten como pegatina.
Test: objeto aparece en frame, diff de zona > umbral.

## 3. Interpolador de keyframes (render.interpolar_keyframes)
Render consume actor keyframes del motor e interpola x/y/escala/
opacidad con easing. Test de continuidad sin brinco entre escenas.

## 4. QA post-render (qa_postrender.py)
Frames reales del mp4: recurso presente, desface entrada, recorte
limpio, integracion gloria, jerarquia, movimiento continuo,
repeticion entre escenas, cierre payoff. Nota por escena, promedio
>=90 oro, ninguna <85, bloqueo critico si falta recurso. La nota
geometrica anterior queda como subnota.
Boabdil v04: notas [100,100,100,100,100,100,100] promedio 100 ORO
tecnico. Autocalificacion artistica honesta: 8.7/10, no 10: bustos,
Fernando secundario chico, escudo vector moderno brillante contra
oleo y encime leve con el gorro de Boabdil. Contra v03 8.6/10 y
auditoria externa 78/100 de la v02: objeto y sincronizacion reales
suben, el limite sigue siendo asset busto.

## 5. Director visual (director_visual.py)
Plan por acontecimiento en plan-visual.json: obligatorios nombrados,
complementarios con funcion (heraldica, arquitectura por profundidad,
objeto primer plano), decorativos, evolucion del protagonista segun
gana/pierde poder. Complementarios solo con identidad exacta/licencia
o Flow/HF declarado; sin asset quedan propuestos para visto.

## 6. ESTADO.md + banco/indice.json en repo
Solo indice, sin assets binarios.

## Prueba real Boabdil v04
- producciones/boabdil-v04/boabdil-v04-1080x1920.mp4
  10,253,678 bytes, 33.033 s, 1080x1920, 30 fps,
  sha256 4db402454366df4069e03d1cdbdf99a5f2b9087144afd2e0d12fd7383b4883f0
- Objeto real: escudo Reyes Catolicos 1492-1504, Commons CC BY-SA 3.0,
  credito en caption obligatorio si se publica.
- Contacto: producciones/boabdil-v04/contacto-v04.jpg
- Pruebas: 61/61 OK (56 existentes + 5 nuevas test_director).
