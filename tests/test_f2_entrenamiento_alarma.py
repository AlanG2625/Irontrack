import asyncio
from datetime import date
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import wave

import flet as ft

import base_datos
from vistas import vista_entrenamiento_activo

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


REPO_ROOT = Path(__file__).resolve().parent.parent


class ServiceMockPage(MockPage):
    def __init__(self, width: float = 400, height: float = 800):
        super().__init__(width=width, height=height)
        if not hasattr(self, "services"):
            self.services = []


def _collect_labels_and_texts(root) -> list[str]:
    from tests.helpers import iter_controls

    items = list(collect_texts(root))
    for ctrl in iter_controls(root):
        for attr in ("label", "hint_text", "tooltip"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str) and val != "":
                items.append(val)
    return items


class TestF2EntrenamientoAlarma(IsolatedDBTestCase):
    def _registrar_usuario(self, modalidad="Gimnasio", correo="f2@irontrack.test"):
        uid = base_datos.registrar_usuario(
            nombre="Atleta F2",
            correo=correo,
            password="Password123!",
            edad=26,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-09-01",
            modalidad=modalidad,
        )
        base_datos.establecer_usuario_activo(uid)
        return uid

    # ------------------------------------------------------------------
    # AC4.1: Assets de audio en assets/sonidos/
    # ------------------------------------------------------------------

    def test_assets_sonidos_cuatro_wav_validos_y_ligeros(self):
        dir_sonidos = REPO_ROOT / "assets" / "sonidos"
        self.assertTrue(dir_sonidos.is_dir(), "Debe existir assets/sonidos/.")

        esperados = ("campana.wav", "pitido.wav", "gong.wav", "digital.wav")
        archivos_wav = sorted(p.name for p in dir_sonidos.glob("*.wav"))
        self.assertGreaterEqual(len(archivos_wav), 3)
        self.assertLessEqual(len(archivos_wav), 4)
        for nombre in esperados:
            ruta = dir_sonidos / nombre
            self.assertTrue(ruta.is_file(), f"Falta archivo de audio {nombre}")
            self.assertLess(ruta.stat().st_size, 50 * 1024, f"{nombre} supera 50 KB")
            with wave.open(str(ruta), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 22050)
                frames = wf.getnframes()
                self.assertGreater(frames, 0)
                duracion = frames / wf.getframerate()
                self.assertGreaterEqual(duracion, 0.25)
                self.assertLessEqual(duracion, 1.5)
                self.assertGreater(len(wf.readframes(frames)), 0)

    # ------------------------------------------------------------------
    # AC3.1: Circuitos (>=2 vs individual), no contiguos, series_totales max, checklist
    # ------------------------------------------------------------------

    def test_circuitos_agrupacion_y_checklist_por_ronda(self):
        self._registrar_usuario(modalidad="Calistenia", correo="circ_f2@irontrack.test")
        ejercicios = [
            {
                "id": 10,
                "ejercicio": "BAR DIPS",
                "series": "3",
                "repeticiones": "12",
                "descanso": "90 SEG",
                "bloque_id": 1,
                "orden": 0,
                "descanso_ejercicio": "45 SEG",
            },
            {
                "id": 11,
                "ejercicio": "PLANCHA AISLADA",
                "series": "2",
                "repeticiones": "45 SEG",
                "descanso": "60 SEG",
                "bloque_id": 99,  # solo 1 ejercicio -> debe quedar individual
                "orden": 1,
                "descanso_ejercicio": "30 SEG",
            },
            {
                "id": 12,
                "ejercicio": "PULL UPS",
                "series": "2",  # miembro heterogéneo menor que 3
                "repeticiones": "10",
                "descanso": "90 SEG",
                "bloque_id": 1,  # no contiguo al id=10 -> se agrupa en primera aparición
                "orden": 2,
                "descanso_ejercicio": "60 SEG",
            },
        ]

        norm = vista_entrenamiento_activo._normalizar_ejercicios(ejercicios)
        bloques = vista_entrenamiento_activo._construir_bloques_entrenamiento(norm)

        self.assertEqual(len(bloques), 2)
        self.assertEqual(bloques[0]["tipo"], "circuito")
        self.assertEqual(bloques[0]["indices"], [0, 2])
        self.assertEqual(bloques[0]["series_totales"], 3)
        self.assertEqual(bloques[1]["tipo"], "individual")
        self.assertEqual(bloques[1]["indices"], [1])

        page = ServiceMockPage(width=420, height=820)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="CALISTENIA CIRCUITO",
            ejercicios_datos=ejercicios,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
            modalidad="Calistenia",
        )

        textos = "\n".join(collect_texts(page.controls))
        self.assertTrue(
            any(k in textos.upper() for k in ("BISERIE", "CIRCUITO")),
            f"Debe mostrar tarjeta de circuito/biserie: {textos}",
        )
        self.assertIn("RONDA 1", textos.upper())

        checkboxes = find_controls(page.controls, lambda c: isinstance(c, ft.Checkbox))
        self.assertEqual(len(checkboxes), 2)
        for cb in checkboxes:
            cb.value = True
            if getattr(cb, "on_change", None):
                cb.on_change(SimpleNamespace(control=cb))

        btn_ronda = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("COMPLETAR RONDA" in t.upper() for t in collect_texts(c)),
        )
        self.assertEqual(len(btn_ronda), 1)
        btn_ronda[0].on_click(None)

        estado = page.data["entrenamiento_activo"]
        self.assertEqual(estado["series_hechas"], [1, 0, 1])

        # Completar rondas 2 y 3: PULL UPS (max=2) no debe pasar de 2
        for _ in range(2):
            btn_ronda_loop = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and any("COMPLETAR RONDA" in t.upper() for t in collect_texts(c)),
            )
            if btn_ronda_loop:
                btn_ronda_loop[0].on_click(None)

        self.assertEqual(estado["series_hechas"][0], 3)
        self.assertEqual(estado["series_hechas"][2], 2)

    # ------------------------------------------------------------------
    # AC3.2: Transición editable, 0 SEG, ---, clamp -15s, vista previa y auto-avance
    # ------------------------------------------------------------------

    def test_transicion_entre_ejercicios_parseo_clamp_y_auto_avance(self):
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("0"), 0)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("0 SEG"), 0)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("0 MIN"), 0)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("---"), 60)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion(""), 60)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("45 SEG"), 45)
        self.assertEqual(vista_entrenamiento_activo.extraer_segundos_transicion("2 MIN"), 120)

        self._registrar_usuario(modalidad="Gimnasio", correo="trans_f2@irontrack.test")
        ejercicios = [
            {
                "ejercicio": "SENTADILLA",
                "series": "1",
                "repeticiones": "8",
                "descanso": "90 SEG",
                "descanso_ejercicio": "20 SEG",
            },
            {
                "ejercicio": "PRENSA",
                "series": "2",
                "repeticiones": "12",
                "descanso": "90 SEG",
                "descanso_ejercicio": "0 SEG",
            },
            {
                "ejercicio": "GEMELOS",
                "series": "1",
                "repeticiones": "15",
                "descanso": "60 SEG",
                "descanso_ejercicio": "60 SEG",
            },
        ]

        page = ServiceMockPage(width=420, height=820)
        alarmas = []
        hapticas = []

        async def fake_alarma(*_args, **_kwargs):
            alarmas.append(True)

        async def fake_haptica(*_args, **_kwargs):
            hapticas.append(True)

        with (
            patch.object(vista_entrenamiento_activo, "reproducir_alarma", side_effect=fake_alarma),
            patch.object(vista_entrenamiento_activo, "disparar_haptica", side_effect=fake_haptica),
        ):
            vista_entrenamiento_activo.mostrar_entrenamiento_activo(
                page=page,
                dia="Martes",
                grupo="PIERNA",
                ejercicios_datos=ejercicios,
                abrir_menu=lambda _e: None,
                actualizar_pantalla=lambda *_: None,
                volver_a_inicio=lambda: None,
                modalidad="Gimnasio",
            )

            # Completar única serie de SENTADILLA -> debe abrir transición (20 SEG) hacia PRENSA
            btn_serie = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and "✓ COMPLETAR SERIE 1" in collect_texts(c),
            )
            self.assertEqual(len(btn_serie), 1)
            btn_serie[0].on_click(None)

            estado = page.data["entrenamiento_activo"]
            self.assertTrue(estado["transicion_activa"])
            self.assertEqual(estado["transicion_seg_restantes"], 20)
            self.assertEqual(estado["transicion_siguiente_idx"], 1)

            textos = "\n".join(collect_texts(page.controls))
            self.assertIn("SIGUIENTE:", textos.upper())
            self.assertIn("PRENSA", textos.upper())
            self.assertIn("IR AL SIGUIENTE", textos.upper())

            # Probar +15s (20 -> 35) y -15s x3 con clamp a 0 y avance automático
            btn_mas15 = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and "+15s" in collect_texts(c),
            )
            btn_menos15 = find_controls(
                page.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and "-15s" in collect_texts(c),
            )
            self.assertGreaterEqual(len(btn_mas15), 1)
            self.assertGreaterEqual(len(btn_menos15), 1)

            btn_mas15[-1].on_click(None)
            self.assertEqual(estado["transicion_seg_restantes"], 35)

            btn_menos15[-1].on_click(None)  # 20
            self.assertEqual(estado["transicion_seg_restantes"], 20)
            btn_menos15[-1].on_click(None)  # 5
            self.assertEqual(estado["transicion_seg_restantes"], 5)
            btn_menos15[-1].on_click(None)  # clamp -> 0 y avanza a PRENSA
            self.assertFalse(estado["transicion_activa"])
            self.assertEqual(estado["ejercicio_idx"], 1)

            # Completar las 2 series de PRENSA (descanso_ejercicio='0 SEG') -> salta transición directo a GEMELOS
            for num in (1, 2):
                b = find_controls(
                    page.controls,
                    lambda c, n=num: getattr(c, "on_click", None) is not None
                    and f"✓ COMPLETAR SERIE {n}" in collect_texts(c),
                )
                self.assertEqual(len(b), 1)
                b[0].on_click(None)

            self.assertFalse(estado["transicion_activa"])
            self.assertEqual(estado["ejercicio_idx"], 2)

        # Verificar expiración por bucle_transicion con timestamp_fin vencido
        page2 = ServiceMockPage(width=420, height=820)
        with (
            patch.object(vista_entrenamiento_activo, "reproducir_alarma", side_effect=fake_alarma) as mock_al,
            patch.object(vista_entrenamiento_activo, "disparar_haptica", side_effect=fake_haptica) as mock_hp,
        ):
            vista_entrenamiento_activo.mostrar_entrenamiento_activo(
                page=page2,
                dia="Martes",
                grupo="PIERNA",
                ejercicios_datos=ejercicios,
                abrir_menu=lambda _e: None,
                actualizar_pantalla=lambda *_: None,
                volver_a_inicio=lambda: None,
                modalidad="Gimnasio",
            )
            b1 = find_controls(
                page2.controls,
                lambda c: getattr(c, "on_click", None) is not None
                and "✓ COMPLETAR SERIE 1" in collect_texts(c),
            )
            b1[0].on_click(None)
            est2 = page2.data["entrenamiento_activo"]
            self.assertTrue(est2["transicion_activa"])
            self.assertGreaterEqual(len(page2.scheduled_tasks), 1)
            handler, args, kwargs = page2.scheduled_tasks[-1]
            # Simular que ya transcurrió timestamp_fin
            est2["timestamp_fin"] = 0.0
            est2["transicion_seg_restantes"] = 0
            asyncio.run(handler(*args, **kwargs))

            self.assertFalse(est2["transicion_activa"])
            self.assertEqual(est2["ejercicio_idx"], 1)
            self.assertGreaterEqual(mock_al.call_count, 1)
            self.assertGreaterEqual(mock_hp.call_count, 1)

    # ------------------------------------------------------------------
    # AC3.3: Cronómetro de trabajo por tiempo y restaurar_estado=True
    # ------------------------------------------------------------------

    def test_cronometro_trabajo_y_restaurar_estado_preserva_modalidad_y_estados(self):
        self.assertEqual(vista_entrenamiento_activo.es_objetivo_por_tiempo("45 SEG"), 45)
        self.assertEqual(vista_entrenamiento_activo.es_objetivo_por_tiempo("90 S"), 90)
        self.assertEqual(vista_entrenamiento_activo.es_objetivo_por_tiempo("1 MIN"), 60)
        self.assertEqual(vista_entrenamiento_activo.es_objetivo_por_tiempo("30 MIN"), 1800)
        self.assertIsNone(vista_entrenamiento_activo.es_objetivo_por_tiempo("10"))
        self.assertIsNone(vista_entrenamiento_activo.es_objetivo_por_tiempo("8-12"))
        self.assertIsNone(vista_entrenamiento_activo.es_objetivo_por_tiempo("5 KM"))

        self._registrar_usuario(modalidad="Calistenia", correo="work_f2@irontrack.test")
        ejercicios = [
            {
                "ejercicio": "PLANCHA ISOMÉTRICA",
                "series": "3",
                "repeticiones": "45 SEG",
                "descanso": "60 SEG",
                "bloque_id": 1,
                "descanso_ejercicio": "30 SEG",
            },
            {
                "ejercicio": "L-SIT",
                "series": "3",
                "repeticiones": "30 SEG",
                "descanso": "60 SEG",
                "bloque_id": 1,
                "descanso_ejercicio": "60 SEG",
            },
        ]

        page = ServiceMockPage(width=380, height=780)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Miércoles",
            grupo="CORE CALISTENIA",
            ejercicios_datos=ejercicios,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
            modalidad="Calistenia",
        )

        textos = "\n".join(collect_texts(page.controls))
        self.assertIn("CRONÓMETRO", textos.upper())

        btn_crono = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("INICIAR CRONÓMETRO" in t.upper() for t in collect_texts(c)),
        )
        self.assertEqual(len(btn_crono), 1)
        btn_crono[0].on_click(None)

        estado = page.data["entrenamiento_activo"]
        self.assertTrue(estado["cronometro_trabajo"]["activo"])
        self.assertIsNotNone(estado["cronometro_trabajo"]["timestamp_fin"])
        estado["checklist_ronda"] = {0: True}

        # Restaurar estado tras resize: modalidad, checklist_ronda y cronometro_trabajo se preservan
        page.width = 820
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Miércoles",
            grupo="CORE CALISTENIA",
            ejercicios_datos=ejercicios,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
            restaurar_estado=True,
            modalidad=estado.get("modalidad"),
        )
        estado_res = page.data["entrenamiento_activo"]
        self.assertEqual(estado_res["modalidad"], "Calistenia")
        self.assertTrue(estado_res["cronometro_trabajo"]["activo"])
        self.assertEqual(estado_res["checklist_ronda"].get(0), True)

    # ------------------------------------------------------------------
    # AC3.4: Registro opcional de distancia_km en Running
    # ------------------------------------------------------------------

    def test_running_modal_rpe_guarda_distancia_km_opcional(self):
        uid = self._registrar_usuario(modalidad="Running", correo="run_f2@irontrack.test")
        ejercicios = [
            {
                "ejercicio": "RODAJE AERÓBICO",
                "series": "1",
                "repeticiones": "8 KM",
                "descanso": "2 MIN",
                "descanso_ejercicio": "60 SEG",
            }
        ]

        page = ServiceMockPage(width=420, height=820)
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Jueves",
            grupo="RUNNING FONDO",
            ejercicios_datos=ejercicios,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
            modalidad="Running",
        )

        btn_fin = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and "★ FINALIZAR ENTRENAMIENTO" in collect_texts(c),
        )
        self.assertEqual(len(btn_fin), 1)
        btn_fin[0].on_click(None)
        self.assertEqual(len(page.overlay), 1)

        tfs = find_controls(page.overlay[0], lambda c: isinstance(c, ft.TextField))
        campos_dist = [tf for tf in tfs if tf.label and "Distancia" in tf.label]
        self.assertEqual(len(campos_dist), 1)
        campos_dist[0].value = "7.25"

        btn_guardar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR Y REGISTRAR" in collect_texts(c),
        )
        self.assertEqual(len(btn_guardar), 1)
        btn_guardar[0].on_click(None)

        sesiones = base_datos.obtener_sesiones_usuario(uid)
        self.assertEqual(len(sesiones), 1)
        self.assertEqual(sesiones[0]["modalidad"], "Running")
        self.assertAlmostEqual(float(sesiones[0]["distancia_km"]), 7.25, places=2)

    # ------------------------------------------------------------------
    # AC4.2 & AC4.3: Audio en page.services, HapticFeedback, FilePicker & Alarma Modal
    # ------------------------------------------------------------------

    def test_reproducir_alarma_en_page_services_sobrevive_overlay_y_degrada_sin_flet_audio(self):
        class FakeAudio:
            instancias = []

            def __init__(self, src="", volume=1.0, autoplay=False, **_kwargs):
                self.src = src
                self.volume = volume
                self.autoplay = autoplay
                self.played = False
                FakeAudio.instancias.append(self)

            async def play(self):
                self.played = True

        fake_mod = SimpleNamespace(Audio=FakeAudio)
        page = ServiceMockPage()
        page.overlay.append(ft.Text("Modal temporal"))

        with patch.dict(sys.modules, {"flet_audio": fake_mod}):
            asyncio.run(vista_entrenamiento_activo.reproducir_alarma(page, "sonidos/gong.wav", 0.65))

        self.assertGreaterEqual(len(FakeAudio.instancias), 1)
        audio_inst = FakeAudio.instancias[-1]
        self.assertTrue(audio_inst.played)
        self.assertAlmostEqual(audio_inst.volume, 0.65, places=2)
        self.assertIn(audio_inst, page.services)
        self.assertNotIn(audio_inst, page.overlay)

        # Limpiar overlay no elimina el servicio de audio
        page.overlay.clear()
        self.assertIn(audio_inst, page.services)

        # Si flet_audio no está instalado, degrada con seguridad sin lanzar excepción
        with patch.dict(sys.modules, {"flet_audio": None}):
            asyncio.run(vista_entrenamiento_activo.reproducir_alarma(page, "sonidos/campana.wav", 0.8))

    def test_haptica_y_modal_alarma_con_file_picker_path_y_bytes(self):
        uid = self._registrar_usuario(modalidad="Gimnasio", correo="alarma_f2@irontrack.test")
        page = ServiceMockPage(width=420, height=820)

        # HapticFeedback mock en page.services
        haptic_calls = []

        class FakeHaptic:
            async def heavy_impact(self):
                haptic_calls.append("heavy_impact")

            async def vibrate(self):
                haptic_calls.append("vibrate")

        with patch.object(ft, "HapticFeedback", return_value=FakeHaptic()):
            asyncio.run(vista_entrenamiento_activo.disparar_haptica(page))
        self.assertIn("heavy_impact", haptic_calls)

        # Abrir entrenamiento activo y modal de Alarma
        vista_entrenamiento_activo.mostrar_entrenamiento_activo(
            page=page,
            dia="Lunes",
            grupo="PUSH",
            ejercicios_datos=[("PRESS", "3", "10", "60 SEG")],
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            volver_a_inicio=lambda: None,
        )

        btn_alarma = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("ALARMA" in t.upper() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(len(btn_alarma), 1)
        btn_alarma[0].on_click(None)
        self.assertEqual(len(page.overlay), 1)

        # Ajustar volumen en Slider y seleccionar tono 'gong.wav'
        sliders = find_controls(page.overlay[0], lambda c: isinstance(c, ft.Slider))
        self.assertEqual(len(sliders), 1)
        sliders[0].value = 0.4

        btn_gong = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and any("gong" in t.lower() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(len(btn_gong), 1)
        self.assertIsNotNone(btn_gong[0])
        btn_gong[0].on_click(None)

        # Probar botón "PROBAR" en el modal de alarma
        btn_probar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and any("PROBAR" in t.upper() for t in collect_texts(c)),
        )
        self.assertEqual(len(btn_probar), 1)
        alarmas_probar = []
        hapticas_probar = []

        async def spy_alarma(p, ruta, vol):
            alarmas_probar.append((p, ruta, vol))
            return True

        async def spy_haptica(p):
            hapticas_probar.append(p)
            return True

        with (
            patch.object(vista_entrenamiento_activo, "reproducir_alarma", side_effect=spy_alarma),
            patch.object(vista_entrenamiento_activo, "disparar_haptica", side_effect=spy_haptica),
        ):
            res_probar = btn_probar[0].on_click(None)
            if asyncio.iscoroutine(res_probar):
                asyncio.run(res_probar)
            while page.scheduled_tasks:
                h, a, kw = page.scheduled_tasks.pop(0)
                asyncio.run(h(*a, **kw))

        self.assertEqual(len(alarmas_probar), 1)
        self.assertIn("gong.wav", str(alarmas_probar[0][1]))
        self.assertAlmostEqual(float(alarmas_probar[0][2]), 0.4, places=2)
        self.assertEqual(len(hapticas_probar), 1)

        # Probar FilePicker con path directo primero y luego bytes fallback (Scoped Storage)
        llamadas_picker = []
        archivo_local = self.db_path.parent / "tono_local.wav"
        archivo_local.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

        class FakeFilePickerPath:
            async def pick_files(self, **kwargs):
                llamadas_picker.append(kwargs)
                return [
                    SimpleNamespace(
                        name="tono_local.wav",
                        size=12,
                        path=str(archivo_local),
                        bytes=None,
                    )
                ]

        class FakeFilePickerBytes:
            async def pick_files(self, **kwargs):
                llamadas_picker.append(kwargs)
                return [
                    SimpleNamespace(
                        name="mi_tono_custom.wav",
                        size=12,
                        path=None,
                        bytes=b"RIFF\x00\x00\x00\x00WAVE",
                    )
                ]

        btn_elegir = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and any("ELEGIR TONO" in t.upper() for t in collect_texts(c)),
        )
        self.assertEqual(len(btn_elegir), 1)

        with (
            patch.object(vista_entrenamiento_activo, "crear_file_picker", return_value=FakeFilePickerPath()),
            patch.object(ft, "FilePicker", return_value=FakeFilePickerPath()),
        ):
            res_p = btn_elegir[0].on_click(None)
            if asyncio.iscoroutine(res_p):
                asyncio.run(res_p)

        with (
            patch.object(vista_entrenamiento_activo, "crear_file_picker", return_value=FakeFilePickerBytes()),
            patch.object(ft, "FilePicker", return_value=FakeFilePickerBytes()),
        ):
            res_b = btn_elegir[0].on_click(None)
            if asyncio.iscoroutine(res_b):
                asyncio.run(res_b)

        self.assertEqual(len(llamadas_picker), 2)
        self.assertTrue(all(c.get("with_data") for c in llamadas_picker))
        ruta_custom_esperada = (
            base_datos.obtener_ruta_bd().parent / "sonidos_custom" / "mi_tono_custom.wav"
        )
        self.assertTrue(ruta_custom_esperada.is_file())

        btn_guardar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and "GUARDAR" in collect_texts(c),
        )
        self.assertEqual(len(btn_guardar), 1)
        btn_guardar[0].on_click(None)

        usr = base_datos.obtener_usuario_activo()
        self.assertEqual(usr["id"], uid)
        self.assertEqual(usr["alarma_sonido"], str(ruta_custom_esperada))
        self.assertAlmostEqual(float(usr["alarma_volumen"]), 0.4, places=2)


if __name__ == "__main__":
    unittest.main()
