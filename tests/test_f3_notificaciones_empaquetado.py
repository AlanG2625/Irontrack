import asyncio
from datetime import datetime
from pathlib import Path
import sys
import time
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import flet as ft

import base_datos
import main
from utilidades import DIAS_SEMANA_ESPANOL
from vistas import vista_entrenamiento_activo

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


REPO_ROOT = Path(__file__).resolve().parent.parent


class ServiceMockPage(MockPage):
    def __init__(self, width: float = 400, height: float = 800):
        super().__init__(width=width, height=height)
        if not hasattr(self, "services"):
            self.services = []
        self.on_app_lifecycle_state_change = None


def _build_fake_flet_notifications(can_exact: bool = True, fail_exact_once: bool = False):
    registros = {
        "instances": [],
        "request_permissions": 0,
        "show": [],
        "schedule": [],
        "cancel": [],
    }
    estado_exact = {"failed": False}

    class AndroidScheduleMode:
        EXACT_ALLOW_WHILE_IDLE = "EXACT_ALLOW_WHILE_IDLE"
        INEXACT_ALLOW_WHILE_IDLE = "INEXACT_ALLOW_WHILE_IDLE"

    class AndroidOptions:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
            self._kwargs = kwargs

    class NotificationOptions:
        def __init__(self, android=None, **kwargs):
            self.android = android
            self._kwargs = kwargs

    class Notifications:
        def __init__(self):
            registros["instances"].append(self)

        async def request_permissions(self):
            registros["request_permissions"] += 1
            return True

        async def can_schedule_exact_alarms(self):
            return can_exact

        async def show(self, **kwargs):
            registros["show"].append(kwargs)

        async def schedule(self, **kwargs):
            if (
                fail_exact_once
                and not estado_exact["failed"]
                and kwargs.get("schedule_mode") == AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE
            ):
                estado_exact["failed"] = True
                raise RuntimeError("Exact alarm permission denied")
            registros["schedule"].append(kwargs)

        async def cancel(self, notif_id):
            registros["cancel"].append(notif_id)

    modulo = SimpleNamespace(
        Notifications=Notifications,
        NotificationOptions=NotificationOptions,
        AndroidOptions=AndroidOptions,
        AndroidScheduleMode=AndroidScheduleMode,
    )
    return modulo, registros


