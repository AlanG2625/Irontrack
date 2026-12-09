from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_REFERENCES = (
    "vista_temporizador",
    "mostrar_temporizador",
    "EstadoTemporizador",
    "Icono temporizador.png",
)


class TestR1TemporizadorEliminado(unittest.TestCase):
    def test_archivos_temporizador_no_existen(self):
        self.assertFalse(
            (REPO_ROOT / "vistas" / "vista_temporizador.py").exists(),
            "vistas/vista_temporizador.py debe haber sido eliminado.",
        )
        self.assertFalse(
            (REPO_ROOT / "assets" / "Icono temporizador.png").exists(),
            "assets/Icono temporizador.png debe haber sido eliminado.",
        )

    def test_cero_referencias_en_codigo_python(self):
        py_files = [
            path
            for path in REPO_ROOT.rglob("*.py")
            if ".venv" not in path.parts
            and "__pycache__" not in path.parts
            and "tests" not in path.parts
        ]
        self.assertTrue(len(py_files) > 0, "Debe haber archivos .py en el proyecto.")

        for py_file in py_files:
            content = py_file.read_text(encoding="utf-8")
            for forbidden in FORBIDDEN_REFERENCES:
                self.assertNotIn(
                    forbidden,
                    content,
                    f"Referencia prohibida '{forbidden}' encontrada en {py_file.relative_to(REPO_ROOT)}",
                )


if __name__ == "__main__":
    unittest.main()
