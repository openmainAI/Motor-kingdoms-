# RECOVERY CHECKPOINT — Mejora 1: QA técnico MP4

Fecha: 2026-12-30
Repositorio: `openmainAI/Motor-kingdoms-`
Rama: `motor-v6`
Base: `1e6f4452af9cd35cc5482686d2b47befe28f220f`
Paquete GPT: sha256 `338cb374d93040936d06006c7e55d59c4d7b8a954ba7a174781ffc427e6185ca`

## Estado
Subir a `motor-v6` NO equivale aprobación. Mejora 1 pendiente revisión
técnica, veto OpenCode y aprobación expresa de Alejandro. No mejora 2,
no merge a `main`, no publicar.

## Implementado
- `qa_tecnico.py`: segunda puerta sobre MP4 decodificado, sin modificar fuente.
- Negros/blancos casi totales >0.30 s, congelación >1.50 s, saltos
  transitorios A-B-A y abruptos fuera de cortes declarados.
- Loudness -19 a -14 LUFS, true peak máximo -1.0 dBTP, falla cerrada
  sin audio/archivo/metadata.
- `render.py`: escribe `qa-tecnico.json`; `ok=true` solo si
  qa_postrender ORO y qa_tecnico pasa.
- Workflow `.github/workflows/qa-tecnico.yml`: NO incorporado todavía
  (ver hueco Actions abajo).

## Evidencia Muse VM 2026-12-30
- `python -m unittest -v test_qa_tecnico`: 15/15 OK en 6.786 s.
- Suite completa base+GPT: 145 tests OK en 23.715 s.
- Boabdil v11 real: ok=true ORO, 991 frames, sin negros/blancos/
  congelados/saltos, -17.77 LUFS, true peak -1.69 dBTP.
- Comparación QA local previo: umbrales GPT más estrictos en audio
  (-19..-14 y -1.0) que QA local (-30..-12 y -0.5); módulo independiente
  evita duplicar QA visual/semántico en qa_postrender.

## Hueco GitHub Actions 2026-12-30 5:41 pm CST
- Workflow exacto del paquete: 978 bytes, sha256
  `c06fec5073db4e66fa61c7760442c44d94698b15162261ef68fcafa2d9eab65a`.
- Intento de incorporarlo a `motor-v6` con la integración GitHub:
  HTTP 403 `Resource not accessible by integration` al crear
  `.github/workflows/qa-tecnico.yml`. La App no tiene permiso workflows.
- GitHub no reconoce el workflow en la rama y no hay run de Actions
  que reportar. CI sigue pendiente, no se afirma PASS de CI.
- Desbloqueo: crear el archivo en GitHub web sobre `motor-v6` con el
  contenido exacto del paquete, o conceder permiso workflows a la App.
  Al incorporarlo, el push a `motor-v6` debe disparar el job
  `qa-tecnico` (checkout, Python 3.12, ffmpeg, unittest, py_compile).
- `main` intacta en `1e6f4452af9cd35cc5482686d2b47befe28f220f`.
  Sin cambios de umbrales ni código QA en esta tarea.

## Huecos / casos no cubiertos
- Tolerancias deliberadas: negro/blanco <=0.30 s y congelado <=1.50 s pasan.
- Sin cortes de escena declarados, cortes editoriales pueden marcarse salto.
- Muestreo 96x170 a 30 fps: defectos sub-frame o muy localizados pueden escapar.
- Pendiente: GitHub Actions resultado, revisión técnica, veto OpenCode.