class TestF3NotificacionesEmpaquetado(IsolatedDBTestCase):
    def _registrar_usuario(self, modalidad="Calistenia", correo="f3@irontrack.test"):
        uid = base_datos.registrar_usuario(
            nombre="Atleta F3",
            correo=correo,
            password="Password123!",
            edad=26,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-11-01",
            modalidad=modalidad,
        )
        base_datos.establecer_usuario_activo(uid)
        return uid

    # ------------------------------------------------------------------
    # AC5: requirements.txt y pyproject.toml (dependencias + permisos Android)
    # ------------------------------------------------------------------

    def test_requirements_y_pyproject_dependencias_y_permisos_android(self):
        req_path = REPO_ROOT / "requirements.txt"
        self.assertTrue(req_path.is_file(), "Debe existir requirements.txt")
        req_lines = [
            line.strip()
            for line in req_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        for pkg in (
            "flet==1.1.4",
            "flet-charts==1.1.4",
            "flet-audio==1.1.4",
            "flet-notifications==1.1.4",
        ):
            self.assertIn(pkg, req_lines, f"Falta {pkg} en requirements.txt")
        self.assertTrue(
            any(line.startswith("httpx") for line in req_lines),
            "Falta httpx en requirements.txt",
        )

        pyproject_path = REPO_ROOT / "pyproject.toml"
        self.assertTrue(pyproject_path.is_file(), "Debe existir pyproject.toml")
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))

        deps = data.get("project", {}).get("dependencies", [])
        for pkg in (
            "flet==1.1.4",
            "flet-charts==1.1.4",
            "flet-audio==1.1.4",
            "flet-notifications==1.1.4",
        ):
            self.assertIn(pkg, deps, f"Falta {pkg} en [project].dependencies")
        self.assertTrue(
            any(d.startswith("httpx") for d in deps),
            "Falta httpx en [project].dependencies",
        )

        tool_flet = data.get("tool", {}).get("flet", {})
        self.assertEqual(tool_flet.get("org"), "com.alan.irontrack")
        self.assertEqual(tool_flet.get("product"), "IronTrack")
        self.assertEqual(tool_flet.get("app", {}).get("icon"), "assets/icon.png")

        permisos = tool_flet.get("android", {}).get("permission", {})
        for perm in (
            "android.permission.POST_NOTIFICATIONS",
            "android.permission.SCHEDULE_EXACT_ALARM",
            "android.permission.VIBRATE",
        ):
            self.assertTrue(
                permisos.get(perm) is True,
                f"Permiso {perm} debe ser true en [tool.flet.android.permission]",
            )

    # ------------------------------------------------------------------
    # AC6.1: calcular_segundos_restantes determinista
    # ------------------------------------------------------------------

    def test_calcular_segundos_restantes_determinista(self):
        self.assertEqual(
            vista_entrenamiento_activo.calcular_segundos_restantes(1000.0, ahora=955.2),
            45,
        )
        self.assertEqual(
            vista_entrenamiento_activo.calcular_segundos_restantes(1000.0, ahora=1000.0),
            0,
        )
        self.assertEqual(
            vista_entrenamiento_activo.calcular_segundos_restantes(1000.0, ahora=1042.5),
            0,
        )
        self.assertEqual(
            vista_entrenamiento_activo.calcular_segundos_restantes(None, ahora=1000.0),
            0,
        )

    # ------------------------------------------------------------------
    # AC6.2 & AC6.3: PAUSE/HIDE y RESUME/SHOW en los 3 temporizadores
    # ------------------------------------------------------------------

    def test_ciclo_vida_descanso_transicion_y_trabajo_notificaciones_y_sincronizacion(self):
        self._registrar_usuario(modalidad="Calistenia", correo="notif_f3@irontrack.test")
        fake_fn, reg = _build_fake_flet_notifications(can_exact=True)

        async def noop_async(*_args, **_kwargs):
            return None

        with (
            patch.dict(sys.modules, {"flet_notifications": fake_fn}),
            patch.object(vista_entrenamiento_activo, "reproducir_alarma", side_effect=noop_async) as mock_alarma,
            patch.object(vista_entrenamiento_activo, "disparar_haptica", side_effect=noop_async) as mock_haptica,
        ):
            # 1) Temporizador de DESCANSO entre series
            page = ServiceMockPage(width=420, height=820)
            ejercicios = [
                {
                    "ejercicio": "PLANCHA",
                    "series": "2",
                    "repeticiones": "30 SEG",
                    "descanso": "60 SEG",
                    "descanso_ejercicio": "45 SEG",
                },
                {
                    "ejercicio": "FONDOS",
                    "series": "2",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "descanso_ejercicio": "60 SEG",
                },
            ]
            vista_entrenamiento_activo.mostrar_entrenamiento_activo(
                page=page,
                dia="Lunes",
                grupo="CALISTENIA",
                ejercicios_datos=ejercicios,
                abrir_menu=lambda _e: None,
                actualizar_pantalla=lambda *_: None,
                volver_a_inicio=lambda: None,
                modalidad="Calistenia",
            )

            btn_serie = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and any(
                    "✓ COMPLETAR SERIE 1" in t or "✓ COMPLETAR RONDA 1" in t
                    for t in collect_texts(c)
                ),
            )
            self.assertEqual(len(btn_serie), 1)
            btn_serie[0].on_click(None)
            estado = page.data["entrenamiento_activo"]
            self.assertTrue(estado["descanso_activo"])
            estado["timestamp_fin"] = time.time() + 40

            # Si está pausado, PAUSE no debe disparar notificaciones
            estado["descanso_pausado"] = True
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.PAUSE
                )
            )
            self.assertEqual(len(reg["show"]), 0)
            self.assertEqual(len(reg["schedule"]), 0)
            estado["descanso_pausado"] = False

            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.PAUSE
                )
            )
            self.assertEqual(len(reg["instances"]), 1)
            self.assertIn(reg["instances"][0], page.services)
            self.assertNotIn(reg["instances"][0], page.overlay)
            self.assertEqual(reg["request_permissions"], 1)
            self.assertEqual(len(reg["show"]), 1)
            show_call = reg["show"][0]
            self.assertEqual(show_call["id"], 1001)
            android_opts = show_call["options"].android
            self.assertTrue(android_opts.ongoing)
            self.assertTrue(android_opts.uses_chronometer)
            self.assertTrue(android_opts.chronometer_count_down)
            self.assertTrue(android_opts.show_timestamp)
            self.assertFalse(android_opts.auto_cancel)

            self.assertEqual(len(reg["schedule"]), 1)
            sched_call = reg["schedule"][0]
            self.assertEqual(sched_call["id"], 1002)
            self.assertEqual(
                sched_call["schedule_mode"],
                fake_fn.AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE,
            )

            # Simular que pasaron ~25s en segundo plano antes de RESUME
            estado["timestamp_fin"] = time.time() + 15
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.RESUME
                )
            )
            self.assertIn(1001, reg["cancel"])
            self.assertIn(1002, reg["cancel"])
            self.assertTrue(estado["descanso_activo"])
            self.assertLessEqual(estado["descanso_seg_restantes"], 16)
            self.assertGreaterEqual(estado["descanso_seg_restantes"], 14)

            # 2) Temporizador de TRANSICIÓN entre ejercicios (HIDE -> RESUME ya expirado)
            reg["show"].clear()
            reg["schedule"].clear()
            reg["cancel"].clear()
            btn_s2 = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and any(
                    "✓ COMPLETAR SERIE 2" in t or "✓ COMPLETAR RONDA 2" in t
                    for t in collect_texts(c)
                ),
            )
            self.assertEqual(len(btn_s2), 1)
            btn_s2[0].on_click(None)
            self.assertTrue(estado["transicion_activa"])
            estado["timestamp_fin"] = time.time() + 30

            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.HIDE
                )
            )
            self.assertEqual(len(reg["show"]), 1)
            self.assertEqual(len(reg["schedule"]), 1)

            # Expiró durante segundo plano -> al volver con RESUME debe concluir y avanzar a FONDOS
            estado["timestamp_fin"] = time.time() - 2
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.RESUME
                )
            )
            self.assertIn(1001, reg["cancel"])
            self.assertIn(1002, reg["cancel"])
            self.assertFalse(estado["transicion_activa"])
            self.assertEqual(estado["ejercicio_idx"], 1)
            self.assertGreaterEqual(mock_alarma.call_count, 1)
            self.assertGreaterEqual(mock_haptica.call_count, 1)

            # 3) Temporizador de CRONÓMETRO DE TRABAJO (PAUSE -> SHOW ya expirado)
            reg["show"].clear()
            reg["schedule"].clear()
            reg["cancel"].clear()
            page_w = ServiceMockPage(width=420, height=820)
            vista_entrenamiento_activo.mostrar_entrenamiento_activo(
                page=page_w,
                dia="Martes",
                grupo="ISOMÉTRICOS",
                ejercicios_datos=[ejercicios[0]],
                abrir_menu=lambda _e: None,
                actualizar_pantalla=lambda *_: None,
                volver_a_inicio=lambda: None,
                modalidad="Calistenia",
            )
            btn_crono = find_controls(
                page_w.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and any("INICIAR CRONÓMETRO" in t.upper() for t in collect_texts(c)),
            )
            btn_crono[0].on_click(None)
            est_w = page_w.data["entrenamiento_activo"]
            self.assertTrue(est_w["cronometro_trabajo"]["activo"])
            est_w["cronometro_trabajo"]["timestamp_fin"] = time.time() + 25

            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page_w, ft.AppLifecycleState.PAUSE
                )
            )
            self.assertEqual(len(reg["show"]), 1)
            self.assertEqual(len(reg["schedule"]), 1)

            est_w["cronometro_trabajo"]["timestamp_fin"] = time.time() - 1
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page_w, ft.AppLifecycleState.SHOW
                )
            )
            self.assertIn(1001, reg["cancel"])
            self.assertIn(1002, reg["cancel"])
            self.assertFalse(est_w["cronometro_trabajo"]["activo"])
            self.assertEqual(est_w["cronometro_trabajo"]["seg_restantes"], 0)

    def test_fallback_alarma_inexacta_y_degradacion_sin_flet_notifications(self):
        self._registrar_usuario(modalidad="Gimnasio", correo="inexact_f3@irontrack.test")
        page = ServiceMockPage(width=420, height=820)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="PUSH",
            ejercicios_datos=[("PRESS", "3", "10", "60 SEG")],
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
        )
        btn = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "✓ COMPLETAR SERIE 1" in collect_texts(c),
        )
        btn[0].on_click(None)
        estado = page.data["entrenamiento_activo"]
        estado["timestamp_fin"] = time.time() + 45

        # Caso A: can_schedule_exact_alarms() == False
        fake_no_exact, reg_a = _build_fake_flet_notifications(can_exact=False)
        with patch.dict(sys.modules, {"flet_notifications": fake_no_exact}):
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page, ft.AppLifecycleState.PAUSE
                )
            )
        self.assertEqual(len(reg_a["schedule"]), 1)
        self.assertEqual(
            reg_a["schedule"][0]["schedule_mode"],
            fake_no_exact.AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE,
        )

        # Caso B: exact lanza error -> fallback automático a INEXACT_ALLOW_WHILE_IDLE
        page_b = ServiceMockPage(width=420, height=820)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page_b,
            dia="Lunes",
            grupo="PUSH",
            ejercicios_datos=[("PRESS", "3", "10", "60 SEG")],
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
        )
        btn_b = find_controls(
            page_b.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "✓ COMPLETAR SERIE 1" in collect_texts(c),
        )
        btn_b[0].on_click(None)
        page_b.data["entrenamiento_activo"]["timestamp_fin"] = time.time() + 45

        fake_err_exact, reg_b = _build_fake_flet_notifications(
            can_exact=True, fail_exact_once=True
        )
        with patch.dict(sys.modules, {"flet_notifications": fake_err_exact}):
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page_b, ft.AppLifecycleState.PAUSE
                )
            )
        self.assertEqual(len(reg_b["schedule"]), 1)
        self.assertEqual(
            reg_b["schedule"][0]["schedule_mode"],
            fake_err_exact.AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE,
        )

        # Caso C: flet_notifications no instalado -> degrada sin error
        with patch.dict(sys.modules, {"flet_notifications": None}):
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page_b, ft.AppLifecycleState.PAUSE
                )
            )
            asyncio.run(
                vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                    page_b, ft.AppLifecycleState.RESUME
                )
            )

    # ------------------------------------------------------------------
    # AC6.4: main.py enlaza on_app_lifecycle_state_change y restaura modalidad en on_resize
    # ------------------------------------------------------------------

    def test_main_enlaza_ciclo_vida_y_restaura_modalidad_en_resize(self):
        uid = self._registrar_usuario(modalidad="Calistenia", correo="main_f3@irontrack.test")
        dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")
        if dia_hoy == "Domingo":
            base_datos.guardar_rutina_dia(
                dia_semana="Domingo",
                grupo_muscular="CALISTENIA DOM",
                ejercicios=[
                    {
                        "ejercicio": "FLEXIONES",
                        "series": "3",
                        "repeticiones": "15",
                        "descanso": "60 SEG",
                    }
                ],
                nivel="Intermedio",
                usuario_id=uid,
                modalidad="Calistenia",
            )

        page = ServiceMockPage(width=380, height=780)
        main.main(page)

        self.assertIsNotNone(
            page.on_app_lifecycle_state_change,
            "main.py debe enlazar page.on_app_lifecycle_state_change",
        )

        llamadas_lifecycle = []

        async def spy_lifecycle(p, state):
            llamadas_lifecycle.append((p, state))

        with patch.object(
            vista_entrenamiento_activo,
            "manejar_cambio_ciclo_vida",
            side_effect=spy_lifecycle,
        ):
            # En pantalla 'inicio' (no entrenamiento_activo) no debe delegar
            res_inicio = page.on_app_lifecycle_state_change(
                SimpleNamespace(state=ft.AppLifecycleState.PAUSE)
            )
            if asyncio.iscoroutine(res_inicio):
                asyncio.run(res_inicio)
            self.assertEqual(len(llamadas_lifecycle), 0)

            # Entrar a entrenamiento activo desde inicio
            btn_iniciar = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and "⚡ INICIAR ENTRENAMIENTO GUIADO" in collect_texts(c),
            )
            self.assertEqual(len(btn_iniciar), 1)
            asyncio.run(btn_iniciar[0].on_click(None))

            self.assertEqual(
                page.data["entrenamiento_activo"]["modalidad"], "Calistenia"
            )

            # En entrenamiento_activo sí debe delegar a manejar_cambio_ciclo_vida
            res_act = page.on_app_lifecycle_state_change(
                SimpleNamespace(state=ft.AppLifecycleState.PAUSE)
            )
            if asyncio.iscoroutine(res_act):
                asyncio.run(res_act)
            self.assertEqual(len(llamadas_lifecycle), 1)
            self.assertEqual(llamadas_lifecycle[0][1], ft.AppLifecycleState.PAUSE)

        # Al rotar/redimensionar (on_resize), debe preservar modalidad='Calistenia'
        page.width = 820
        page.on_resize(None)
        self.assertEqual(
            page.data["entrenamiento_activo"]["modalidad"], "Calistenia"
        )


if __name__ == "__main__":
    unittest.main()
