from pathlib import Path
import unittest

import utilidades


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestR7AssetsIntegridad(unittest.TestCase):
    def test_logos_jpg_existen_y_estan_referenciados_con_extension_exacta(self):
        assets_dir = REPO_ROOT / "assets"
        self.assertTrue((assets_dir / "Logo edicion.jpg").is_file())
        self.assertTrue((assets_dir / "Logo historial.jpg").is_file())
        self.assertEqual(utilidades.obtener_nombre_imagen("Logo edicion.jpg"), "Logo edicion.jpg")
        self.assertEqual(utilidades.obtener_nombre_imagen("Logo historial.jpg"), "Logo historial.jpg")

        main_src = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
        rutinas_src = (REPO_ROOT / "vistas" / "vista_rutinas.py").read_text(encoding="utf-8")

        self.assertIn("Logo historial.jpg", main_src)
        self.assertNotIn("Logo historial.png", main_src)
        self.assertIn("Logo edicion.jpg", rutinas_src)
        self.assertNotIn("Logo edicion.png", rutinas_src)

    def test_gitignore_si_existe_excluye_artefactos_esperados(self):
        gitignore = REPO_ROOT / ".gitignore"
        if gitignore.exists():
            contenido = gitignore.read_text(encoding="utf-8")
            self.assertIn(".venv/", contenido)
            self.assertIn("__pycache__/", contenido)
            self.assertIn("*.db", contenido)


if __name__ == "__main__":
    unittest.main()
