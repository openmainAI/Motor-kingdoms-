# RECOVERY CHECKPOINT — Mejora 1: QA técnico MP4

Fecha: 2026-12-30
Repositorio: `openmainAI/Motor-kingdoms-`
Rama: `motor-v6`
Base: `1e6f4452af9cd35cc5482686d2b47befe28f220f`
Paquete GPT: sha256 `338cb374d93040936d06006c7e55d59c4d7b8a954ba7a174781ffc427e6185ca`

## Estado
Subir a `motor-v6` NO equivale aprobación. Mejora 1 pendiente revisión
técnica, veto OpenCode y aprobación expresa de Alejandro. No mejora 2,
no merge a `main`, no publicar. No se autoriza paso a VM ni mejora 2.

## Implementado
- `qa_tecnico.py`: segunda puerta sobre MP4 decodificado, sin modificar fuente.
- Negros/blancos casi totales >0.30 s, congelación >1.50 s, saltos
  transitorios A-B-A y abruptos fuera de cortes declarados.
- Loudness -19 a -14 LUFS, true peak máximo -1.0 dBTP, falla cerrada
  sin audio/archivo/metadata.
- `render.py`: escribe `qa-tecnico.json`; `ok=true` solo si
  qa_postrender ORO y qa_tecnico pasa.
- Workflow `.github/workflows/qa-tecnico.yml`: creado en `motor-v6`
  (ver estado Actions abajo).

## Evidencia Muse VM 2026-12-30
- `python -m unittest -v test_qa_tecnico`: 15/15 OK en 6.786 s.
- Suite completa base+GPT: 145 tests OK en 23.715 s.
- Boabdil v11 real: ok=true ORO, 991 frames, sin negros/blancos/
  congelados/saltos, -17.77 LUFS, true peak -1.69 dBTP.
- Comparación QA local previo: umbrales GPT más estrictos en audio
  (-19..-14 y -1.0) que QA local (-30..-12 y -0.5); módulo independiente
  evita duplicar QA visual/semántico en qa_postrender.

## Estado GitHub Actions 2026-12-30 6:04 pm CST — TERMINADO PASS
- Workflow exacto del paquete: 978 bytes, sha256
  `c06fec5073db4e66fa61c7760442c44d94698b15162261ef68fcafa2d9eab65a`.
- Incorporación previa con la integración GitHub: HTTP 403
  `Resource not accessible by integration` (App sin permiso workflows).
- Workflow creado después en GitHub web sobre `motor-v6`, commit
  `dd41560152bfa76e2233cc5ede9a3fca5cd7b5e4`
  (ci: agregar QA tecnico MP4 Kingdoms).
- Run disparado por push:
  https://github.com/openmainAI/Motor-kingdoms-/actions/runs/52864366562
- Estado verificado 5:56 pm CST: job `qa-tecnico` en **Queued**,
  esperando runner `ubuntu-latest`.
- Resultado verificado en vivo 6:04 pm CST: run **Completed / Success**,
  duración total 19m 20s (incluye espera en cola).
- Job único `qa-tecnico`: **succeeded en 23s**.
  https://github.com/openmainAI/Motor-kingdoms-/actions/runs/52864366562/job/163653674137
- Pasos del job, todos con éxito: Set up job, Checkout, Python 3.12,
  Instalar FFmpeg, Ejecutar pruebas MP4 sinteticas,
  Compilar puerta e integracion, Post Python 3.12, Post Checkout,
  Complete job.
- Anotación: 1 warning en Complete job — Node.js 20 deprecated;
  actions/checkout@v4 y actions/setup-python@v5 forzadas a Node.js 24.
  No afecta el resultado PASS.
- Logs completos: requieren iniciar sesión en GitHub
  ("Sign in to view logs"); sin sesión solo se ven pasos y anotación.
- `main` intacta en `1e6f4452af9cd35cc5482686d2b47befe28f220f`,
  verificado 6:05 pm CST. Sin cambios de umbrales ni código QA.
- Chequeo programado `actions-qa-tecnico-check` desactivado tras
  confirmar el resultado.

## Huecos / casos no cubiertos
- Tolerancias deliberadas: negro/blanco <=0.30 s y congelado <=1.50 s pasan.
- Sin cortes de escena declarados, cortes editoriales pueden marcarse salto.
- Muestreo 96x170 a 30 fps: defectos sub-frame o muy localizados pueden escapar.
- Pendiente: revisión técnica, veto OpenCode y aprobación expresa de
  Alejandro (aprobación ejecutiva). CI PASS no aprueba la mejora 1.
  No paso a VM, no mejora 2, no merge a `main` sin su sí.

