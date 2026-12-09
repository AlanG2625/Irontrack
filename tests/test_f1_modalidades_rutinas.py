from datetime import date, datetime
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import flet as ft

import base_datos
import componentes
from utilidades import DIAS_SEMANA_ESPANOL
from vistas import (
    vista_cliente,
    vista_historial,
    vista_inicio,
    vista_login,
    vista_rutinas,
)

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


def _collect_labels_and_texts(root) -> list[str]:
    items = list(collect_texts(root))
    from tests.helpers import iter_controls

    for ctrl in iter_controls(root):
        for attr in ("label", "hint_text", "tooltip"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str) and val != "":
                items.append(val)
    return items


class TestF1ModalidadesRutinas(IsolatedDBTestCase):
    # ------------------------------------------------------------------
    # AC1: Migración BD, FLET_APP_STORAGE_DATA, semillas y aislamiento
    # ------------------------------------------------------------------

    def test_migracion_bd_legacy_preserva_datos_y_agrega_columnas(self):
        if self.db_path.exists():
            self.db_path.unlink()

        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                CREATE TABLE usuario (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL,
                    correo TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    edad INTEGER NOT NULL,
                    nivel_experiencia TEXT NOT NULL,
                    proximo_pago TEXT NOT NULL,
                    dias_racha INTEGER DEFAULT 0,
                    sesion_activa INTEGER DEFAULT 0,
                    peso REAL DEFAULT 0.0,
                    altura REAL DEFAULT 0.0,
                    objetivo TEXT DEFAULT 'Mantenimiento',
                    rutinas_inicializadas INTEGER DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE rutinas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    dia_semana TEXT NOT NULL,
                    grupo_muscular TEXT NOT NULL,
                    ejercicio TEXT NOT NULL,
                    series TEXT NOT NULL,
                    repeticiones TEXT NOT NULL,
                    descanso TEXT NOT NULL,
                    nivel TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE sesiones_entrenamiento (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER NOT NULL,
                    fecha TEXT NOT NULL,
                    dia_semana TEXT NOT NULL,
                    grupo_muscular TEXT NOT NULL,
                    ejercicios_completados INTEGER NOT NULL,
                    series_totales INTEGER NOT NULL,
                    duracion_minutos INTEGER DEFAULT 0,
                    rpe INTEGER,
                    notas TEXT DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                INSERT INTO usuario (
                    id, nombre, correo, password, edad, nivel_experiencia,
                    proximo_pago, dias_racha, sesion_activa, peso, altura,
                    objetivo, rutinas_inicializadas
                ) VALUES (
                    1, 'Legacy Atleta', 'legacy_f1@irontrack.test', 'hash123',
                    28, 'Intermedio', '2027-05-01', 5, 1, 78.5, 179.0,
                    'Ganar Masa', 1
                )
                """
            )
            conn.execute(
                """
                INSERT INTO rutinas (
                    usuario_id, dia_semana, grupo_muscular, ejercicio,
                    series, repeticiones, descanso, nivel
                ) VALUES (
                    1, 'Lunes', 'PECHO LEGACY', 'PRESS BANCA LEGACY',
                    '4', '8', '2 MIN', 'Intermedio'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO sesiones_entrenamiento (
                    usuario_id, fecha, dia_semana, grupo_muscular,
                    ejercicios_completados, series_totales, duracion_minutos, rpe, notas
                ) VALUES (
                    1, '2026-04-01', 'Lunes', 'PECHO LEGACY',
                    4, 16, 50, 8, 'Sesión previa intacta'
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

        base_datos.inicializar_bd()

        conn = base_datos.conectar()
        try:
            cols_usuario = {r[1] for r in conn.execute("PRAGMA table_info(usuario)")}
            cols_rutinas = {r[1] for r in conn.execute("PRAGMA table_info(rutinas)")}
            cols_sesiones = {
                r[1] for r in conn.execute("PRAGMA table_info(sesiones_entrenamiento)")
            }

            for col in ("modalidad", "alarma_sonido", "alarma_volumen", "gemini_api_key"):
                self.assertIn(col, cols_usuario)
            for col in ("modalidad", "bloque_id", "orden", "descanso_ejercicio"):
                self.assertIn(col, cols_rutinas)
            for col in ("modalidad", "distancia_km"):
                self.assertIn(col, cols_sesiones)

            usr = dict(
                conn.execute("SELECT * FROM usuario WHERE id = 1").fetchone()
            )
            self.assertEqual(usr["nombre"], "Legacy Atleta")
            self.assertEqual(usr["modalidad"], "Gimnasio")
            self.assertEqual(usr["alarma_sonido"], "campana.wav")
            self.assertAlmostEqual(float(usr["alarma_volumen"]), 0.8, places=3)
            self.assertEqual(usr["gemini_api_key"], "")

            rut_gym = conn.execute(
                "SELECT * FROM rutinas WHERE usuario_id = 1 AND modalidad = 'Gimnasio'"
            ).fetchall()
            self.assertEqual(len(rut_gym), 1)
            self.assertEqual(rut_gym[0]["ejercicio"], "PRESS BANCA LEGACY")
            self.assertIsNone(rut_gym[0]["bloque_id"])
            self.assertEqual(rut_gym[0]["descanso_ejercicio"], "60 SEG")
            self.assertIsNotNone(rut_gym[0]["orden"])

            # Usuario existente con rutinas_inicializadas=1 recibe clones de Calistenia y Running
            cal_cnt = conn.execute(
                "SELECT COUNT(*) FROM rutinas WHERE usuario_id = 1 AND modalidad = 'Calistenia'"
            ).fetchone()[0]
            run_cnt = conn.execute(
                "SELECT COUNT(*) FROM rutinas WHERE usuario_id = 1 AND modalidad = 'Running'"
            ).fetchone()[0]
            self.assertGreater(cal_cnt, 0)
            self.assertGreater(run_cnt, 0)

            ses = dict(
                conn.execute("SELECT * FROM sesiones_entrenamiento WHERE usuario_id = 1").fetchone()
            )
            self.assertEqual(ses["notas"], "Sesión previa intacta")
            self.assertEqual(ses["modalidad"], "Gimnasio")
            self.assertIsNone(ses["distancia_km"])
        finally:
            conn.close()

    def test_flet_app_storage_data_resuelve_obtener_ruta_bd(self):
        with tempfile.TemporaryDirectory() as storage_dir:
            storage_path = Path(storage_dir) / "android_data"
            with (
                patch.object(base_datos, "RUTA_BD", base_datos._RUTA_BD_INICIAL),
                patch.dict(os.environ, {"FLET_APP_STORAGE_DATA": str(storage_path)}),
            ):
                ruta = base_datos.obtener_ruta_bd()
                self.assertEqual(ruta, storage_path / "irontrack.db")
                base_datos.inicializar_bd()
                self.assertTrue((storage_path / "irontrack.db").exists())

        # Cuando RUTA_BD está parcheado por tests, obtener_ruta_bd() respeta el patch
        self.assertEqual(base_datos.obtener_ruta_bd(), self.db_path)

    def test_semillas_calistenia_y_running_tres_niveles_y_circuitos(self):
        conn = base_datos.conectar()
        try:
            for modalidad in ("Gimnasio", "Calistenia", "Running"):
                for nivel in base_datos.NIVELES_EXPERIENCIA:
                    filas = conn.execute(
                        """
                        SELECT dia_semana, ejercicio, series, repeticiones, descanso,
                               bloque_id, orden, descanso_ejercicio
                        FROM rutinas
                        WHERE usuario_id IS NULL AND modalidad = ? AND nivel = ?
                        """,
                        (modalidad, nivel),
                    ).fetchall()
                    self.assertGreater(
                        len(filas),
                        0,
                        f"Faltan semillas globales para ({modalidad}, {nivel})",
                    )
                    if modalidad in ("Calistenia", "Running"):
                        dias = {f["dia_semana"] for f in filas}
                        for dia_esp in ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"):
                            self.assertIn(
                                dia_esp,
                                dias,
                                f"Falta día {dia_esp} en semillas ({modalidad}, {nivel})",
                            )

            # Calistenia debe incluir al menos un circuito (bloque_id compartido por >= 2 ejercicios)
            circuitos_cal = conn.execute(
                """
                SELECT nivel, dia_semana, bloque_id, COUNT(*) as cnt
                FROM rutinas
                WHERE usuario_id IS NULL AND modalidad = 'Calistenia' AND bloque_id IS NOT NULL
                GROUP BY nivel, dia_semana, bloque_id
                HAVING cnt >= 2
                """
            ).fetchall()
            self.assertGreater(
                len(circuitos_cal),
                0,
                "Las semillas de Calistenia deben incluir al menos un circuito con bloque_id.",
            )
        finally:
            conn.close()

    def test_aislamiento_entre_modalidades_y_no_resurreccion_al_borrar(self):
        uid = base_datos.registrar_usuario(
            nombre="Multi Modalidad",
            correo="multi_mod@irontrack.test",
            password="Password123!",
            edad=25,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-06-01",
            modalidad="Gimnasio",
        )
        dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
        cal_lunes_antes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        run_lunes_antes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Running"
        )
        self.assertGreater(len(cal_lunes_antes), 0)
        self.assertGreater(len(run_lunes_antes), 0)

        # Borrar todos los días de Gimnasio
        for dia in dias:
            regs = base_datos.obtener_rutina_dia(
                dia, nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
            )
            base_datos.guardar_rutina_dia(
                dia_semana=dia,
                grupo_muscular="Descanso",
                ejercicios=[],
                ids_eliminados=[r["id"] for r in regs],
                nivel="Intermedio",
                usuario_id=uid,
                modalidad="Gimnasio",
            )

        for dia in dias:
            self.assertEqual(
                base_datos.obtener_rutina_dia(
                    dia, nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
                ),
                [],
            )

        # Calistenia y Running permanecen intactos
        cal_lunes_despues = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        run_lunes_despues = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Running"
        )
        self.assertEqual(len(cal_lunes_despues), len(cal_lunes_antes))
        self.assertEqual(len(run_lunes_despues), len(run_lunes_antes))

    # ------------------------------------------------------------------
    # AC2: CRUD modalidades, circuitos, etiquetas y adaptación de vistas
    # ------------------------------------------------------------------

    def test_crud_usuario_modalidad_alarma_y_gemini_key(self):
        with self.assertRaises(ValueError):
            base_datos.registrar_usuario(
                nombre="Malo",
                correo="bad_mod@irontrack.test",
                password="Password123!",
                edad=22,
                nivel_experiencia="Principiante",
                proximo_pago="2027-06-01",
                modalidad="CrossfitInvalido",
            )

        uid = base_datos.registrar_usuario(
            nombre="Calistenico",
            correo="cal_user@irontrack.test",
            password="Password123!",
            edad=24,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-06-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)
        usr = base_datos.obtener_usuario_activo()
        self.assertEqual(usr["modalidad"], "Calistenia")
        self.assertEqual(usr["alarma_sonido"], "campana.wav")
        self.assertAlmostEqual(float(usr["alarma_volumen"]), 0.8, places=3)
        self.assertEqual(usr["gemini_api_key"], "")

        # Actualizar sin pasar modalidad preserva 'Calistenia'
        base_datos.actualizar_perfil_usuario(
            "Calistenico Editado", 25, "Intermedio", "2027-07-01", 72.0, 175.0, "Mantenimiento"
        )
        self.assertEqual(base_datos.obtener_usuario_activo()["modalidad"], "Calistenia")

        # Actualizar a Running
        base_datos.actualizar_perfil_usuario(
            "Runner Editado",
            25,
            "Intermedio",
            "2027-07-01",
            70.0,
            175.0,
            "Perder Grasa",
            modalidad="Running",
        )
        self.assertEqual(base_datos.obtener_usuario_activo()["modalidad"], "Running")

        with self.assertRaises(ValueError):
            base_datos.actualizar_perfil_usuario(
                "Runner Editado",
                25,
                "Intermedio",
                "2027-07-01",
                70.0,
                175.0,
                "Perder Grasa",
                modalidad="Natacion",
            )

        base_datos.actualizar_configuracion_alarma("gong.wav", 0.55, usuario_id=uid)
        usr = base_datos.obtener_usuario_activo()
        self.assertEqual(usr["alarma_sonido"], "gong.wav")
        self.assertAlmostEqual(float(usr["alarma_volumen"]), 0.55, places=3)

        with self.assertRaises(ValueError):
            base_datos.actualizar_configuracion_alarma("gong.wav", 1.5, usuario_id=uid)
        with self.assertRaises(ValueError):
            base_datos.actualizar_configuracion_alarma("", 0.5, usuario_id=uid)

        base_datos.actualizar_gemini_api_key("AIzaTestKey123", usuario_id=uid)
        self.assertEqual(base_datos.obtener_gemini_api_key(usuario_id=uid), "AIzaTestKey123")

    def test_crud_rutina_circuitos_orden_descanso_ejercicio_y_sesion_distancia(self):
        uid = base_datos.registrar_usuario(
            nombre="Atleta Circuitos",
            correo="circuitos@irontrack.test",
            password="Password123!",
            edad=26,
            nivel_experiencia="Avanzado",
            proximo_pago="2027-06-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)

        existentes = base_datos.obtener_rutina_dia(
            "Viernes", nivel="Avanzado", usuario_id=uid, modalidad="Calistenia"
        )
        base_datos.guardar_rutina_dia(
            dia_semana="Viernes",
            grupo_muscular="CIRCUITO FULL CALISTENIA",
            ejercicios=[
                {
                    "ejercicio": "MUSCLE UPS",
                    "series": "4",
                    "repeticiones": "5",
                    "descanso": "90 SEG",
                    "bloque_id": None,
                    "orden": 0,
                    "descanso_ejercicio": "45 SEG",
                },
                {
                    "ejercicio": "BAR DIPS",
                    "series": "3",
                    "repeticiones": "12",
                    "descanso": "90 SEG",
                    "bloque_id": 1,
                    "orden": 1,
                    "descanso_ejercicio": "30 SEG",
                },
                {
                    "ejercicio": "PULL UPS",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "90 SEG",
                    "bloque_id": 1,
                    "orden": 2,
                    "descanso_ejercicio": "60 SEG",
                },
            ],
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Avanzado",
            usuario_id=uid,
            modalidad="Calistenia",
        )

        viernes = base_datos.obtener_rutina_dia(
            "Viernes", nivel="Avanzado", usuario_id=uid, modalidad="Calistenia"
        )
        self.assertEqual([v["ejercicio"] for v in viernes], ["MUSCLE UPS", "BAR DIPS", "PULL UPS"])
        self.assertEqual([v["orden"] for v in viernes], [0, 1, 2])
        self.assertIsNone(viernes[0]["bloque_id"])
        self.assertEqual(viernes[1]["bloque_id"], 1)
        self.assertEqual(viernes[2]["bloque_id"], 1)
        self.assertEqual(viernes[0]["descanso_ejercicio"], "45 SEG")
        self.assertEqual(viernes[1]["descanso_ejercicio"], "30 SEG")
        self.assertEqual(viernes[2]["descanso_ejercicio"], "60 SEG")
        self.assertEqual(viernes[0]["modalidad"], "Calistenia")

        resumen_cal = dict(
            (d, (g, c))
            for d, g, c in base_datos.obtener_resumen_rutinas_semana(
                nivel="Avanzado", usuario_id=uid, modalidad="Calistenia"
            )
        )
        self.assertEqual(resumen_cal["Viernes"], ("CIRCUITO FULL CALISTENIA", 3))

        # Sesiones con modalidad y distancia_km
        hoy_str = date.today().isoformat()
        base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid,
            fecha=hoy_str,
            dia_semana="Viernes",
            grupo_muscular="SERIES 400M",
            ejercicios_completados=2,
            series_totales=6,
            duracion_minutos=38,
            rpe=8,
            notas="Buenas sensaciones",
            modalidad="Running",
            distancia_km=6.4,
        )
        sesiones = base_datos.obtener_sesiones_usuario(uid)
        self.assertEqual(sesiones[0]["modalidad"], "Running")
        self.assertAlmostEqual(float(sesiones[0]["distancia_km"]), 6.4, places=2)

        with self.assertRaises(ValueError):
            base_datos.guardar_sesion_entrenamiento(
                usuario_id=uid,
                fecha=hoy_str,
                dia_semana="Viernes",
                grupo_muscular="SERIES",
                ejercicios_completados=1,
                series_totales=3,
                modalidad="Running",
                distancia_km=-1.5,
            )

    def test_componentes_crear_vista_ejercicios_etiquetas_y_circuitos(self):
        self.assertEqual(
            componentes.obtener_etiquetas_modalidad("Gimnasio"),
            {"series": "SERIES", "repeticiones": "REPS", "descanso": "DESCANSO", "titulo_ejercicio": "EJERCICIO"},
        )
        self.assertEqual(
            componentes.obtener_etiquetas_modalidad("Calistenia"),
            {"series": "RONDAS", "repeticiones": "TIEMPO", "descanso": "DESCANSO", "titulo_ejercicio": "EJERCICIO"},
        )
        self.assertEqual(
            componentes.obtener_etiquetas_modalidad("Running"),
            {"series": "BLOQUES", "repeticiones": "DISTANCIA", "descanso": "RECUPERACIÓN", "titulo_ejercicio": "BLOQUE / SESIÓN"},
        )
        self.assertEqual(
            componentes.obtener_etiquetas_modalidad(None),
            componentes.obtener_etiquetas_modalidad("Gimnasio"),
        )

        # Vista con dicts (biserie real de 2 items con bloque_id=1 y un item huérfano con bloque_id=2)
        items = [
            {
                "ejercicio": "DOMINADAS",
                "series": "3",
                "repeticiones": "10",
                "descanso": "90 SEG",
                "bloque_id": 1,
                "descanso_ejercicio": "30 SEG",
            },
            {
                "ejercicio": "FONDOS",
                "series": "3",
                "repeticiones": "12",
                "descanso": "90 SEG",
                "bloque_id": 1,
                "descanso_ejercicio": "60 SEG",
            },
            {
                "ejercicio": "PLANCHA",
                "series": "3",
                "repeticiones": "45 SEG",
                "descanso": "60 SEG",
                "bloque_id": 2,
                "descanso_ejercicio": "60 SEG",
            },
        ]

        for ancho in (400, 900):
            vista_cal = componentes.crear_vista_ejercicios(items, 1.0, ancho, modalidad="Calistenia")
            textos_cal = "\n".join(collect_texts(vista_cal))
            self.assertIn("RONDAS", textos_cal)
            self.assertIn("TIEMPO", textos_cal)
            self.assertIn("DESCANSO", textos_cal)
            self.assertTrue(
                any(tag in textos_cal.upper() for tag in ("BISERIE", "CIRCUITO")),
                f"Se esperaba etiqueta de biserie/circuito en ancho {ancho}: {textos_cal}",
            )

            vista_run = componentes.crear_vista_ejercicios(
                [("RODAJE SUAVE", "1", "5 KM", "2 MIN")], 1.0, ancho, modalidad="Running"
            )
            textos_run = "\n".join(collect_texts(vista_run))
            self.assertIn("BLOQUES", textos_run)
            self.assertIn("DISTANCIA", textos_run)
            self.assertIn("RECUPERACIÓN", textos_run)

        # Un único ejercicio con bloque_id no nulo NO debe mostrarse como BISERIE/TRISERIE/CIRCUITO
        vista_huerfano = componentes.crear_vista_ejercicios(
            [items[2]], 1.0, 400, modalidad="Calistenia"
        )
        textos_huerfano = "\n".join(collect_texts(vista_huerfano)).upper()
        self.assertNotIn("BISERIE", textos_huerfano)
        self.assertNotIn("TRISERIE", textos_huerfano)
        self.assertNotIn("CIRCUITO", textos_huerfano)

    def test_ui_login_registro_con_modalidad(self):
        page = MockPage(width=400, height=800)
        autenticado = []
        vista_login.mostrar_login(
            page,
            al_autenticar=lambda: autenticado.append(True),
            actualizar_pantalla=lambda *_: None,
            modo="registro",
        )

        textos = "\n".join(_collect_labels_and_texts(page.controls)).upper()
        self.assertIn("MODALIDAD", textos)
        self.assertIn("CALISTENIA", textos)
        self.assertIn("RUNNING", textos)

        # Completar campos
        tfs = find_controls(page.controls, lambda c: isinstance(c, ft.TextField))
        mapa_tf = {c.label: c for c in tfs if c.label}
        mapa_tf["Nombre"].value = "Nuevo Calistenico"
        mapa_tf["Correo electrónico"].value = "nuevo_cal@irontrack.test"
        mapa_tf["Contraseña"].value = "Password123!"
        mapa_tf["Edad"].value = "24"

        # Seleccionar modalidad Calistenia (ya sea botón/Container con on_click o Dropdown)
        dropdowns = find_controls(page.controls, lambda c: isinstance(c, ft.Dropdown))
        botones_cal = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "Calistenia" in collect_texts(c),
        )
        if botones_cal:
            botones_cal[0].on_click(None)
        elif dropdowns:
            dropdowns[0].value = "Calistenia"
            if getattr(dropdowns[0], "on_select", None):
                dropdowns[0].on_select(None)
        else:
            self.fail("No se encontró selector de modalidad en registro.")

        btn_registrar = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("REGISTRAR" in t.upper() or "CREAR CUENTA" in t.upper() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(len(btn_registrar), 1)
        btn_registrar[0].on_click(None)

        usr = base_datos.obtener_usuario_activo()
        self.assertIsNotNone(usr)
        self.assertEqual(usr["correo"], "nuevo_cal@irontrack.test")
        self.assertEqual(usr["modalidad"], "Calistenia")

    def test_ui_cliente_inicio_historial_y_rutinas_adaptan_modalidad(self):
        uid = base_datos.registrar_usuario(
            nombre="Atleta UI F1",
            correo="ui_f1@irontrack.test",
            password="Password123!",
            edad=28,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-08-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)

        # 1. vista_cliente muestra Modalidad y permite editar modalidad + Gemini API Key
        page = MockPage(width=420, height=820)
        vista_cliente.mostrar_informacion_cliente(
            page, lambda _e: None, lambda *_: None, lambda: None
        )
        textos_cliente = "\n".join(collect_texts(page.controls))
        self.assertIn("Modalidad:", textos_cliente)
        self.assertIn("Calistenia", textos_cliente)

        btns_editar_perfil = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("EDITAR" in t.upper() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(len(btns_editar_perfil), 1)
        btns_editar_perfil[0].on_click(None)
        self.assertEqual(len(page.overlay), 1)

        textos_modal_cli = "\n".join(_collect_labels_and_texts(page.overlay[0]))
        self.assertIn("MODALIDAD", textos_modal_cli.upper())
        self.assertIn("GEMINI", textos_modal_cli.upper())

        # Cambiar Gemini API key y modalidad a Running desde el modal
        tfs_cli = find_controls(page.overlay[0], lambda c: isinstance(c, ft.TextField))
        for tf in tfs_cli:
            if tf.label and "gemini" in tf.label.lower():
                tf.value = "AIzaClienteKey99"
        btns_running = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "Running" in collect_texts(c),
        )
        dropdowns_cli = find_controls(page.overlay[0], lambda c: isinstance(c, ft.Dropdown))
        if btns_running:
            btns_running[0].on_click(None)
        elif dropdowns_cli:
            dropdowns_cli[0].value = "Running"
            if getattr(dropdowns_cli[0], "on_select", None):
                dropdowns_cli[0].on_select(None)

        btn_guardar_cli = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR" in collect_texts(c),
        )
        self.assertEqual(len(btn_guardar_cli), 1)
        btn_guardar_cli[0].on_click(None)

        usr_actualizado = base_datos.obtener_usuario_activo()
        self.assertEqual(usr_actualizado["modalidad"], "Running")
        self.assertEqual(usr_actualizado["gemini_api_key"], "AIzaClienteKey99")

        # 2. vista_inicio adapta etiquetas a Running
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")
        if dia_hoy == "Domingo":
            # Asegurar ejercicio para hoy si corre en domingo
            base_datos.guardar_rutina_dia(
                dia_semana="Domingo",
                grupo_muscular="RODAJE DOMINICAL",
                ejercicios=[
                    {"ejercicio": "TROTE SUAVE", "series": "1", "repeticiones": "5 KM", "descanso": "2 MIN"}
                ],
                nivel="Intermedio",
                usuario_id=uid,
                modalidad="Running",
            )
        page_inicio = MockPage(width=420, height=820)
        vista_inicio.mostrar_menu_principal(page_inicio, lambda _e: None, lambda *_: None)
        textos_inicio = "\n".join(collect_texts(page_inicio.controls))
        self.assertIn("BLOQUES", textos_inicio)
        self.assertIn("DISTANCIA", textos_inicio)
        self.assertIn("RECUPERACIÓN", textos_inicio)

        # 3. vista_historial muestra modalidad y distancia_km
        hoy = date.today()
        fecha_obj = hoy.replace(day=10).isoformat()
        base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid,
            fecha=fecha_obj,
            dia_semana="Martes",
            grupo_muscular="INTERVALOS PISTA",
            ejercicios_completados=3,
            series_totales=8,
            duracion_minutos=42,
            rpe=8,
            notas="Buen ritmo",
            modalidad="Running",
            distancia_km=8.5,
        )
        page_hist = MockPage(width=420, height=820)
        vista_historial.mostrar_historial(page_hist, lambda _e: None, lambda *_: None)
        celda_10 = find_controls(
            page_hist.controls,
            lambda c: getattr(c, "on_click", None) is not None and "10" in collect_texts(c),
        )
        self.assertGreaterEqual(len(celda_10), 1)
        celda_10[0].on_click(None)
        textos_modal_hist = "\n".join(collect_texts(page_hist.overlay[0]))
        self.assertIn("Running", textos_modal_hist)
        self.assertIn("DISTANCIA: 8.5 km", textos_modal_hist)

        # 4. vista_rutinas muestra modalidad activa y editor con etiquetas dinámicas + circuitos
        page_rut = MockPage(width=420, height=820)
        vista_rutinas.mostrar_seccion_rutinas(
            page_rut, lambda _e: None, lambda *_: None, lambda *_: None
        )
        textos_rut = "\n".join(collect_texts(page_rut.controls)).upper()
        self.assertIn("MODALIDAD: RUNNING", textos_rut)

        vista_rutinas.mostrar_detalle_rutina(
            page_rut,
            "Lunes",
            "BASE AERÓBICA",
            lambda _e: None,
            lambda *_: None,
            lambda: None,
        )
        textos_det = "\n".join(collect_texts(page_rut.controls)).upper()
        self.assertIn("MODALIDAD: RUNNING", textos_det)
        self.assertIn("BLOQUES", textos_det)
        self.assertIn("DISTANCIA", textos_det)

        vista_rutinas.abrir_modal_edicion(page_rut, "Lunes", "BASE AERÓBICA", lambda: None)
        self.assertEqual(len(page_rut.overlay), 1)
        labels_editor = "\n".join(_collect_labels_and_texts(page_rut.overlay[0]))
        self.assertIn("Bloques", labels_editor)
        self.assertIn("Distancia", labels_editor)
        self.assertIn("Recuperación", labels_editor)
        self.assertIn("Descanso entre ejercicios", labels_editor)

        # Verificar que mostrar_detalle_rutina envía modalidad y filas completas a mostrar_entrenamiento_activo
        llamadas_activo = []
        with patch.object(
            vista_rutinas,
            "mostrar_entrenamiento_activo",
            side_effect=lambda **kwargs: llamadas_activo.append(kwargs),
        ):
            btn_iniciar = find_controls(
                page_rut.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and any("ENTRENAMIENTO ACTIVO" in t.upper() for t in collect_texts(c)),
            )
            self.assertEqual(len(btn_iniciar), 1)
            btn_iniciar[0].on_click(None)

        self.assertEqual(len(llamadas_activo), 1)
        self.assertEqual(llamadas_activo[0].get("modalidad"), "Running")
        self.assertTrue(
            all(isinstance(item, dict) for item in llamadas_activo[0]["ejercicios_datos"])
        )

    def test_ui_editor_rutinas_circuitos_y_descanso_ejercicio(self):
        uid = base_datos.registrar_usuario(
            nombre="Editor Circuitos",
            correo="editor_circ@irontrack.test",
            password="Password123!",
            edad=27,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-08-01",
            modalidad="Calistenia",
        )
        base_datos.establecer_usuario_activo(uid)

        # Limpiar Lunes Calistenia para probar creación desde editor
        existentes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="Descanso",
            ejercicios=[],
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Intermedio",
            usuario_id=uid,
            modalidad="Calistenia",
        )

        page = MockPage(width=420, height=820)
        refrescado = []
        vista_rutinas.abrir_modal_edicion(
            page, "Lunes", "Descanso", lambda: refrescado.append(True)
        )
        self.assertEqual(len(page.overlay), 1)

        labels_editor = "\n".join(_collect_labels_and_texts(page.overlay[0]))
        self.assertIn("Rondas", labels_editor)
        self.assertIn("Tiempo", labels_editor)
        self.assertIn("Descanso", labels_editor)
        self.assertIn("Descanso entre ejercicios", labels_editor)

        # Pulsar "+ CREAR CIRCUITO / BISERIE" si existe, o asignar bloque desde selector
        btns_circuito = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and any("CIRCUITO" in t.upper() or "BISERIE" in t.upper() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(
            len(btns_circuito),
            1,
            "El editor debe ofrecer botón para crear circuito / biserie.",
        )
        btns_circuito[0].on_click(None)

        # Rellenar enfoque y asegurar que hay >= 2 ejercicios con bloque_id compartido y descanso_ejercicio editado
        tfs = find_controls(page.overlay[0], lambda c: isinstance(c, ft.TextField))
        for tf in tfs:
            if tf.label and "Enfoque" in tf.label:
                tf.value = "CIRCUITO EMPUJE"
            elif tf.label == "Descanso entre ejercicios":
                tf.value = "45 SEG"

        ej_tfs = [tf for tf in tfs if tf.label == "Ejercicio"]
        self.assertGreaterEqual(
            len(ej_tfs),
            2,
            "Crear circuito / biserie debe dejar al menos 2 ejercicios en el circuito.",
        )
        for idx, tf in enumerate(ej_tfs, start=1):
            if not (tf.value or "").strip():
                tf.value = f"EJERCICIO CIRCUITO {idx}"
        for tf in tfs:
            if tf.label in ("Rondas", "Series") and not (tf.value or "").strip():
                tf.value = "3"
            elif tf.label in ("Tiempo", "Reps") and not (tf.value or "").strip():
                tf.value = "40 SEG"
            elif tf.label in ("Descanso", "Recuperación") and not (tf.value or "").strip():
                tf.value = "90 SEG"

        btn_guardar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR CAMBIOS" in collect_texts(c),
        )
        self.assertEqual(len(btn_guardar), 1)
        btn_guardar[0].on_click(None)

        self.assertEqual(len(refrescado), 1)
        lunes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        self.assertGreaterEqual(len(lunes), 2)
        bloques_no_nulos = [e["bloque_id"] for e in lunes if e["bloque_id"] is not None]
        self.assertGreaterEqual(
            len(bloques_no_nulos),
            2,
            f"Se esperaban >= 2 ejercicios con bloque_id compartido, obtenido: {lunes}",
        )
        self.assertEqual(len(set(bloques_no_nulos)), 1)
        self.assertEqual(lunes[0]["descanso_ejercicio"], "45 SEG")
        self.assertEqual(lunes[0]["modalidad"], "Calistenia")


if __name__ == "__main__":
    unittest.main()
