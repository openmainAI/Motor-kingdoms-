# SKILL KINGDOMS DORADO v03 — llamar objetos

## Regla madre
Si la voz lo nombra, el objeto aparece en ese segundo. Si no lo nombra, no existe en pantalla.

## Estilo aprobado v03
- Fondo placa palacio o escenario oleo, fijo por escena.
- Personaje recorte completo transparente, sin borde blanco, una identidad por personaje.
- Titulo corto serif marfil arriba, cambia con cada llamada. Sin subtitulos de frase.
- Castillos/lugares atras en gloria al nombrarse, distintos entre si.
- Personaje centro se desplaza a izquierda cuando entra rival por derecha. Sin encime.
- Movimiento continuo suave, hooks visuales cada 2-5 segundos.
- Cancelado: coronas gigantes, anillo, Pamplona, letrero rojo HUECO.

## Flujo
1. Guion con disparadores VOZ/LLAMA.
2. Audio primero, timestamps por llamada.
3. Busqueda al instante por objeto nombrado: oleo museo primero, QA 8+/10,
   maximo 2 rondas, luego Flow/HF oleo declarado. Banco solo assets aprobados reutilizables.
4. Inventario obligatorio: fuente, licencia, archivo, bytes, sha256,
   dimensiones, recorte, escena, segundo, QA. Sin inventario completo no hay render.
5. Motor dirige: zona, profundidad, escala, keyframes.
6. Adaptador PIL monta. Remotion solo si PIL se queda corto.
7. QA: objeto corresponde a lo narrado, recorte limpio, sin encime, titulo correcto.
8. Sin visto del jefe no se renderiza final ni se publica.

## Archivo
ARCHIVO_NO_USAR no se carga ni se usa como referencia. Version aprobada congelada:
cambios minimos, nunca reconstruir de cero perdiendo la buena.
