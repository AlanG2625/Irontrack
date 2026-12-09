import unittest

import flet as ft

import base_datos
import componentes
import temas
from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls
from vistas import vista_entrenamiento_activo, vista_rutinas


class TestF6BloquesYTemas(IsolatedDBTestCase):
    def test_temas_calistenia_y_running(self):
        tema_cal = temas.obtener_tema_modalidad("Calistenia")
        self.assertEqual(tema_cal["primario"], "#0BDE1D")
        self.assertEqual(tema_cal["fondo"], "#000000")
        self.assertEqual(tema_cal["texto"], "#FFFFFF")
        self.assertFalse(tema_cal["usar_imagen_fondo"])

        tema_run = temas.obtener_tema_modalidad("Running")
        self.assertEqual(tema_run["primario"], "#F57E07")
        self.assertEqual(tema_run["fondo"], "#000000")
        self.assertEqual(tema_run["texto"], "#FFFFFF")
        self.assertFalse(tema_run["usar_imagen_fondo"])

        tema_gym = temas.obtener_tema_modalidad("Gimnasio")
        self.assertEqual(tema_gym["primario"], "#0ef8ff")
        self.assertTrue(tema_gym["usar_imagen_fondo"])

        page = MockPage()
        page.drawer = ft.NavigationDrawer(
            controls=[ft.Container(), ft.Text("MENÚ IRONTRACK")]
        )
        temas.aplicar_tema_pagina(page, "Calistenia")
        self.assertEqual(page.bgcolor, "#000000")
        self.assertEqual(page.drawer.controls[1].color, "#0BDE1D")

        temas.aplicar_tema_pagina(page, "Running")
        self.assertEqual(page.bgcolor, "#000000")
        self.assertEqual(page.drawer.controls[1].color, "#F57E07")

    def test_persistencia_bloques_calistenia_y_tipo_objetivo(self):
        uid = base_datos.registrar_usuario(
            nombre="Atleta Calistenia",
            correo="cal_bloques@irontrack.test",
            password="Password123!",
            edad=24,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-12-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)

        existentes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        niveles_piramide = base_datos.generar_niveles_piramide("completa", 2, 10, 2)
        self.assertEqual(niveles_piramide, [2, 4, 6, 8, 10, 8, 6, 4, 2])
        self.assertEqual(
            base_datos.generar_niveles_piramide("ascendente", 2, 6, 2), [2, 4, 6]
        )
        self.assertEqual(
            base_datos.generar_niveles_piramide("descendente", 2, 6, 2), [6, 4, 2]
        )

        ejercicios = [
            {
                "ejercicio": "DOMINADAS",
                "series": "10",
                "repeticiones": "5",
                "descanso": "60 SEG",
                "bloque_id": 1,
                "tipo_bloque": "emom",
                "bloque_nombre": "EMOM Tirón",
                "bloque_config": {"duracion_minutos": 10, "rondas": 10},
                "tipo_objetivo": "reps",
            },
            {
                "ejercicio": "FLEXIONES",
                "series": "8",
                "repeticiones": "20 SEG",
                "descanso": "10 SEG",
                "bloque_id": 2,
                "tipo_bloque": "tabata",
                "bloque_config": {"trabajo_seg": 20, "descanso_seg": 10, "intervalos": 8},
                "tipo_objetivo": "tiempo",
            },
            {
                "ejercicio": "FONDOS",
                "series": "9",
                "repeticiones": "2-4-6-8-10-8-6-4-2",
                "descanso": "45 SEG",
                "bloque_id": 3,
                "tipo_bloque": "piramide",
                "bloque_config": {
                    "modalidad_piramide": "completa",
                    "niveles": niveles_piramide,
                    "descanso_entre_niveles_seg": 45,
                },
                "tipo_objetivo": "reps",
            },
            {
                "ejercicio": "PLANCHA",
                "series": "3",
                "repeticiones": "20",
                "descanso": "90 SEG",
                "descanso_ejercicio": "15 SEG",
                "bloque_id": 4,
                "tipo_bloque": "circuito",
                "bloque_config": {
                    "rondas": 3,
                    "descanso_entre_ejercicios_seg": 15,
                    "descanso_entre_rondas_seg": 90,
                },
                "tipo_objetivo": "tiempo",
            },
        ]
        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="CALISTENIA BLOQUES",
            ejercicios=ejercicios,
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Intermedio",
            usuario_id=uid,
            modalidad="Calistenia",
        )

        leidos = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        self.assertEqual(len(leidos), 4)
        self.assertEqual(leidos[0]["tipo_bloque"], "emom")
        self.assertEqual(leidos[0]["bloque_config_dict"]["duracion_minutos"], 10)
        self.assertEqual(leidos[1]["tipo_bloque"], "tabata")
        self.assertTrue(leidos[1]["bloque_config_dict"]["es_clasico"])
        self.assertEqual(leidos[2]["tipo_bloque"], "piramide")
        self.assertEqual(leidos[2]["bloque_config_dict"]["niveles"], niveles_piramide)
        self.assertEqual(leidos[3]["tipo_bloque"], "circuito")
        self.assertEqual(leidos[3]["tipo_objetivo"], "tiempo")

        bloques = base_datos.agrupar_rutina_en_bloques(leidos)
        self.assertEqual(
            [b["tipo_bloque"] for b in bloques],
            ["emom", "tabata", "piramide", "circuito"],
        )

    def test_componentes_tarjetas_bloques_y_colores_modalidad(self):
        items = [
            {
                "ejercicio": "DOMINADAS",
                "series": "10",
                "repeticiones": "5",
                "descanso": "60 SEG",
                "bloque_id": 1,
                "tipo_bloque": "emom",
                "bloque_config": {"duracion_minutos": 10, "rondas": 10},
                "tipo_objetivo": "reps",
            },
            {
                "ejercicio": "PLANCHA",
                "series": "8",
                "repeticiones": "20 SEG",
                "descanso": "10 SEG",
                "bloque_id": 2,
                "tipo_bloque": "tabata",
                "bloque_config": {"trabajo_seg": 20, "descanso_seg": 10, "intervalos": 8},
                "tipo_objetivo": "tiempo",
            },
        ]
        vista_cal = componentes.crear_vista_ejercicios(
            items, escala=1.0, ancho=400, modalidad="Calistenia"
        )
        textos = "\n".join(collect_texts(vista_cal))
        self.assertIn("EMOM", textos)
        self.assertIn("TABATA CLÁSICO", textos)
        self.assertEqual(vista_cal.controls[0].border.top.color, "#0BDE1D")

        pantalla_run = componentes.crear_pantalla(ft.Text("Running"), modalidad="Running")
        self.assertEqual(pantalla_run.bgcolor, "#000000")
        self.assertIsNone(pantalla_run.image)

        vista_run = componentes.crear_vista_ejercicios(
            [("RODAJE Z2", "1", "30 MIN", "---")],
            escala=1.0,
            ancho=400,
            modalidad="Running",
        )
        self.assertEqual(vista_run.controls[0].border.left.color, "#F57E07")

    def test_editor_agrega_bloques_emom_tabata_piramide(self):
        uid = base_datos.registrar_usuario(
            nombre="Editor Calistenia",
            correo="ed_cal@irontrack.test",
            password="Password123!",
            edad=25,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-12-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)
        page = MockPage(width=420, height=820)
        refrescado = []
        vista_rutinas.abrir_modal_edicion(
            page, "Martes", "TIRÓN", lambda: refrescado.append(True)
        )
        self.assertEqual(len(page.overlay), 1)
        for etiqueta in ("+ EMOM", "+ TABATA", "+ PIRÁMIDE"):
            btns = find_controls(
                page.overlay[0],
                lambda c, e=etiqueta: getattr(c, "on_click", None) is not None
                and e in collect_texts(c),
            )
            self.assertEqual(len(btns), 1, f"Falta botón {etiqueta}")
            btns[0].on_click(None)

        tfs_ej = find_controls(
            page.overlay[0],
            lambda c: isinstance(c, ft.TextField) and c.label == "Ejercicio",
        )
        for idx, tf in enumerate(tfs_ej, start=1):
            if not (tf.value or "").strip():
                tf.value = f"CAL EJ {idx}"

        btn_guardar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR CAMBIOS" in collect_texts(c),
        )[0]
        btn_guardar.on_click(None)
        self.assertEqual(len(refrescado), 1)

        martes = base_datos.obtener_rutina_dia(
            "Martes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        tipos = {r["tipo_bloque"] for r in martes}
        self.assertTrue({"emom", "tabata", "piramide"}.issubset(tipos))

    def test_entrenamiento_activo_etapas_y_ejecucion_bloques(self):
        emom_etapas = vista_entrenamiento_activo.calcular_etapas_emom(
            {"duracion_minutos": 5, "rondas": 5},
            [{"nombre": "DOMINADAS", "reps": "5", "tipo_objetivo": "reps"}],
        )
        self.assertEqual(len(emom_etapas), 5)
        self.assertEqual(emom_etapas[0]["duracion_seg"], 60)

        tabata_etapas = vista_entrenamiento_activo.calcular_etapas_tabata(
            {"trabajo_seg": 20, "descanso_seg": 10, "intervalos": 8},
            [{"nombre": "FLEXIONES"}],
        )
        self.assertEqual(len(tabata_etapas), 15)  # 8 trabajo + 7 descansos
        self.assertEqual(tabata_etapas[0]["fase"], "trabajo")
        self.assertEqual(tabata_etapas[1]["fase"], "descanso")

        pir_etapas = vista_entrenamiento_activo.calcular_etapas_piramide(
            {"modalidad_piramide": "ascendente", "niveles": [2, 4, 6], "descanso_entre_niveles_seg": 30},
            [{"nombre": "L-SIT", "tipo_objetivo": "tiempo"}],
        )
        self.assertEqual([e["objetivo"] for e in pir_etapas], [2, 4, 6])
        self.assertEqual(pir_etapas[0]["unidad"], "SEG")

        circ_etapas = vista_entrenamiento_activo.calcular_etapas_circuito(
            {"rondas": 3, "descanso_entre_ejercicios_seg": 15, "descanso_entre_rondas_seg": 90},
            [{"nombre": "FLEXIONES", "reps": "10", "tipo_objetivo": "reps"}],
        )
        self.assertEqual(len(circ_etapas), 3)
        self.assertEqual(circ_etapas[0]["descanso_entre_ejercicios_seg"], 15)

        datos = [
            {
                "ejercicio": "DOMINADAS",
                "series": "10",
                "repeticiones": "5",
                "descanso": "60 SEG",
                "bloque_id": 1,
                "tipo_bloque": "emom",
                "bloque_config": {"duracion_minutos": 10, "rondas": 10},
                "tipo_objetivo": "reps",
            },
            {
                "ejercicio": "PLANCHA",
                "series": "3",
                "repeticiones": "10,20,30",
                "descanso": "30 SEG",
                "bloque_id": 2,
                "tipo_bloque": "piramide",
                "bloque_config": {
                    "modalidad_piramide": "ascendente",
                    "niveles": [10, 20, 30],
                    "descanso_entre_niveles_seg": 30,
                },
                "tipo_objetivo": "tiempo",
            },
        ]
        page = MockPage(width=420, height=820)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="CALISTENIA",
            ejercicios_datos=datos,
            abrir_menu=lambda _: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
            modalidad="Calistenia",
        )
        self.assertEqual(page.bgcolor, "#000000")
        textos = "\n".join(collect_texts(page.controls[0]))
        self.assertIn("EMOM", textos)
        self.assertIn("MINUTO 1 DE 10", textos)
        self.assertIn("COMPLETAR MINUTO 1", textos)

        bloques = page.data["entrenamiento_activo"]["bloques"]
        self.assertEqual(
            vista_entrenamiento_activo._tiempo_trabajo_bloque(
                bloques[0], page.data["entrenamiento_activo"]["lista_ejercicios"]
            ),
            60,
        )
        self.assertEqual(
            vista_entrenamiento_activo._tiempo_trabajo_bloque(
                bloques[1], page.data["entrenamiento_activo"]["lista_ejercicios"]
            ),
            10,
        )


if __name__ == "__main__":
    unittest.main()
