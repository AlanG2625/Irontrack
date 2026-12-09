from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import base_datos
from vistas import vista_inicio


class MockPage:
    """Headless mock of flet.Page for unit and black-box UI tests."""

    def __init__(self, width: float = 400, height: float = 800):
        self.title = ""
        self.padding = 0
        self.spacing = 0
        self.bgcolor = None
        self.width = width
        self.height = height
        self.controls = []
        self.overlay = []
        self.data = None
        self.drawer = None
        self.snack_bar = None
        self.on_resize = None
        self.scheduled_tasks = []
        self.update_count = 0

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        self.update_count += 1

    def run_task(self, handler, *args, **kwargs):
        self.scheduled_tasks.append((handler, args, kwargs))
        return None

    async def show_drawer(self):
        return None

    async def close_drawer(self):
        return None


def iter_controls(root):
    """Yield every Flet control recursively from a control or list of controls."""
    if root is None:
        return
    if isinstance(root, (list, tuple)):
        for item in root:
            yield from iter_controls(item)
        return

    yield root

    for attr in ("content", "leading", "title", "subtitle", "trailing"):
        child = getattr(root, attr, None)
        if child is not None:
            yield from iter_controls(child)

    for attr in ("controls", "actions", "rows", "cells", "columns"):
        children = getattr(root, attr, None)
        if isinstance(children, (list, tuple)):
            for child in children:
                yield from iter_controls(child)


def collect_texts(root) -> list[str]:
    """Collect all non-empty Text.value strings in a control subtree."""
    texts = []
    for ctrl in iter_controls(root):
        val = getattr(ctrl, "value", None)
        if isinstance(val, str) and val != "":
            texts.append(val)
    return texts


def find_controls(root, predicate):
    """Return all controls in subtree matching predicate(ctrl)."""
    return [ctrl for ctrl in iter_controls(root) if predicate(ctrl)]


class IsolatedDBTestCase(unittest.TestCase):
    """Base TestCase with an isolated temporary SQLite DB per test."""

    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._temp_dir.name) / "test_irontrack.db"
        self._db_patcher = patch.object(base_datos, "RUTA_BD", self.db_path)
        self._db_patcher.start()
        vista_inicio.reiniciar_estado_entrenamiento()
        base_datos.inicializar_bd()

    def tearDown(self):
        vista_inicio.reiniciar_estado_entrenamiento()
        self._db_patcher.stop()
        self._temp_dir.cleanup()
