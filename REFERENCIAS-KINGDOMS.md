# Referencias Kingdoms — tablero y gramática de escenas

Orden Alejandro 30 dic 2026 1:55 pm, referencias GPT. Sin módulos
nuevos antes de demostrar escena: esto se aplica sobre motor/render/
director/sincronizador/QA existentes. Todo óleo estricto, TODO
recortado impecable, base Urraca v03, 2.5D teatro de papel.

## Referencia maestra compuesta

| Referencia | Qué se toma | Qué NO se copia |
|---|---|---|
| Little Shadow Emperors | Dirección artística pictórica tipo fresco; capas parallax; IA + retoque manual; mismo lenguaje visual para personajes, mapas y genealogías | Su estilo exacto ni sus assets |
| VIA History | Collage de papel; el mapa cuenta la historia; distingue fuente histórica vs reconstrucción; declara IA | Formato largo documental tal cual |
| HistoryMarche | Claridad de acción y acontecimientos: quién hace qué, dónde, contra quién | Mapas vectoriales modernos como base (óleo estricto manda) |
| Past in Color | Capas de profundidad; cámara con velocidades distintas por plano; sonido ligado al movimiento | Colorización foto como protagonista |
| Kings and Generals | Proceso guion → escenas → recursos → composición, en ese orden, sin renderizar antes de inventario | Su identidad visual de mapa animado |

Síntesis Kingdoms: fresco óleo vivo en 2.5D, collage de papel con
sombra, acción clara por acontecimiento, mapa solo cuando la
narración lo requiere, fuente vs reconstrucción declarado en
bitácora/caption según licencia, IA solo Flow/HF declarado.

## Arquitectura de escena: 6 capas

1. **Fondo pintura HD vivido**: placa óleo >=1920px lado mayor,
   saturado, luz cálida, textura conservada, sin blur ni oscurecer.
   Contrato visual + SHA aprobado o no hay render.
2. **Profundidad**: montañas, arquitectura, humo, ejércitos,
   estandartes. Plano medio recortado, parallax más lento que el
   protagonista, sombra de contacto. Nada flotante.
3. **Gloria y protagonista monumental**: lugar en gloria grande
   detrás, >=76% del ancho (940px = 87% hoy), protagonista delante
   65-75% del alto, variantes por acontecimiento, nunca uno solo
   estático. Hook frame 0 con conflicto.
4. **Objetos con intención narrativa**: escudo, espada, corona,
   llaves. Entran al nombrarlos (sincronizador por palabra), tamaño
   según tipo/llamada, nunca invaden el rostro, acción visual clara:
   si la voz dice "entregó las llaves", el objeto entra y actúa en
   ese segundo, no decora.
5. **Cartografía cuando la narración requiera**: mapas, rutas,
   territorios solo si el guion los llama (avance, cerco, exilio,
   frontera). Mapa decorativo prohibido. En óleo/época o Flow
   declarado, mismo lenguaje pictórico que personajes.
6. **Cámara**: parallax por plano a velocidades distintas, zoom de
   énfasis en palabra clave, transiciones continuas por keyframes
   interpolados, sonido ligado al movimiento (golpe en entrada,
   ambiente en gloria, silencio antes del payoff).

## Gramática de escenas

Cada escena se escribe y se verifica así, antes de renderizar:

- **Personaje**: quién manda en pantalla, variante según
  acontecimiento (hereda, guerra, entrega, suspiro, exilio),
  posición y jerarquía contra rival/secundario, entrada al nombrarlo.
- **Objeto**: qué objeto actúa, en qué segundo exacto entra, qué
  acción cuenta (entrega, amenaza, coronación), tamaño y zona sin
  tapar rostro, salida al cerrar el bloque.
- **Fondo**: placa óleo HD vivida por acontecimiento, encuadre y
  zoom distintos por escena, nunca el mismo fondo quieto.
- **Acción**: un acontecimiento claro por bloque; cada frase mete,
  desplaza o escala al menos una pieza; secundarios salen o se
  apartan, no se acumulan en fila.
- **Cámara**: velocidad por plano (fondo lento, gloria medio,
  protagonista/objeto rápido), punch-zoom en palabra clave,
  movimiento continuo, nada quieto más de 1.2 s.
- **Sonido**: golpe/ambiente/silencio ligados a entrada y payoff,
  sin tapar la voz Guille.

Prohibido: tarjetas rectangulares, retratos estáticos todo el reel,
mapas decorativos, elementos flotantes sin sombra de contacto,
movimiento sin correspondencia con la voz, vector/foto moderna/
fondo azul digital.

## Estándar óleo y recortes

- visual_contract por recurso, variante y fondo: historical_oil,
  source_kind museum_oil/historical_painting/period_representation/
  google_flow_oil/hf_oil, medium óleo, source_url, rights verified,
  flags vector/modern_photo/digital_flat/cgi_3d en False explícito,
  style_score >= 9, reviewer Muse, reviewed_asset_sha256 = archivo.
- Recorte PNG silueta cuerpo completo cuando exista; busto marcado
  con corte fuera de encuadre; sin borde blanco, halo, fantasma ni
  rectángulo; verificado en verde y claro.
- Fuente vs reconstrucción: óleo museo = fuente; Flow/HF =
  reconstrucción declarada, nunca disfrazada de museo. Crédito en
  caption solo si la licencia lo exige; IA solo etiqueta plataforma.

## Demo escena Boabdil contra referencias

Producción boabdil-v07: escena entrega 1492 con fondo Pradilla HD
vivido (capa 1), gloria Granada 87% detrás (capa 2/3), Boabdil
variante retrato monumental (capa 3), escudo heráldico óleo entrando
a los 19.42 s al decir "llaves de la Alhambra" (capa 4, objeto con
intención), cámara parallax + punch-zoom y golpe sonoro en la
entrega (capa 6). Sin mapa porque la narración de ese bloque no lo
requiere (capa 5 solo cuando el guion llama ruta/territorio).
QA: aparición real medida en frame del mp4, gloria >=76%, fondo
saturación puerta, objeto fuera del rostro, promedio >=90 ORO.
