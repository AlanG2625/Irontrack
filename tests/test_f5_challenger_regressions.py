import base_datos
import importador_pdf
from vistas import vista_entrenamiento_activo

from tests.helpers import IsolatedDBTestCase


class TestF5ChallengerRegressions(IsolatedDBTestCase):
    def test_inicializar_bd_no_corrompe_orden_cero_al_reiniciar(self):
        uid = base_datos.registrar_usuario(
            nombre="Orden Zero",
            correo="ord0_reg@irontrack.test",
            password="Password123!",
            edad=25,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-01-01",
            modalidad="Gimnasio",
        )
        existentes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
        )
        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="PECHO",
            ejercicios=[
                {
                    "ejercicio": "PRIMERO",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "orden": 0,
                },
                {
                    "ejercicio": "SEGUNDO",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "orden": 1,
                },
                {
                    "ejercicio": "TERCERO",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "orden": 2,
                },
            ],
            ids_eliminados=[r["id"] for r in existentes],
            nivel="Intermedio",
            usuario_id=uid,
            modalidad="Gimnasio",
        )

        antes = [
            r["ejercicio"]
            for r in base_datos.obtener_rutina_dia(
                "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
            )
        ]
        self.assertEqual(antes, ["PRIMERO", "SEGUNDO", "TERCERO"])

        # Simular reinicio de app llamando nuevamente a inicializar_bd()
        base_datos.inicializar_bd()

        despues = [
            r["ejercicio"]
            for r in base_datos.obtener_rutina_dia(
                "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
            )
        ]
        self.assertEqual(despues, ["PRIMERO", "SEGUNDO", "TERCERO"])

    def test_extraer_segundos_transicion_clamp_negativos_a_cero(self):
        self.assertEqual(
            vista_entrenamiento_activo.extraer_segundos_transicion("-15 SEG"), 0
        )
        self.assertEqual(
            vista_entrenamiento_activo.extraer_segundos_transicion("-5 MIN"), 0
        )
        self.assertEqual(
            vista_entrenamiento_activo.extraer_segundos_transicion("-5"), 0
        )

    def test_guardar_rutina_importada_fusion_preserva_orden_cero(self):
        uid = base_datos.registrar_usuario(
            nombre="Fusion Orden",
            correo="fusion_ord0@irontrack.test",
            password="Password123!",
            edad=26,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-01-01",
            modalidad="Gimnasio",
        )
        existentes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
        )
        # Guardar primero orden=1 (id menor) y luego orden=0 (id mayor)
        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="PECHO PREVIO",
            ejercicios=[
                {
                    "ejercicio": "EX_MID",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "bloque_id": 1,
                    "orden": 1,
                },
                {
                    "ejercicio": "EX_A_ZERO",
                    "series": "3",
                    "repeticiones": "10",
                    "descanso": "60 SEG",
                    "bloque_id": 1,
                    "orden": 0,
                },
            ],
            ids_eliminados=[r["id"] for r in existentes],
            nivel="Intermedio",
            usuario_id=uid,
            modalidad="Gimnasio",
        )

        importador_pdf.guardar_rutina_importada(
            [
                {
                    "dia_semana": "Lunes",
                    "grupo_muscular": "NUEVO",
                    "ejercicios": [
                        {
                            "ejercicio": "EX_C",
                            "series": "3",
                            "repeticiones": "10",
                            "descanso": "60 SEG",
                            "bloque_id": 1,
                            "orden": 1,
                        }
                    ],
                }
            ],
            usuario_id=uid,
            nivel="Intermedio",
            modalidad="Gimnasio",
            reemplazar_existentes=False,
        )

        despues = [
            r["ejercicio"]
            for r in base_datos.obtener_rutina_dia(
                "Lunes", nivel="Intermedio", usuario_id=uid, modalidad="Gimnasio"
            )
        ]
        self.assertEqual(despues, ["EX_A_ZERO", "EX_MID", "EX_C"])
