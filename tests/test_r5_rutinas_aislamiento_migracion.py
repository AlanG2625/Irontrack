import ast
from pathlib import Path
import re
import sqlite3
import unittest

import base_datos
from vistas import vista_rutinas

from tests.helpers import IsolatedDBTestCase, MockPage, collect_texts


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestR5RutinasAislamientoMigracion(IsolatedDBTestCase):
    def test_ast_y_fuente_vistas_sin_sqlite_ni_sql_en_rutinas(self):
        archivos = (
            REPO_ROOT / "vistas" / "vista_inicio.py",
            REPO_ROOT / "vistas" / "vista_rutinas.py",
        )
        patron_sql = re.compile(
            r"\b(SELECT|INSERT|UPDATE|DELETE)\b.*\brutinas\b",
            re.IGNORECASE | re.DOTALL,
        )

        for ruta in archivos:
            codigo = ruta.read_text(encoding="utf-8")
            self.assertNotIn("conectar(", codigo, f"{ruta.name} no debe llamar conectar(")
            self.assertNotIn("sqlite3", codigo, f"{ruta.name} no debe referenciar sqlite3")

            arbol = ast.parse(codigo, filename=str(ruta))
            for nodo in ast.walk(arbol):
                if isinstance(nodo, ast.Import):
                    for alias in nodo.names:
                        self.assertNotEqual(alias.name, "sqlite3")
                elif isinstance(nodo, ast.ImportFrom):
                    self.assertNotEqual(nodo.module, "sqlite3")
                elif isinstance(nodo, ast.Call):
                    if isinstance(nodo.func, ast.Attribute):
                        self.assertNotEqual(nodo.func.attr, "conectar")
                    elif isinstance(nodo.func, ast.Name):
                        self.assertNotEqual(nodo.func.id, "conectar")
                elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
                    self.assertIsNone(
                        patron_sql.search(nodo.value),
                        f"SQL directo detectado en {ruta.name}: {nodo.value!r}",
                    )

    def test_mostrar_seccion_rutinas_con_drawer_none_no_falla(self):
        base_datos.registrar_usuario(
            nombre="Usuario Drawer",
            correo="drawer@irontrack.test",
            password="Password123!",
            edad=24,
            nivel_experiencia="Principiante",
            proximo_pago="2027-02-01",
        )
        page = MockPage(width=400, height=800)
        page.drawer = None

        vista_rutinas.mostrar_seccion_rutinas(
            page=page,
            abrir_menu=lambda _e: None,
            actualizar_pantalla=lambda *_: None,
            mostrar_detalle_rutina=lambda *_: None,
        )

        self.assertIsNone(page.drawer)
        self.assertIn("PLANIFICADOR DE RUTINAS", collect_texts(page.controls))

    def test_aislamiento_rutinas_entre_usuarios_del_mismo_nivel(self):
        uid_a = base_datos.registrar_usuario(
            nombre="Usuario A",
            correo="usuario_a@irontrack.test",
            password="Password123!",
            edad=27,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-02-01",
        )
        uid_b = base_datos.registrar_usuario(
            nombre="Usuario B",
            correo="usuario_b@irontrack.test",
            password="Password123!",
            edad=29,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-02-01",
        )

        resumen_b_antes = base_datos.obtener_resumen_rutinas_semana(
            nivel="Intermedio", usuario_id=uid_b
        )
        lunes_b_antes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid_b
        )
        lunes_a_antes = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid_a
        )
        self.assertGreater(len(lunes_a_antes), 2)
        self.assertEqual(len(lunes_a_antes), len(lunes_b_antes))

        # Usuario A modifica Lunes: actualiza el primero, elimina el segundo, agrega uno nuevo
        id_actualizar = lunes_a_antes[0]["id"]
        id_eliminar = lunes_a_antes[1]["id"]
        ejercicios_editados = [
            {
                "id": id_actualizar,
                "ejercicio": "REMO PERSONALIZADO A",
                "series": "5",
                "repeticiones": "6-8",
                "descanso": "3 MIN",
            },
            *[
                {
                    "id": item["id"],
                    "ejercicio": item["ejercicio"],
                    "series": item["series"],
                    "repeticiones": item["repeticiones"],
                    "descanso": item["descanso"],
                }
                for item in lunes_a_antes[2:]
            ],
            {
                "id": None,
                "ejercicio": "DOMINADAS LASTRADAS A",
                "series": "4",
                "repeticiones": "8",
                "descanso": "2 MIN",
            },
        ]

        base_datos.guardar_rutina_dia(
            dia_semana="Lunes",
            grupo_muscular="ESPALDA CUSTOM A",
            ejercicios=ejercicios_editados,
            ids_eliminados=[id_eliminar],
            nivel="Intermedio",
            usuario_id=uid_a,
        )

        lunes_a_despues = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid_a
        )
        nombres_a = [e["ejercicio"] for e in lunes_a_despues]
        self.assertIn("REMO PERSONALIZADO A", nombres_a)
        self.assertIn("DOMINADAS LASTRADAS A", nombres_a)
        self.assertNotIn(lunes_a_antes[1]["ejercicio"], nombres_a)
        self.assertEqual(lunes_a_despues[0]["grupo_muscular"], "ESPALDA CUSTOM A")

        # Usuario B permanece intacto
        lunes_b_despues = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=uid_b
        )
        resumen_b_despues = base_datos.obtener_resumen_rutinas_semana(
            nivel="Intermedio", usuario_id=uid_b
        )
        self.assertEqual(
            [(e["ejercicio"], e["series"], e["repeticiones"], e["descanso"]) for e in lunes_b_despues],
            [(e["ejercicio"], e["series"], e["repeticiones"], e["descanso"]) for e in lunes_b_antes],
        )
        self.assertEqual(resumen_b_despues, resumen_b_antes)

    def test_eliminar_todos_los_ejercicios_no_resucita_rutinas_por_defecto(self):
        uid = base_datos.registrar_usuario(
            nombre="Usuario Sin Rutinas",
            correo="vacio@irontrack.test",
            password="Password123!",
            edad=23,
            nivel_experiencia="Intermedio",
            proximo_pago="2027-02-01",
        )
        dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

        for dia in dias:
            registros = base_datos.obtener_rutina_dia(
                dia, nivel="Intermedio", usuario_id=uid
            )
            ids_a_borrar = [reg["id"] for reg in registros]
            base_datos.guardar_rutina_dia(
                dia_semana=dia,
                grupo_muscular="Descanso",
                ejercicios=[],
                ids_eliminados=ids_a_borrar,
                nivel="Intermedio",
                usuario_id=uid,
            )

        resumen = base_datos.obtener_resumen_rutinas_semana(
            dias_orden=dias, nivel="Intermedio", usuario_id=uid
        )
        self.assertEqual(resumen, [(d, "Descanso", 0) for d in dias])
        for dia in dias:
            self.assertEqual(
                base_datos.obtener_rutina_dia(dia, nivel="Intermedio", usuario_id=uid),
                [],
            )

    def test_migracion_bd_legacy_sin_usuario_id_ni_rutinas_inicializadas(self):
        # Reemplazar la BD con un esquema legacy real (sin usuario_id ni rutinas_inicializadas)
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
                    objetivo TEXT DEFAULT 'Mantenimiento'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE rutinas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                INSERT INTO usuario (
                    nombre, correo, password, edad, nivel_experiencia,
                    proximo_pago, dias_racha, sesion_activa
                ) VALUES ('Legacy User', 'legacy@irontrack.test', 'plainpass', 30, 'Intermedio', '2027-01-01', 2, 1)
                """
            )
            conn.execute(
                """
                INSERT INTO rutinas (
                    dia_semana, grupo_muscular, ejercicio, series, repeticiones, descanso, nivel
                ) VALUES ('Lunes', 'PULL LEGACY', 'REMO LEGACY', '4', '10', '2 MIN', 'Intermedio')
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
        finally:
            conn.close()

        self.assertIn("rutinas_inicializadas", cols_usuario)
        self.assertIn("usuario_id", cols_rutinas)

        legacy_user = base_datos.obtener_usuario_activo()
        self.assertIsNotNone(legacy_user)
        self.assertEqual(legacy_user["correo"], "legacy@irontrack.test")

        # Primera consulta inicializa rutinas propias del usuario legacy (clonando la plantilla migrada)
        rutina_legacy = base_datos.obtener_rutina_dia(
            "Lunes", nivel="Intermedio", usuario_id=legacy_user["id"]
        )
        self.assertGreater(len(rutina_legacy), 0)
        self.assertEqual(rutina_legacy[0]["usuario_id"], legacy_user["id"])
        self.assertEqual(rutina_legacy[0]["ejercicio"], "REMO LEGACY")


if __name__ == "__main__":
    unittest.main()
