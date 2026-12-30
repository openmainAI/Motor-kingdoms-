# Mejoras Urraca v03 integradas al motor (30 dic 2026)
Orden Alejandro 11:17-11:18 am: 7 mejoras + TODO impecable y TODO recortado.

1. Cuerpo completo primero: urraca.clasificar_recorte (proporcion/pies/borde),
   rankear_candidatos figura completa; busto marcado exige_ocultar_corte y
   render recorta central 70% con corte fuera de encuadre. Boabdil/Isabel/
   Fernando = busto declarado, no cuerpo completo.
2. Gloria sin marco: render.gloria silueta/mascara suave + sombra papel,
   sin tarjeta rectangular. QA rechaza marco_rectangular/tarjeta.
3. Coreografia teatro motor._layout_characters: protagonista centro 70%
   (1344px), con rival izquierda 65% y rival derecha 60%, secundario
   centro-fondo 45% opacidad 0.82, personaje no llamado sale de escena,
   encime medido en caras (hombros pueden solapar en busto).
4. Entrada al nombrar: whisper-palabras.json (95 palabras) nombrados
   Boabdil 1.5, Granada 2.66, Fernando 5.34, Isabel 6.28, Alhambra 11.84.
   Render retrasa entrada de rival/lugar al segundo nombrado: desface 0.0s
   por construccion (meta <0.2). Fallback reparto_por_palabras declarado.
5. Fondo placa: urraca.fondo_ok exige lado mayor >=1920 o marca suave;
   sha quemado en banco rechaza reciclado. Granada 3913 nitido;
   Boabdil 1600, Fernando 1445, Alhambra 1200 suaves declarados.
6. Hook frame0: gate titulo serif marfil + protagonista visible >=60%.
   Boabdil v03 frame0 BOABDIL 1482, protagonista 70%, ok.
7. Puerta QA90: qa_visual por escena + urraca.puerta_qa promedio;
   <85 bloquea, 85-89 mejorar, >=90 oro. Integrado en render.py.
   Boabdil v03 notas [100,95,100,100,100,100,100] promedio 99.3 ORO.

Regla dura TODO impecable y TODO recortado: urraca.recorte_impecable
rechaza rectangular/tarjeta (relleno bbox >92%), borde blanco/halo,
fantasma (semi >18%) y roto (fragmentos resto >12%) en personaje, lugar
u objeto. Preparador fuerza transparencia en todo recurso y bloquea en
prepare; render bloquea antes de mp4. Sin impecable: cambiar obra o
Flow/HF declarado.

Pruebas: 56/56 OK (50 existentes + 6 test_urraca).
Render real Boabdil v03 con render integrado:
producciones/boabdil-v03/boabdil-v03-1080x1920.mp4
11,183,054 bytes, 33.033s, 1080x1920, 30fps, 991 frames,
sha256 56c0ca635f54e7c01cb4c03b10eab2e8886057afb3185055d2994b95d0296cf5
Contacto: producciones/boabdil-v03/contacto-v03.jpg
Comparacion Urraca: protagonista 70% solo / 61% con rival, encimes cara 0,
gloria silueta sin marco, hook frame0 ok. Defectos: bustos no cuerpo
completo, Fernando secundario chico al frente, gloria Alhambra es escena
interior, lugares persisten en cierre. Autocalificacion 8.6/10 vs 8.3 v01.
Sin publicar.