## Veto OpenCode Redmi y resolución 2026-12-30 8:05 pm CST
- Dictamen inicial: REQUEST CHANGES (4 cambios).
- Correcciones motor-v6: audio ausente bloquea sin LUFS/true peak;
  negro ratio 0.995 luma<=16 media<=20 claroscuro pasa;
  shutil.which ffmpeg/ffprobe separado rutas explícitas;
  timeout dinámico duración/resolución/FPS piso 60 techo 1800,
  Popen select+deadline kill.
- Commits qa 006ef9ff73620dc4815ae037c4988c0c92b89a68 tests fb8029e373509b93069472f05967d4c0089d9fc7.
- QA 22/22, suite motor 152/152.
- CI run #2 (commit qa 006ef9f, tests aun 15): PASS
  https://github.com/openmainAI/Motor-kingdoms-/actions/runs/52883831632
- CI run #3 final (commit tests fb8029e, 22 tests en motor-v6):
  https://github.com/openmainAI/Motor-kingdoms-/actions/runs/52883843013
  Workflow QA tecnico MP4 Kingdoms, job qa-tecnico, 35 s.
- HEAD checkpoint ed46e68 solo docs: workflow paths no incluye
  RECOVERY_CHECKPOINT.md, por eso no dispara run nuevo.
- Re-auditoría OpenCode Redmi: APPROVE 22/22 hashes idénticos.
- main intacta 1e6f4452af9cd35cc5482686d2b47befe28f220f.
- Aprobación ejecutiva pendiente. No mejora 2.

## Validación VM Mejora 1 (30 dic 2026)
- SHA: 12f818c22eab114281872f0fb0bdfc6a1503233a
- test_qa_tecnico: Ran 22 tests in 8.736s OK
- Suite: Ran 152 tests in 22.269s OK (skipped=1)
- Boabdil v11: ORO, -17.77 LUFS, -1.69 dBTP, sha256 f6bed6f4c6221b3234310f6b83f9f5fbdef28554a811f10bb7c59a8c350f1d2a intacto
- Veto OpenCode APPROVE, revisión técnica aprobada.
- Skipped=1 identificado: test_director.test_objeto_aparece_en_frame, motivo "sin produccion boabdil-v04" en clon VM (producción no incluida en repo). No oculta fallo QA técnico; 22/22 MP4 corrieron.
- Cambio fondo Flow vacio oleo sin personajes, rama motor-v6.

## Correcciones editoriales post-auditoría (30 dic 2026)
- preparador: identidad estricta sin regla, reglas aixa/gelmirez/santiago/lucena/ronda/malaga/zagal/batallador, evidencia proveedores por recurso, validar_evidencia_busqueda bloquea inventario sin búsqueda ni fallback declarado.
- director: entidades_sin_llama bloquea narrados sin LLAMA.
- render: sin máscara oval gloria, fondo retrato rechazado, variantes obligatorias >=3 escenas, clamp primer plano ancho<=1000, escudo <=480 salvo detalle.
- qa_postrender: objetos sobre cuerpos, duplicados, títulos zona segura.
- urraca: recorte personaje relleno>75%, bordes rectos, cortado, fantasma.
- repeticion: misma obra fuente y retrato base sin variantes.
- CI: suite completa discover, paths *.py.
- Suite local: 177 tests OK (skipped=1 justificado).

## M1-M12 (31 dic 2026)
- movimientos.py + test_movimientos.py (16 pruebas: seleccion/no activacion/ejecucion/v03/QA).
- director_visual.plan incluye movimientos por escena con motivo narrativo.
- render consume parametros_frame en frame/personaje/objeto/fondo/atmosfera; trazabilidad registra movimientos; qa-movimientos.json puerta.
- Suite local: 193 tests OK (skipped=1 justificado boabdil-v04).
- Adquisicion Urraca v01: asset_candidates sha256 134b0eaf1b3a0d0bec27a632640379c6f21ee77a38210d858f3594a5c587f063, contacto 3f6e3c06948eb110b4b6433b02a10444b64b5454a4e1975a0672cbff937d1777, 0 aprobados, no COMPLETE/render, main intacta.

## P0/P1 GPT quirurgico (31 dic 2026)
- render.py: fuera bob escala, deriva lateral, pies oscilantes,
  gloria/objeto flotantes (math.sin eliminado), rehook automatico
  eliminado (solo M12), spring amortiguada, gloria parallax M2.
- movimientos.py: parallax monotono fondo<gloria<personaje, hook sin
  coseno, qa_movimiento_medido en qa_ejecucion (amplitud reposo,
  ratio escala, velocidad px/s, salto escala/frame).
- repeticion.py: huella dHash 64b misma obra disfrazada bloquea,
  continuidad_declarada ambas escenas excepcion.
- director_visual.py: push-in lento, personaje reposo estable.
- test_p0_p1_gpt.py: 8 regresiones. Suite 207 OK skipped=1.
- Muse unico escribe GitHub (decision Alejandro 31 dic 2026).
