# Cierre brechas director semantico (30 dic 2026)
Auditoria: commits cd88ecdab3c4 + ee89408694d0, 120/120 tests base,
5 ejemplos correctos en plan; defecto: render solo consumia escala
evolucion, no encuadre. Semantica lexico sin negacion/exigencia.
Cambios:
1. director_visual.analizar_narrativa: modalidad entrega_realizada /
   negativa / exigencia, agente, paciente, causa, consecuencia.
   Boabdil entrego llaves = detalle_objeto_con_actores; se nego =
   primer_plano_tension objeto retenido; Fernando exigio =
   plano_medio_tension_dos_actores. Decisiones distintas, tests.
2. render.ENCUADRE_RENDER + parametros_encuadre: primer plano escala
   1.42 crop superior 0.55; general 0.60; detalle protagonista 0.80
   desplazado y objeto x1.35; medio monumental 1.0; tension 0.88.
   Trazabilidad por frame encuadre_plan + composicion medida px.
3. qa_postrender.qa_plan_llega_mp4 integrado a evaluar_mp4: bloquea
   sin trazabilidad, encuadre render != plan, primer plano sin
   protagonista >=1050px, general >1050px, detalle objeto <650px.
4. EVALUACION_MODELO_API: no conectar todavia, costo 0 sin conectar,
   1 llamada/guion si se aprueba, riesgos y mitigacion, Muse director.
Evidencia: evidencia-encuadres-render.jpg frames reales Boabdil v11
por escena, protagonista medido 752px general a 1560px primer plano,
QA plan->frame OK. Pruebas 130/130.
Defectos honestos: comprension determinista mejorada, no IA real;
agente/paciente por orden de nombres, puede fallar en frases
complejas; objeto detalle escena 3 entra 19.42s, frame medio aun
sin objeto. No terminado: auditoria independiente decide.
