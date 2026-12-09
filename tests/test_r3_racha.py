import asyncio
from datetime import date, datetime, timedelta
import unittest

import base_datos
from utilidades import DIAS_SEMANA_ESPANOL
from vistas import vista_cliente, vista_entrenamiento_activo, vista_inicio

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


class TestR3RachaCentralizada(IsolatedDBTestCase):
    def _registrar_usuario_prueba(self, correo="racha@irontrack.test"):
        return base_datos.registrar_usuario(
            nombre="Atleta Racha",
            correo=correo,
            password="Password123!",
            edad=28,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-03-01",
        )

    def _completar_entrenamiento_activo_ui(self, page: MockPage):
        ejercicios = [("PRESS DE BANCA", "2", "8-10", "90 SEG")]
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="PUSH DAY",
            ejercicios_datos=ejercicios,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
        )
        btn_finalizar = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "★ FINALIZAR ENTRENAMIENTO" in collect_texts(c),
        )
        self.assertEqual(len(btn_finalizar), 1)
        btn_finalizar[0].on_click(None)
        self.assertEqual(len(page.overlay), 1)

        btn_guardar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR Y REGISTRAR" in collect_texts(c),
        )
        self.assertEqual(len(btn_guardar), 1)
        btn_guardar[0].on_click(None)

    def test_multiples_entrenamientos_mismo_dia_no_duplican_racha_rapido_y_activo(self):
        uid = self._registrar_usuario_prueba("doble1@irontrack.test")
        hoy_iso = date.today().isoformat()
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")

        # 1. Registro rápido
        racha1, registrado1 = vista_inicio.registrar_entrenamiento_rapido(
            usuario_id=uid,
            dia_hoy=dia_hoy,
            grupo_hoy="PUSH DAY",
            filas_rutina=[{"ejercicio": "PRESS", "series": "3", "repeticiones": "10", "descanso": "90 SEG"}],
            fecha_iso=hoy_iso,
        )
        self.assertTrue(registrado1)
        self.assertEqual(racha1, 1)

        # Renderizar inicio debe sincronizar entrenamiento_completado_hoy = True
        page = MockPage()
        vista_inicio.mostrar_menu_principal(page, lambda _e: None, lambda *_: None)
        self.assertTrue(vista_inicio.entrenamiento_completado_hoy)

        # 2. Completar entrenamiento activo el mismo día
        self._completar_entrenamiento_activo_ui(page)
        usuario_actual = base_datos.obtener_usuario_activo()
        self.assertEqual(usuario_actual["dias_racha"], 1)

        # 3. Intentar otro registro rápido el mismo día (incluso tras reiniciar flag en memoria)
        vista_inicio.reiniciar_estado_entrenamiento()
        self.assertFalse(vista_inicio.entrenamiento_completado_hoy)
        racha2, registrado2 = vista_inicio.registrar_entrenamiento_rapido(
            usuario_id=uid,
            dia_hoy=dia_hoy,
            grupo_hoy="PUSH DAY",
            filas_rutina=[{"ejercicio": "PRESS", "series": "3", "repeticiones": "10", "descanso": "90 SEG"}],
            fecha_iso=hoy_iso,
        )
        self.assertFalse(registrado2)
        self.assertEqual(racha2, 1)
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 1)

        # Al volver a renderizar inicio, entrenamiento_completado_hoy vuelve a sincronizarse a True
        vista_inicio.mostrar_menu_principal(page, lambda _e: None, lambda *_: None)
        self.assertTrue(vista_inicio.entrenamiento_completado_hoy)

    def test_entrenamiento_activo_luego_registro_rapido_mismo_dia(self):
        uid = self._registrar_usuario_prueba("doble2@irontrack.test")
        hoy_iso = date.today().isoformat()
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")

        # 1. Completar primero entrenamiento activo
        page = MockPage()
        self._completar_entrenamiento_activo_ui(page)
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 1)

        # 2. Luego intentar registro rápido en vista_inicio
        racha_rapido, registrado = vista_inicio.registrar_entrenamiento_rapido(
            usuario_id=uid,
            dia_hoy=dia_hoy,
            grupo_hoy="FULL BODY",
            filas_rutina=[],
            fecha_iso=hoy_iso,
        )
        self.assertFalse(registrado)
        self.assertEqual(racha_rapido, 1)
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 1)

        # Al renderizar inicio, el botón muestra completado y entrenamiento_completado_hoy es True
        vista_inicio.mostrar_menu_principal(page, lambda _e: None, lambda *_: None)
        self.assertTrue(vista_inicio.entrenamiento_completado_hoy)
        self.assertIn("✓ ENTRENAMIENTO COMPLETADO HOY", collect_texts(page.controls))

    def test_entrenamiento_completado_hoy_se_reinicia_sin_sesion_hoy(self):
        self._registrar_usuario_prueba("reset@irontrack.test")
        page = MockPage()

        # Simular flag en memoria pegado en True de un día anterior o cuenta anterior
        vista_inicio.entrenamiento_completado_hoy = True
        vista_inicio.mostrar_menu_principal(page, lambda _e: None, lambda *_: None)
        self.assertFalse(vista_inicio.entrenamiento_completado_hoy)
        self.assertIn("REGISTRO RÁPIDO (SIN GUIAR)", collect_texts(page.controls))

        vista_inicio.entrenamiento_completado_hoy = True
        vista_inicio.reiniciar_estado_entrenamiento()
        self.assertFalse(vista_inicio.entrenamiento_completado_hoy)

    def test_racha_historica_con_huecos_y_consecutivos_y_sincronizacion_login(self):
        uid = self._registrar_usuario_prueba("gaps@irontrack.test")
        hoy = date.today()

        # Escenario A: hoy-4, hoy-3, hueco hoy-2, hoy-1 -> racha = 1
        for delta in (4, 3, 1):
            base_datos.guardar_sesion_entrenamiento(
                usuario_id=uid,
                fecha=(hoy - timedelta(days=delta)).isoformat(),
                dia_semana="Lunes",
                grupo_muscular="PUSH",
                ejercicios_completados=3,
                series_totales=9,
            )

        self.assertEqual(base_datos.calcular_racha_desde_sesiones(uid), 1)
        self.assertEqual(base_datos.sincronizar_racha_usuario(uid), 1)
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 1)

        # Incrementar hoy suma +1 (1 -> 2), pero llamarlo de nuevo tras guardar hoy sigue en 2
        self.assertEqual(base_datos.incrementar_racha_usuario(uid), 2)
        base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid,
            fecha=hoy.isoformat(),
            dia_semana="Martes",
            grupo_muscular="PULL",
            ejercicios_completados=3,
            series_totales=9,
        )
        self.assertEqual(base_datos.incrementar_racha_usuario(uid), 2)

        # Escenario B: hueco en hoy-1 y hoy (solo sesiones viejas) -> racha = 0
        uid_b = self._registrar_usuario_prueba("hueco_reciente@irontrack.test")
        base_datos.guardar_sesion_entrenamiento(
            usuario_id=uid_b,
            fecha=(hoy - timedelta(days=2)).isoformat(),
            dia_semana="Lunes",
            grupo_muscular="LEG",
            ejercicios_completados=3,
            series_totales=9,
        )
        # Simular dias_racha obsoleto en BD y verificar que iniciar_sesion lo corrige sin lock error
        conn = base_datos.conectar()
        try:
            conn.execute("UPDATE usuario SET dias_racha = 15 WHERE id = ?", (uid_b,))
            conn.commit()
        finally:
            conn.close()
        base_datos.cerrar_sesion()

        ok = base_datos.iniciar_sesion("hueco_reciente@irontrack.test", "Password123!")
        self.assertTrue(ok)
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 0)

        # Escenario C: consecutivos hoy-2, hoy-1, hoy -> racha = 3 (también en vista_cliente)
        uid_c = self._registrar_usuario_prueba("consecutivos@irontrack.test")
        for delta in (2, 1, 0):
            base_datos.guardar_sesion_entrenamiento(
                usuario_id=uid_c,
                fecha=(hoy - timedelta(days=delta)).isoformat(),
                dia_semana="Miércoles",
                grupo_muscular="FULL",
                ejercicios_completados=4,
                series_totales=12,
            )
        conn = base_datos.conectar()
        try:
            conn.execute("UPDATE usuario SET dias_racha = 99 WHERE id = ?", (uid_c,))
            conn.commit()
        finally:
            conn.close()

        page = MockPage()
        vista_cliente.mostrar_informacion_cliente(
            page, lambda _e: None, lambda *_: None, lambda: None
        )
        self.assertEqual(base_datos.obtener_usuario_activo()["dias_racha"], 3)
        self.assertIn("3 días", collect_texts(page.controls))


if __name__ == "__main__":
    unittest.main()
