import asyncio
from datetime import date, datetime
import unittest

import base_datos
from utilidades import DIAS_SEMANA_ESPANOL
from vistas import vista_historial, vista_inicio

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


class TestR2RegistroHistorial(IsolatedDBTestCase):
    def _registrar_usuario_prueba(self, correo="atleta@irontrack.test"):
        return base_datos.registrar_usuario(
            nombre="Atleta Test",
            correo=correo,
            password="Password123!",
            edad=26,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-01-15",
            peso=75.0,
            altura=178.0,
            objetivo="Ganar Masa",
        )

    def test_registrar_entrenamiento_rapido_inserta_sesion_y_aparece_en_mes(self):
        uid = self._registrar_usuario_prueba()
        fecha_prueba = date.today().isoformat()
        filas = [
            {"ejercicio": "PRESS BANCA", "series": "4", "repeticiones": "8-10", "descanso": "3 MIN"},
            {"ejercicio": "FONDOS", "series": "3 x fallo", "repeticiones": "12", "descanso": "2 MIN"},
        ]

        racha, registrado = vista_inicio.registrar_entrenamiento_rapido(
            usuario_id=uid,
            dia_hoy="Miércoles",
            grupo_hoy="PUSH DAY",
            filas_rutina=filas,
            fecha_iso=fecha_prueba,
        )

        self.assertTrue(registrado)
        self.assertEqual(racha, 1)

        sesiones_bd = base_datos.obtener_sesiones_usuario(uid)
        self.assertEqual(len(sesiones_bd), 1)
        fila = dict(sesiones_bd[0])
        self.assertEqual(fila["fecha"], fecha_prueba)
        self.assertEqual(fila["dia_semana"], "Miércoles")
        self.assertEqual(fila["grupo_muscular"], "PUSH DAY")
        self.assertEqual(fila["ejercicios_completados"], 2)
        self.assertEqual(fila["series_totales"], 7)
        self.assertEqual(fila["notas"], "Registro rápido")

        hoy = date.fromisoformat(fecha_prueba)
        sesiones_mes = base_datos.obtener_sesiones_mes(hoy.year, hoy.month)
        self.assertIn(fecha_prueba, sesiones_mes)
        self.assertEqual(len(sesiones_mes[fecha_prueba]), 1)
        self.assertEqual(sesiones_mes[fecha_prueba][0]["grupo_muscular"], "PUSH DAY")

    def test_registrar_entrenamiento_rapido_dia_descanso(self):
        uid = self._registrar_usuario_prueba("descanso@irontrack.test")
        fecha_prueba = "2026-06-14"
        racha, registrado = vista_inicio.registrar_entrenamiento_rapido(
            usuario_id=uid,
            dia_hoy="Domingo",
            grupo_hoy="DESCANSO",
            filas_rutina=[],
            fecha_iso=fecha_prueba,
        )
        self.assertTrue(registrado)
        self.assertEqual(racha, 1)
        sesiones_mes = base_datos.obtener_sesiones_mes(2026, 6)
        self.assertEqual(len(sesiones_mes[fecha_prueba]), 1)
        self.assertEqual(sesiones_mes[fecha_prueba][0]["grupo_muscular"], "DESCANSO")
        self.assertEqual(sesiones_mes[fecha_prueba][0]["ejercicios_completados"], 0)
        self.assertEqual(sesiones_mes[fecha_prueba][0]["series_totales"], 0)

    def test_completar_entrenamiento_click_boton_racha_persiste_en_historial(self):
        uid = self._registrar_usuario_prueba("boton@irontrack.test")
        hoy = date.today()
        fecha_hoy = hoy.isoformat()
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")

        # Reemplaza la rutina del día por una conocida incluso si la prueba corre en domingo
        existentes = base_datos.obtener_rutina_dia(
            dia_hoy, nivel="Intermedio", usuario_id=uid
        )
        base_datos.guardar_rutina_dia(
            dia_semana=dia_hoy,
            grupo_muscular="FULL BODY TEST",
            ejercicios=[
                {"ejercicio": "SENTADILLA", "series": "4", "repeticiones": "8", "descanso": "3 MIN"},
                {"ejercicio": "REMO", "series": "3", "repeticiones": "10", "descanso": "2 MIN"},
            ],
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Intermedio",
            usuario_id=uid,
        )

        page = MockPage(width=420, height=820)
        vista_inicio.mostrar_menu_principal(page, lambda _e: None, lambda *_: None)

        botones_racha = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "REGISTRO RÁPIDO (SIN GUIAR)" in collect_texts(c),
        )
        self.assertEqual(len(botones_racha), 1, "Debe existir el botón de registro rápido.")

        asyncio.run(botones_racha[0].on_click(None))

        self.assertTrue(vista_inicio.entrenamiento_completado_hoy)
        sesiones_mes = base_datos.obtener_sesiones_mes(hoy.year, hoy.month)
        self.assertIn(fecha_hoy, sesiones_mes)
        self.assertEqual(len(sesiones_mes[fecha_hoy]), 1)
        sesion = sesiones_mes[fecha_hoy][0]
        self.assertEqual(sesion["dia_semana"], dia_hoy)
        self.assertEqual(sesion["grupo_muscular"], "FULL BODY TEST")
        self.assertEqual(sesion["ejercicios_completados"], 2)
        self.assertEqual(sesion["series_totales"], 7)

    def test_multiples_sesiones_mismo_dia_en_obtener_sesiones_mes_y_modal_historial(self):
        uid = self._registrar_usuario_prueba("multi@irontrack.test")
        hoy = date.today()
        fecha_obj = hoy.replace(day=15).isoformat()

        id1 = base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid,
            fecha=fecha_obj,
            dia_semana="Lunes",
            grupo_muscular="PUSH MAÑANA",
            ejercicios_completados=4,
            series_totales=12,
            duracion_minutos=45,
            rpe=7,
            notas="Sesión matutina sólida",
        )
        id2 = base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid,
            fecha=fecha_obj,
            dia_semana="Lunes",
            grupo_muscular="CARDIO TARDE",
            ejercicios_completados=2,
            series_totales=5,
            duracion_minutos=30,
            rpe=9,
            notas="Sesión vespertina intensa",
        )

        sesiones_mes = base_datos.obtener_sesiones_mes(hoy.year, hoy.month)
        self.assertIn(fecha_obj, sesiones_mes)
        lista_dia = sesiones_mes[fecha_obj]
        self.assertIsInstance(lista_dia, list)
        self.assertEqual(len(lista_dia), 2)
        self.assertEqual([s["id"] for s in lista_dia], [id1, id2])
        self.assertEqual(lista_dia[0]["grupo_muscular"], "PUSH MAÑANA")
        self.assertEqual(lista_dia[1]["grupo_muscular"], "CARDIO TARDE")

        page = MockPage(width=420, height=820)
        vista_historial.mostrar_historial(page, lambda _e: None, lambda *_: None)

        celdas_dia = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "15" in collect_texts(c)
            and "❄️×2" in collect_texts(c),
        )
        self.assertEqual(
            len(celdas_dia),
            1,
            "La celda del calendario debe mostrar el indicador multi-sesión ❄️×2.",
        )

        celdas_dia[0].on_click(None)
        self.assertEqual(len(page.overlay), 1, "Debe abrirse el modal de detalle del día.")

        textos_modal = "\n".join(collect_texts(page.overlay[0]))
        self.assertIn("SESIONES (2)", textos_modal)
        self.assertIn("SESIÓN #1", textos_modal)
        self.assertIn("SESIÓN #2", textos_modal)
        self.assertIn("PUSH MAÑANA", textos_modal)
        self.assertIn("CARDIO TARDE", textos_modal)
        self.assertIn("4 ejercicios · 12 series totales", textos_modal)
        self.assertIn("2 ejercicios · 5 series totales", textos_modal)
        self.assertIn("45 minutos", textos_modal)
        self.assertIn("30 minutos", textos_modal)
        self.assertIn("RPE 7 · Óptimo", textos_modal)
        self.assertIn("RPE 9 · Pesado", textos_modal)
        self.assertIn("Sesión matutina sólida", textos_modal)
        self.assertIn("Sesión vespertina intensa", textos_modal)


if __name__ == "__main__":
    unittest.main()
