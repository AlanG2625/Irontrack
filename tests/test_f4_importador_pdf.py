import ast
import asyncio
import base64
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import flet as ft
import httpx

import base_datos
import importador_pdf
from vistas import vista_rutinas

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts, find_controls


REPO_ROOT = Path(__file__).resolve().parent.parent


class ServiceMockPage(MockPage):
    def __init__(self, width: float = 400, height: float = 800):
        super().__init__(width=width, height=height)
        if not hasattr(self, "services"):
            self.services = []


class TestF4ImportadorPDF(IsolatedDBTestCase):
    def _registrar_usuario(self, modalidad="Gimnasio", correo="f4@irontrack.test"):
        uid = base_datos.registrar_usuario(
            nombre="Atleta PDF",
            correo=correo,
            password="Password123!",
            edad=27,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-10-01",
            modalidad=modalidad,
        )
        base_datos.establecer_usuario_activo(uid)
        return uid

    # ------------------------------------------------------------------
    # Aislamiento SQL en importador_pdf.py y vistas/vista_rutinas.py
    # ------------------------------------------------------------------

    def test_ast_aislamiento_sqlite_en_importador_y_vista_rutinas(self):
        archivos = (
            REPO_ROOT / "importador_pdf.py",
            REPO_ROOT / "vistas" / "vista_rutinas.py",
        )
        patron_sql = re.compile(
            r"\b(SELECT|INSERT|UPDATE|DELETE)\b.*\brutinas\b",
            re.IGNORECASE | re.DOTALL,
        )
        for ruta in archivos:
            codigo = ruta.read_text(encoding="utf-8")
            self.assertNotIn("sqlite3", codigo)
            self.assertNotIn("conectar(", codigo)
            arbol = ast.parse(codigo, filename=str(ruta))
            for nodo in ast.walk(arbol):
                if isinstance(nodo, ast.Import):
                    for alias in nodo.names:
                        self.assertNotEqual(alias.name, "sqlite3")
                elif isinstance(nodo, ast.ImportFrom):
                    self.assertNotEqual(nodo.module, "sqlite3")
                elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
                    self.assertIsNone(patron_sql.search(nodo.value))

    # ------------------------------------------------------------------
    # Payload base64 y responseSchema OpenAPI 3.0 estricto
    # ------------------------------------------------------------------

    def test_construir_payload_gemini_base64_y_response_schema_estricto(self):
        with self.assertRaises(importador_pdf.ErrorImportacionPDF):
            importador_pdf.construir_payload_gemini(b"")

        pdf_falso = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
        payload = importador_pdf.construir_payload_gemini(
            pdf_falso, modalidad="Calistenia", nivel="Intermedio"
        )

        parts = payload["contents"][0]["parts"]
        inline_parts = [p["inlineData"] for p in parts if "inlineData" in p]
        self.assertEqual(len(inline_parts), 1)
        self.assertEqual(inline_parts[0]["mimeType"], "application/pdf")
        self.assertEqual(
            base64.b64decode(inline_parts[0]["data"].encode("ascii")), pdf_falso
        )

        gen_cfg = payload["generationConfig"]
        self.assertEqual(gen_cfg["responseMimeType"], "application/json")
        schema = gen_cfg["responseSchema"]
        self.assertEqual(schema["type"], "OBJECT")
        self.assertIn("dias", schema["required"])

        # Verificar bloque_id compatible con Gemini OpenAPI 3.0 (nullable: True, nunca lista)
        ej_props = schema["properties"]["dias"]["items"]["properties"]["ejercicios"]["items"]["properties"]
        self.assertEqual(ej_props["bloque_id"]["type"], "INTEGER")
        self.assertTrue(ej_props["bloque_id"].get("nullable"))

    # ------------------------------------------------------------------
    # Cliente httpx.MockTransport, normalización y manejo seguro de errores
    # ------------------------------------------------------------------

    def test_extraer_rutina_desde_pdf_mock_transport_exito_y_errores_sin_leak(self):
        pdf_bytes = b"%PDF-1.4 rutina test"
        api_key_secreta = "AIzaSuperSecreta9999"
        capturado = {}

        respuesta_gemini_json = {
            "dias": [
                {
                    "dia_semana": "Miercoles",
                    "grupo_muscular": "ESPALDA Y BÍCEPS",
                    "ejercicios": [
                        {
                            "ejercicio": "DOMINADAS",
                            "series": "4",
                            "repeticiones": "8",
                            "descanso": "2 MIN",
                            "descanso_ejercicio": "45 SEG",
                            "bloque_id": 0,
                            "orden": 0,
                        },
                        {
                            "ejercicio": "CURL MARTILLO",
                            "series": "3",
                            "repeticiones": "12",
                            "descanso": "90 SEG",
                            "descanso_ejercicio": "60 SEG",
                            "bloque_id": 1,
                            "orden": 1,
                        },
                    ],
                }
            ]
        }

        def handler_ok(request: httpx.Request) -> httpx.Response:
            capturado["url"] = str(request.url)
            capturado["method"] = request.method
            capturado["api_key_header"] = request.headers.get("x-goog-api-key")
            capturado["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": json.dumps(respuesta_gemini_json)}
                                ]
                            }
                        }
                    ]
                },
            )

        client = httpx.Client(transport=httpx.MockTransport(handler_ok))
        try:
            dias = importador_pdf.extraer_rutina_desde_pdf(
                pdf_bytes=pdf_bytes,
                api_key=api_key_secreta,
                modalidad="Calistenia",
                nivel="Intermedio",
                client=client,
            )
            self.assertFalse(client.is_closed, "No debe cerrar un client inyectado.")
        finally:
            client.close()

        self.assertEqual(capturado["method"], "POST")
        self.assertIn(":generateContent", capturado["url"])
        self.assertEqual(capturado["api_key_header"], api_key_secreta)
        self.assertEqual(
            capturado["body"]["generationConfig"]["responseSchema"],
            importador_pdf.GEMINI_RESPONSE_SCHEMA,
        )

        self.assertEqual(len(dias), 1)
        self.assertEqual(dias[0]["dia_semana"], "Miércoles")
        self.assertIsNone(dias[0]["ejercicios"][0]["bloque_id"])
        self.assertEqual(dias[0]["ejercicios"][1]["bloque_id"], 1)

        # Errores HTTP, timeout y JSON inválido nunca exponen api_key
        for status in (401, 429, 500):
            def handler_err(_req: httpx.Request, code=status) -> httpx.Response:
                return httpx.Response(code, json={"error": {"message": f"Err {code} {api_key_secreta}"}})

            with httpx.Client(transport=httpx.MockTransport(handler_err)) as err_client:
                with self.assertRaises(importador_pdf.ErrorImportacionPDF) as ctx:
                    importador_pdf.extraer_rutina_desde_pdf(
                        pdf_bytes, api_key_secreta, client=err_client
                    )
                self.assertNotIn(api_key_secreta, str(ctx.exception))

        def handler_timeout(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout", request=req)

        with httpx.Client(transport=httpx.MockTransport(handler_timeout)) as to_client:
            with self.assertRaises(importador_pdf.ErrorImportacionPDF) as ctx:
                importador_pdf.extraer_rutina_desde_pdf(
                    pdf_bytes, api_key_secreta, client=to_client
                )
            self.assertNotIn(api_key_secreta, str(ctx.exception))

        def handler_bad_json(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "{no valido"}]}}]},
            )

        with httpx.Client(transport=httpx.MockTransport(handler_bad_json)) as bj_client:
            with self.assertRaises(importador_pdf.ErrorImportacionPDF) as ctx:
                importador_pdf.extraer_rutina_desde_pdf(
                    pdf_bytes, api_key_secreta, client=bj_client
                )
            self.assertNotIn(api_key_secreta, str(ctx.exception))

    # ------------------------------------------------------------------
    # Guardado: reemplazo y fusión sin colisiones de bloque_id / orden
    # ------------------------------------------------------------------

    def test_guardar_rutina_importada_reemplazo_y_fusion(self):
        uid = self._registrar_usuario(modalidad="Gimnasio", correo="merge_f4@irontrack.test")
        existentes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
        )
        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="PECHO PREVIO",
            ejercicios=[
                {
                    "ejercicio": "PRESS PREVIO A",
                    "series": "4",
                    "repeticiones": "8",
                    "descanso": "2 MIN",
                    "bloque_id": 1,
                    "orden": 0,
                    "descanso_ejercicio": "60 SEG",
                },
                {
                    "ejercicio": "PRESS PREVIO B",
                    "series": "4",
                    "repeticiones": "10",
                    "descanso": "2 MIN",
                    "bloque_id": 1,
                    "orden": 1,
                    "descanso_ejercicio": "60 SEG",
                },
            ],
            ids_eliminados=[e["id"] for e in existentes],
            nivel="Intermedio",
            usuario_id=uid,
            modalidad="Gimnasio",
        )

        importados = [
            {
                "dia_semana": "Lunes",
                "grupo_muscular": "IMPORTADO NUEVO",
                "ejercicios": [
                    {
                        "ejercicio": "APERTURAS IMPORTADAS",
                        "series": "3",
                        "repeticiones": "12",
                        "descanso": "60 SEG",
                        "descanso_ejercicio": "45 SEG",
                        "bloque_id": 1,  # debe desplazarse > 1 al fusionar
                        "orden": 0,
                    },
                    {
                        "ejercicio": "CRUCE POLEA IMPORTADO",
                        "series": "3",
                        "repeticiones": "15",
                        "descanso": "60 SEG",
                        "descanso_ejercicio": "60 SEG",
                        "bloque_id": 1,
                        "orden": 1,
                    },
                ],
            }
        ]

        # 1. Fusión (reemplazar_existentes=False)
        total_fusion = importador_pdf.guardar_rutina_importada(
            importados,
            modalidad="Gimnasio",
            nivel="Intermedio",
            usuario_id=uid,
            reemplazar_existentes=False,
        )
        self.assertEqual(total_fusion, 2)
        lunes_fusion = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
        )
        self.assertEqual(len(lunes_fusion), 4)
        self.assertEqual(lunes_fusion[0]["grupo_muscular"], "PECHO PREVIO")
        self.assertEqual(lunes_fusion[0]["bloque_id"], 1)
        self.assertEqual(lunes_fusion[1]["bloque_id"], 1)
        self.assertGreater(lunes_fusion[2]["bloque_id"], 1)
        self.assertEqual(lunes_fusion[2]["bloque_id"], lunes_fusion[3]["bloque_id"])
        self.assertGreater(lunes_fusion[2]["orden"], lunes_fusion[1]["orden"])

        # 2. Reemplazo (reemplazar_existentes=True)
        total_reemp = importador_pdf.guardar_rutina_importada(
            importados,
            modalidad="Gimnasio",
            nivel="Intermedio",
            usuario_id=uid,
            reemplazar_existentes=True,
        )
        self.assertEqual(total_reemp, 2)
        lunes_reemp = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
        )
        self.assertEqual(len(lunes_reemp), 2)
        self.assertEqual(lunes_reemp[0]["grupo_muscular"], "IMPORTADO NUEVO")
        self.assertEqual(lunes_reemp[0]["ejercicio"], "APERTURAS IMPORTADAS")

    # ------------------------------------------------------------------
    # Flujo UI en vistas/vista_rutinas.py con FilePicker + previsualización editable
    # ------------------------------------------------------------------

    def test_ui_vista_rutinas_importar_pdf_previsualizar_editar_y_guardar(self):
        uid = self._registrar_usuario(modalidad="Calistenia", correo="ui_pdf@irontrack.test")
        base_datos.actualizar_gemini_api_key("AIzaKeyVista123", usuario_id=uid)

        page = ServiceMockPage(width=420, height=820)
        vista_rutinas.mostrar_seccion_rutinas(
            page, lambda _e: None, lambda *_: None, lambda *_: None
        )

        btn_importar = find_controls(
            page.controls,
            lambda c: getattr(c, "on_click", None) is not None
            and any("IMPORTAR DESDE PDF" in t.upper() for t in collect_texts(c)),
        )
        self.assertEqual(len(btn_importar), 1)

        llamadas_picker = []

        class FakePdfPicker:
            async def pick_files(self, **kwargs):
                llamadas_picker.append(kwargs)
                return [
                    SimpleNamespace(
                        name="rutina_calistenia.pdf",
                        size=24,
                        path=None,  # Scoped Storage: solo bytes
                        bytes=b"%PDF-1.4\n%rutina",
                    )
                ]

        rutina_mock = [
            {
                "dia_semana": "Sábado",
                "grupo_muscular": "HABILIDADES PDF",
                "ejercicios": [
                    {
                        "ejercicio": "HANDSTAND HOLD",
                        "series": "4",
                        "repeticiones": "30 SEG",
                        "descanso": "90 SEG",
                        "descanso_ejercicio": "45 SEG",
                        "bloque_id": None,
                        "orden": 0,
                    }
                ],
            }
        ]

        with (
            patch.object(vista_rutinas, "crear_file_picker", return_value=FakePdfPicker(), create=True),
            patch.object(ft, "FilePicker", return_value=FakePdfPicker()),
            patch.object(importador_pdf, "extraer_rutina_desde_pdf", return_value=rutina_mock) as mock_ext,
        ):
            res_click = btn_importar[0].on_click(None)
            if asyncio.iscoroutine(res_click):
                asyncio.run(res_click)
            while page.scheduled_tasks:
                handler, args, kwargs = page.scheduled_tasks.pop(0)
                asyncio.run(handler(*args, **kwargs))

            # Si primero se abre un modal de API Key/análisis antes de previsualizar, pulsar Analizar
            if page.overlay and not any(
                "HANDSTAND HOLD" in t for t in collect_texts(page.overlay[0])
            ):
                btn_analizar = find_controls(
                    page.overlay[0],
                    lambda c: getattr(c, "on_click", None) is not None
                    and any("ANALIZAR" in t.upper() or "EXTRAER" in t.upper() for t in collect_texts(c)),
                )
                if btn_analizar:
                    res = btn_analizar[0].on_click(None)
                    if asyncio.iscoroutine(res):
                        asyncio.run(res)
                    while page.scheduled_tasks:
                        handler, args, kwargs = page.scheduled_tasks.pop(0)
                        asyncio.run(handler(*args, **kwargs))

        self.assertEqual(len(llamadas_picker), 1)
        self.assertTrue(llamadas_picker[0].get("with_data"))
        self.assertIn("pdf", llamadas_picker[0].get("allowed_extensions", []))
        self.assertGreaterEqual(mock_ext.call_count, 1)

        # Debe mostrarse modal de previsualización editable
        self.assertEqual(len(page.overlay), 1)
        tfs = find_controls(page.overlay[0], lambda c: isinstance(c, ft.TextField))
        for tf in tfs:
            if (tf.value or "") == "HANDSTAND HOLD":
                tf.value = "HANDSTAND WALL EDITADO"

        # Confirmar guardar en BD
        btn_confirmar = find_controls(
            page.overlay[0],
            lambda c: getattr(c, "on_click", None) is not None
            and any("GUARDAR" in t.upper() or "IMPORTAR RUTINA" in t.upper() for t in collect_texts(c)),
        )
        self.assertGreaterEqual(len(btn_confirmar), 1)
        res_save = btn_confirmar[-1].on_click(None)
        if asyncio.iscoroutine(res_save):
            asyncio.run(res_save)

        sabado = base_datos.obtener_rutina_dia(
            "Sábado", nivel="Intermedio", usuario_id=uid, modalidad="Calistenia"
        )
        self.assertEqual(len(sabado), 1)
        self.assertEqual(sabado[0]["ejercicio"], "HANDSTAND WALL EDITADO")
        self.assertEqual(sabado[0]["grupo_muscular"], "HABILIDADES PDF")


if __name__ == "__main__":
    unittest.main()
