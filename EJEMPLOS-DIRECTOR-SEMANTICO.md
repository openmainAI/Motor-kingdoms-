# Ejemplos director semantico (salida real del motor, sin creditos)

## Beat 0 t=0.0s: Urraca hereda el trono de Leon y Castilla.
- Que sucede: ['coronacion'] | Entidades: {'objeto': ['trono']}
- Encuadre: plano_medio_monumental | Foco: protagonista_y_lugar | Camara: parallax_gloria_detras_protagonista
- Cartografia: {'usar': False, 'motivo': 'sin acontecimiento territorial: no decorativo'}
- Recursos: [('Urraca', 'en_inventario_oleo'), ('Leon', 'solicitar_flow_declarado'), ('trono', 'solicitar_flow_declarado')]

## Beat 1 t=5.0s: Boabdil entrega las llaves de la Alhambra.
- Que sucede: ['entrega'] | Entidades: {'objeto': ['llaves']}
- Encuadre: detalle_objeto_con_actores | Foco: llaves | Camara: punch_zoom_al_objeto_al_nombrarlo
- Cartografia: {'usar': False, 'motivo': 'sin acontecimiento territorial: no decorativo'}
- Recursos: [('Boabdil', 'en_inventario_oleo'), ('Escudo', 'solicitar_flow_declarado'), ('llaves', 'solicitar_flow_declarado')]

## Beat 2 t=10.0s: La caballeria carga y la batalla decide el reino.
- Que sucede: ['batalla'] | Entidades: {'animal': ['caballeria'], 'territorio': ['reino']}
- Encuadre: plano_general_accion | Foco: accion | Camara: travelling_lateral_parallax_capas
- Cartografia: {'usar': False, 'motivo': 'sin acontecimiento territorial: no decorativo'}
- Recursos: [('Boabdil', 'en_inventario_oleo'), ('caballeria', 'solicitar_flow_declarado'), ('reino', 'solicitar_flow_declarado')]

## Beat 3 t=15.0s: Pierde el territorio, la frontera se parte y el reino cae.
- Que sucede: ['perdida', 'viaje'] | Entidades: {'territorio': ['reino', 'territorio', 'frontera']}
- Encuadre: plano_medio_monumental | Foco: protagonista_y_lugar | Camara: parallax_gloria_detras_protagonista
- Cartografia: {'usar': True, 'motivo': 'territorio/frontera/conquista/perdida narrado'}
- Recursos: [('Boabdil', 'en_inventario_oleo'), ('reino', 'solicitar_flow_declarado'), ('territorio', 'solicitar_flow_declarado'), ('frontera', 'solicitar_flow_declarado')]

## Beat 4 t=20.0s: Muere encerrada, sola, sin corona ni pueblo.
- Que sucede: ['coronacion', 'muerte', 'encierro'] | Entidades: {'objeto': ['corona'], 'ciudad': ['pueblo'], 'pueblo': ['pueblo']}
- Encuadre: primer_plano | Foco: rostro | Camara: push_in_lento_sobre_rostro
- Cartografia: {'usar': False, 'motivo': 'sin acontecimiento territorial: no decorativo'}
- Recursos: [('Juana', 'solicitar_flow_declarado'), ('corona', 'solicitar_flow_declarado'), ('pueblo', 'solicitar_flow_declarado'), ('pueblo', 'solicitar_flow_declarado')]
