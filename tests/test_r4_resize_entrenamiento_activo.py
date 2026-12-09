import asyncio
from datetime import datetime
from types import SimpleNamespace
import unittest

import base_datos
import main
from utilidades import DIAS_SEMANA_ESPANOL
from vistas import vista_entrenamiento_activo

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


class TestR4ResizeEntrenamientoActivo(IsolatedDBTestCase):
    def _registrar_usuario_con_rutina_hoy(self):
        uid = base_datos.registrar_usuario(
            nombre="Atleta Resize",
            correo="resize@irontrack.test",
            password="Password123!",
            edad=25,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-04-01",
        )
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")
        existentes = base_datos.obtener_rutina_dia(
            dia_hoy, nivel="Intermedio", usuario_id=uid
        )
        base_datos.guardar_rutina_dia(
            dia_semana=dia_hoy,
            grupo_muscular="PUSH RESIZE",
            ejercicios=[
                {"ejercicio": "PRESS BANCA", "series": "3", "repeticiones": "8-10", "descanso": "90 SEG"},
                {"ejercicio": "LATERALES", "series": "3", "repeticiones": "12-15", "descanso": "60 SEG"},
            ],
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Intermedio",
            usuario_id=uid,
        )
        return uid

    def test_resize_preserva_progreso_descanso_y_limpia_al_salir(self):
        self._registrar_usuario_con_rutina_hoy()
        page = MockPage(width=360, height=760)
        main.main(page)

        self.assertIsNotNone(page.on_resize, "main.py debe enlazar page.on_resize.")

        # Iniciar entrenamiento guiado desde la pantalla de inicio
        btn_iniciar = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "⚡ INICIAR ENTRENAMIENTO GUIADO" in collect_texts(c),
        )
        self.assertEqual(len(btn_iniciar), 1)
        asyncio.run(btn_iniciar[0].on_click(None))

        self.assertIsInstance(page.data, dict)
        self.assertIn("entrenamiento_activo", page.data)
        estado = page.data["entrenamiento_activo"]
        self.assertTrue(estado["activo"])
        self.assertEqual(estado["series_hechas"], [0, 0])

        # Completar la primera serie -> actualiza series_hechas e inicia descanso
        btn_completar_serie = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "✓ COMPLETAR SERIE 1" in collect_texts(c),
        )
        self.assertEqual(len(btn_completar_serie), 1)
        btn_completar_serie[0].on_click(None)

        self.assertEqual(estado["series_hechas"], [1, 0])
        self.assertTrue(estado["descanso_activo"])
        token_antes = estado["rest_token"]

        # Ajustar segundos restantes específicos para validar restauración exacta en UI
        estado["descanso_seg_restantes"] = 45
        estado["descanso_seg_totales"] = 90

        # Simular redimensionamiento de ventana (360 -> 820)
        page.width = 820
        page.on_resize(None)

        estado_despues = page.data["entrenamiento_activo"]
        self.assertEqual(estado_despues["series_hechas"], [1, 0])
        self.assertEqual(estado_despues["ejercicio_idx"], 0)
        self.assertTrue(estado_despues["descanso_activo"])
        self.assertEqual(estado_despues["descanso_seg_restantes"], 45)
        self.assertEqual(estado_despues["rest_token"], token_antes)

        textos_rerender = collect_texts(page.controls)
        self.assertIn("SERIES: 1 / 6 (16%)", textos_rerender)
        self.assertIn("00:45", textos_rerender)
        self.assertIn("✓ COMPLETAR SERIE 2", textos_rerender)

        # Verificar navegación fuera de entrenamiento_activo vía drawer limpia page.data
        evento_drawer = SimpleNamespace(control=SimpleNamespace(selected_index=0))
        asyncio.run(page.drawer.on_change(evento_drawer))
        self.assertNotIn("entrenamiento_activo", page.data)
        self.assertFalse(estado_despues["activo"])
        self.assertFalse(estado_despues["descanso_activo"])
        self.assertGreater(estado_despues["rest_token"], token_antes)

    def test_modal_ancho_acotado_y_salir_definitivo_limpia_estado(self):
        self._registrar_usuario_con_rutina_hoy()
        page = MockPage(width=320, height=640)
        estado_pantalla = {"nombre": "entrenamiento_activo"}

        def actualizar_pantalla(nombre, _param=None):
            estado_pantalla["nombre"] = nombre

        salio = {"ok": False}
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="PUSH",
            ejercicios_datos=[("PRESS", "3", "10", "90 SEG")],
            abrir_menu=lambda _e: None,
            actualizar_pantalla=actualizar_pantalla,
            volver_a_inicio=lambda: salio.__setitem__("ok", True),
        )

        # Abrir modal de confirmación de salida y verificar ancho responsivo (<= 320 - 32 = 288)
        btn_salir = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "← SALIR" in collect_texts(c),
        )
        self.assertEqual(len(btn_salir), 1)
        btn_salir[0].on_click(None)
        self.assertEqual(len(page.overlay), 1)
        modal_interno = page.overlay[0].content
        self.assertLessEqual(modal_interno.width, 288)

        # Confirmar salida definitiva debe limpiar page.data["entrenamiento_activo"]
        btn_confirmar_salir = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "SALIR" in collect_texts(c),
        )
        self.assertEqual(len(btn_confirmar_salir), 1)
        btn_confirmar_salir[0].on_click(None)

        self.assertTrue(salio["ok"])
        self.assertNotIn("entrenamiento_activo", page.data)


if __name__ == "__main__":
    unittest.main()
