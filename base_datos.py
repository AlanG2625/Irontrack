from datetime import date, datetime, timedelta
from hashlib import pbkdf2_hmac
import hmac
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3


_RUTA_BD_LOCAL = Path(__file__).resolve().parent / "irontrack.db"
_RUTA_BD_INICIAL = _RUTA_BD_LOCAL


def obtener_ruta_bd() -> Path:
    if Path(RUTA_BD) != _RUTA_BD_INICIAL:
        return Path(RUTA_BD)
    storage_dir = os.environ.get("FLET_APP_STORAGE_DATA", "").strip()
    if storage_dir:
        ruta_dir = Path(storage_dir)
        ruta_dir.mkdir(parents=True, exist_ok=True)
        return ruta_dir / "irontrack.db"
    return _RUTA_BD_INICIAL


RUTA_BD = _RUTA_BD_INICIAL
NIVELES_EXPERIENCIA = ("Principiante", "Intermedio", "Avanzado")
MODALIDADES = ("Gimnasio", "Calistenia", "Running")
MODALIDAD_DEFECTO = "Gimnasio"
TIPOS_BLOQUE = ("estandar", "emom", "tabata", "piramide", "circuito")
TIPOS_OBJETIVO = ("reps", "tiempo")
SONIDO_ALARMA_DEFECTO = "campana.wav"
VOLUMEN_ALARMA_DEFECTO = 0.8
DESCANSO_EJERCICIO_DEFECTO = "60 SEG"
CATEGORIAS_LOGROS = (
    "Fuerza / Peso",
    "Repeticiones",
    "Habilidad / Calistenia",
    "Tiempo / Resistencia",
)
ITERACIONES_PASSWORD = 310_000


def conectar():
    ruta = obtener_ruta_bd()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta)
    conexion.row_factory = sqlite3.Row
    return conexion


def _normalizar_modalidad(modalidad: str | None) -> str:
    if not modalidad:
        return MODALIDAD_DEFECTO
    valor = str(modalidad).strip()
    for opcion in MODALIDADES:
        if valor.lower() == opcion.lower():
            return opcion
    raise ValueError("Selecciona una modalidad válida (Gimnasio, Calistenia o Running).")


def _normalizar_bloque_id(bloque_id):
    if bloque_id is None:
        return None
    texto = str(bloque_id).strip()
    if not texto or texto.lower() in ("none", "null", "0", "individual"):
        return None
    try:
        entero = int(texto)
        return entero if entero > 0 else None
    except ValueError:
        return texto


def _normalizar_tipo_bloque(tipo_bloque: str | None) -> str:
    valor = str(tipo_bloque or "estandar").strip().lower()
    if valor in TIPOS_BLOQUE:
        return valor
    return "estandar"


def _normalizar_tipo_objetivo(tipo_objetivo: str | None) -> str:
    valor = str(tipo_objetivo or "reps").strip().lower()
    if valor in ("tiempo", "seg", "segundos", "estatico", "estático"):
        return "tiempo"
    return "reps"


def generar_niveles_piramide(
    modalidad_piramide: str = "completa",
    inicio: int = 2,
    fin: int = 10,
    incremento: int = 2,
) -> list[int]:
    """Genera una lista de repeticiones o duraciones por nivel para una pirámide."""
    try:
        inicio_i = max(1, int(inicio))
    except (TypeError, ValueError):
        inicio_i = 2
    try:
        fin_i = max(1, int(fin))
    except (TypeError, ValueError):
        fin_i = 10
    try:
        paso = max(1, int(incremento))
    except (TypeError, ValueError):
        paso = 2

    menor = min(inicio_i, fin_i)
    mayor = max(inicio_i, fin_i)
    ascendente = list(range(menor, mayor + 1, paso))
    if ascendente[-1] != mayor:
        ascendente.append(mayor)

    mod = str(modalidad_piramide or "completa").strip().lower()
    if mod == "ascendente":
        return ascendente
    if mod == "descendente":
        return list(reversed(ascendente))
    return ascendente + list(reversed(ascendente[:-1]))


def _entero_positivo(valor, defecto: int, minimo: int = 1) -> int:
    try:
        return max(minimo, int(valor))
    except (TypeError, ValueError):
        return defecto


def construir_config_bloque(
    tipo_bloque: str | None,
    config: dict | str | None = None,
) -> dict:
    """Normaliza y completa la configuración JSON de un bloque según su método."""
    tipo = _normalizar_tipo_bloque(tipo_bloque)
    datos: dict = {}
    if isinstance(config, dict):
        datos = dict(config)
    elif isinstance(config, str) and config.strip():
        try:
            cargado = json.loads(config)
            if isinstance(cargado, dict):
                datos = cargado
        except (ValueError, TypeError):
            datos = {}

    if tipo == "emom":
        duracion = _entero_positivo(
            datos.get("duracion_minutos", datos.get("rondas")), 10
        )
        rondas = _entero_positivo(datos.get("rondas", duracion), duracion)
        return {"duracion_minutos": duracion, "rondas": rondas}

    if tipo == "tabata":
        trabajo = _entero_positivo(datos.get("trabajo_seg"), 20)
        descanso = _entero_positivo(datos.get("descanso_seg"), 10, minimo=0)
        intervalos = _entero_positivo(datos.get("intervalos"), 8)
        es_clasico = trabajo == 20 and descanso == 10 and intervalos == 8
        return {
            "trabajo_seg": trabajo,
            "descanso_seg": descanso,
            "intervalos": intervalos,
            "es_clasico": es_clasico,
        }

    if tipo == "piramide":
        mod = str(datos.get("modalidad_piramide") or "completa").strip().lower()
        if mod not in ("ascendente", "descendente", "completa"):
            mod = "completa"
        niveles_raw = datos.get("niveles")
        niveles: list[int] = []
        if isinstance(niveles_raw, str):
            for parte in niveles_raw.replace(";", ",").split(","):
                parte_limpia = parte.strip()
                if parte_limpia.isdigit() and int(parte_limpia) > 0:
                    niveles.append(int(parte_limpia))
        elif isinstance(niveles_raw, (list, tuple)):
            for val in niveles_raw:
                try:
                    n = int(val)
                    if n > 0:
                        niveles.append(n)
                except (TypeError, ValueError):
                    continue
        if not niveles:
            niveles = generar_niveles_piramide(mod, 2, 10, 2)
        descanso_niv = _entero_positivo(
            datos.get("descanso_entre_niveles_seg"), 45, minimo=0
        )
        return {
            "modalidad_piramide": mod,
            "niveles": niveles,
            "descanso_entre_niveles_seg": descanso_niv,
        }

    if tipo == "circuito":
        rondas = _entero_positivo(datos.get("rondas"), 3)
        desc_ej = _entero_positivo(
            datos.get("descanso_entre_ejercicios_seg"), 0, minimo=0
        )
        desc_ronda = _entero_positivo(
            datos.get("descanso_entre_rondas_seg"), 90, minimo=0
        )
        return {
            "rondas": rondas,
            "descanso_entre_ejercicios_seg": desc_ej,
            "descanso_entre_rondas_seg": desc_ronda,
        }

    return {}


def _parsear_config_bloque(tipo_bloque: str | None, config_raw) -> dict:
    return construir_config_bloque(tipo_bloque, config_raw)


def _inferir_tipo_objetivo_texto(repeticiones: str | None) -> str:
    txt = str(repeticiones or "").upper()
    if "SEG" in txt or "MIN" in txt:
        return "tiempo"
    return "reps"


def _crear_tabla_usuario(cursor):
    cursor.execute(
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
            objetivo TEXT DEFAULT 'Mantenimiento',
            rutinas_inicializadas INTEGER DEFAULT 0,
            modalidad TEXT DEFAULT 'Gimnasio',
            alarma_sonido TEXT DEFAULT 'campana.wav',
            alarma_volumen REAL DEFAULT 0.8,
            gemini_api_key TEXT DEFAULT ''
        )
        """
    )


def _crear_tabla_rutinas(cursor):
    cursor.execute(
        """
        CREATE TABLE rutinas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER,
            dia_semana TEXT NOT NULL,
            grupo_muscular TEXT NOT NULL,
            ejercicio TEXT NOT NULL,
            series TEXT NOT NULL,
            repeticiones TEXT NOT NULL,
            descanso TEXT NOT NULL,
            nivel TEXT NOT NULL,
            modalidad TEXT DEFAULT 'Gimnasio',
            bloque_id INTEGER DEFAULT NULL,
            orden INTEGER DEFAULT 0,
            descanso_ejercicio TEXT DEFAULT '60 SEG',
            tipo_bloque TEXT DEFAULT 'estandar',
            bloque_nombre TEXT DEFAULT '',
            bloque_config TEXT DEFAULT '{}',
            tipo_objetivo TEXT DEFAULT 'reps',
            FOREIGN KEY (usuario_id) REFERENCES usuario(id)
        )
        """
    )


def _crear_tabla_logros(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS logros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            ejercicio TEXT NOT NULL,
            categoria TEXT NOT NULL,
            peso REAL,
            repeticiones INTEGER,
            tiempo TEXT,
            fecha TEXT NOT NULL,
            descripcion TEXT,
            FOREIGN KEY (usuario_id) REFERENCES usuario(id)
        )
        """
    )


def _crear_tabla_sesiones(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sesiones_entrenamiento (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            fecha TEXT NOT NULL,
            dia_semana TEXT NOT NULL,
            grupo_muscular TEXT NOT NULL,
            ejercicios_completados INTEGER NOT NULL,
            series_totales INTEGER NOT NULL,
            duracion_minutos INTEGER DEFAULT 0,
            rpe INTEGER,
            notas TEXT DEFAULT '',
            modalidad TEXT DEFAULT 'Gimnasio',
            distancia_km REAL DEFAULT NULL,
            FOREIGN KEY (usuario_id) REFERENCES usuario (id)
        )
        """
    )


def _migrar_usuario(cursor, columnas):
    cursor.execute("ALTER TABLE usuario RENAME TO usuario_anterior")
    _crear_tabla_usuario(cursor)

    columnas_obligatorias_para_migrar = {
        "nombre",
        "correo",
        "password",
        "edad",
        "nivel_experiencia",
        "proximo_pago",
    }
    if columnas_obligatorias_para_migrar.issubset(columnas):
        dias_racha = "dias_racha" if "dias_racha" in columnas else "0"
        sesion_activa = "sesion_activa" if "sesion_activa" in columnas else "0"
        peso = "peso" if "peso" in columnas else "0.0"
        altura = "altura" if "altura" in columnas else "0.0"
        objetivo = "objetivo" if "objetivo" in columnas else "'Mantenimiento'"
        rutinas_init = (
            "rutinas_inicializadas" if "rutinas_inicializadas" in columnas else "0"
        )
        modalidad = "modalidad" if "modalidad" in columnas else f"'{MODALIDAD_DEFECTO}'"
        alarma_sonido = (
            "alarma_sonido" if "alarma_sonido" in columnas else f"'{SONIDO_ALARMA_DEFECTO}'"
        )
        alarma_volumen = (
            "alarma_volumen" if "alarma_volumen" in columnas else str(VOLUMEN_ALARMA_DEFECTO)
        )
        gemini_api_key = "gemini_api_key" if "gemini_api_key" in columnas else "''"
        cursor.execute(
            f"""
            INSERT INTO usuario (
                id, nombre, correo, password, edad, nivel_experiencia,
                proximo_pago, dias_racha, sesion_activa, peso, altura, objetivo,
                rutinas_inicializadas, modalidad, alarma_sonido, alarma_volumen,
                gemini_api_key
            )
            SELECT id, nombre, correo, password, edad, nivel_experiencia,
                   proximo_pago, COALESCE({dias_racha}, 0),
                   COALESCE({sesion_activa}, 0), COALESCE({peso}, 0.0),
                   COALESCE({altura}, 0.0), COALESCE({objetivo}, 'Mantenimiento'),
                   COALESCE({rutinas_init}, 0),
                   COALESCE(NULLIF(TRIM({modalidad}), ''), '{MODALIDAD_DEFECTO}'),
                   COALESCE(NULLIF(TRIM({alarma_sonido}), ''), '{SONIDO_ALARMA_DEFECTO}'),
                   COALESCE({alarma_volumen}, {VOLUMEN_ALARMA_DEFECTO}),
                   COALESCE({gemini_api_key}, '')
            FROM usuario_anterior
            WHERE nombre IS NOT NULL
              AND correo IS NOT NULL
              AND password IS NOT NULL
              AND edad IS NOT NULL
              AND nivel_experiencia IN (?, ?, ?)
              AND proximo_pago IS NOT NULL
            """,
            NIVELES_EXPERIENCIA,
        )
    cursor.execute("DROP TABLE usuario_anterior")


def _migrar_rutinas(cursor, columnas):
    cursor.execute("ALTER TABLE rutinas RENAME TO rutinas_anterior")
    _crear_tabla_rutinas(cursor)

    columnas_rutina = {
        "id",
        "dia_semana",
        "grupo_muscular",
        "ejercicio",
        "series",
        "repeticiones",
        "descanso",
    }
    if columnas_rutina.issubset(columnas):
        usuario_id = "usuario_id" if "usuario_id" in columnas else "NULL"
        nivel = "nivel" if "nivel" in columnas else "'Intermedio'"
        modalidad = "modalidad" if "modalidad" in columnas else f"'{MODALIDAD_DEFECTO}'"
        bloque_id = "bloque_id" if "bloque_id" in columnas else "NULL"
        orden = "orden" if "orden" in columnas else "id"
        descanso_ej = (
            "descanso_ejercicio"
            if "descanso_ejercicio" in columnas
            else f"'{DESCANSO_EJERCICIO_DEFECTO}'"
        )
        tipo_bloque_col = (
            "tipo_bloque" if "tipo_bloque" in columnas else "'estandar'"
        )
        bloque_nombre_col = (
            "bloque_nombre" if "bloque_nombre" in columnas else "''"
        )
        bloque_config_col = (
            "bloque_config" if "bloque_config" in columnas else "'{}'"
        )
        tipo_objetivo_col = (
            "tipo_objetivo" if "tipo_objetivo" in columnas else "'reps'"
        )
        cursor.execute(
            f"""
            INSERT INTO rutinas (
                id, usuario_id, dia_semana, grupo_muscular, ejercicio, series,
                repeticiones, descanso, nivel, modalidad, bloque_id, orden,
                descanso_ejercicio, tipo_bloque, bloque_nombre, bloque_config,
                tipo_objetivo
            )
            SELECT id, {usuario_id}, dia_semana, grupo_muscular, ejercicio, series,
                   repeticiones, descanso, {nivel},
                   COALESCE(NULLIF(TRIM({modalidad}), ''), '{MODALIDAD_DEFECTO}'),
                   {bloque_id},
                   COALESCE({orden}, id),
                   COALESCE(NULLIF(TRIM({descanso_ej}), ''), '{DESCANSO_EJERCICIO_DEFECTO}'),
                   COALESCE(NULLIF(TRIM({tipo_bloque_col}), ''), 'estandar'),
                   COALESCE({bloque_nombre_col}, ''),
                   COALESCE(NULLIF(TRIM({bloque_config_col}), ''), '{{}}'),
                   COALESCE(NULLIF(TRIM({tipo_objetivo_col}), ''), 'reps')
            FROM rutinas_anterior
            WHERE dia_semana IS NOT NULL
              AND grupo_muscular IS NOT NULL
              AND ejercicio IS NOT NULL
              AND series IS NOT NULL
              AND repeticiones IS NOT NULL
              AND descanso IS NOT NULL
            """
        )
    cursor.execute("DROP TABLE rutinas_anterior")


def _rutinas_iniciales_por_modalidad():
    gimnasio = _rutinas_iniciales()

    calistenia = {
        "Principiante": [
            ("Principiante", "Lunes", "EMPUJE BÁSICO", "FLEXIONES INCLINADAS EN BANCO", "3", "10-12", "90 SEG", None, 1, "60 SEG"),
            ("Principiante", "Lunes", "EMPUJE BÁSICO", "FLEXIONES CON RODILLAS", "3", "8-12", "90 SEG", None, 2, "60 SEG"),
            ("Principiante", "Lunes", "EMPUJE BÁSICO", "PLANCHA ISOMÉTRICA", "3", "30 SEG", "60 SEG", None, 3, "60 SEG"),
            ("Principiante", "Martes", "TIRÓN Y CORE", "REMO AUSTRALIANO EN BARRA BAJA", "3", "10-12", "90 SEG", None, 1, "60 SEG"),
            ("Principiante", "Martes", "TIRÓN Y CORE", "COLGADO PASIVO EN BARRA (DEAD HANG)", "3", "30 SEG", "60 SEG", None, 2, "60 SEG"),
            ("Principiante", "Martes", "TIRÓN Y CORE", "SUPERMAN HOLD", "3", "30 SEG", "60 SEG", None, 3, "60 SEG"),
            ("Principiante", "Miércoles", "PIERNA LIBRE", "SENTADILLA CON PESO CORPORAL", "3", "15", "90 SEG", None, 1, "60 SEG"),
            ("Principiante", "Miércoles", "PIERNA LIBRE", "ZANCADAS ALTERNAS", "3", "10 C/P", "90 SEG", None, 2, "60 SEG"),
            ("Principiante", "Miércoles", "PIERNA LIBRE", "PUENTE DE GLÚTEO EN SUELO", "3", "15", "60 SEG", None, 3, "60 SEG"),
            ("Principiante", "Jueves", "EMPUJE Y ESTABILIDAD", "FLEXIONES ESTRICTAS", "3", "8-10", "90 SEG", None, 1, "60 SEG"),
            ("Principiante", "Jueves", "EMPUJE Y ESTABILIDAD", "FONDOS EN BANCO", "3", "10-12", "90 SEG", None, 2, "60 SEG"),
            ("Principiante", "Jueves", "EMPUJE Y ESTABILIDAD", "ELEVACIONES DE RODILLAS COLGADO", "3", "8-10", "60 SEG", None, 3, "60 SEG"),
            ("Principiante", "Viernes", "CIRCUITO FULL BODY", "FLEXIONES INCLINADAS", "3", "10", "90 SEG", 1, 1, "15 SEG"),
            ("Principiante", "Viernes", "CIRCUITO FULL BODY", "REMO AUSTRALIANO", "3", "10", "90 SEG", 1, 2, "15 SEG"),
            ("Principiante", "Viernes", "CIRCUITO FULL BODY", "SENTADILLAS LIBRES", "3", "15", "90 SEG", 1, 3, "60 SEG"),
            ("Principiante", "Sábado", "MOVILIDAD Y HOLLOW", "HOLLOW BODY HOLD", "3", "25 SEG", "60 SEG", None, 1, "45 SEG"),
            ("Principiante", "Sábado", "MOVILIDAD Y HOLLOW", "MOVILIDAD ARTICULAR GENERAL", "1", "15 MIN", "---", None, 2, "30 SEG"),
        ],
        "Intermedio": [
            ("Intermedio", "Lunes", "EMPUJE Y FONDOS", "FONDOS EN PARALELAS", "4", "8-12", "2 MIN", None, 1, "60 SEG"),
            ("Intermedio", "Lunes", "EMPUJE Y FONDOS", "PIKE PUSH-UPS", "3", "8-10", "90 SEG", None, 2, "60 SEG"),
            ("Intermedio", "Lunes", "EMPUJE Y FONDOS", "FLEXIONES DIAMANTE", "3", "10-12", "90 SEG", None, 3, "60 SEG"),
            ("Intermedio", "Martes", "TIRÓN EN BARRA", "DOMINADAS PRONAS", "4", "6-10", "2 MIN", None, 1, "60 SEG"),
            ("Intermedio", "Martes", "TIRÓN EN BARRA", "REMO AUSTRALIANO PIES ELEVADOS", "3", "10-12", "90 SEG", None, 2, "60 SEG"),
            ("Intermedio", "Martes", "TIRÓN EN BARRA", "L-SIT EN PARALELAS", "3", "25 SEG", "90 SEG", None, 3, "60 SEG"),
            ("Intermedio", "Miércoles", "PIERNA EXPLOSIVA", "SENTADILLA BÚLGARA", "3", "10 C/P", "90 SEG", None, 1, "60 SEG"),
            ("Intermedio", "Miércoles", "PIERNA EXPLOSIVA", "PISTOL SQUAT ASISTIDA", "3", "6-8 C/P", "2 MIN", None, 2, "60 SEG"),
            ("Intermedio", "Miércoles", "PIERNA EXPLOSIVA", "GEMELOS A UNA PIERNA", "3", "15 C/P", "60 SEG", None, 3, "45 SEG"),
            ("Intermedio", "Jueves", "CIRCUITO CALISTENIA", "BAR DIPS", "4", "10", "2 MIN", 1, 1, "15 SEG"),
            ("Intermedio", "Jueves", "CIRCUITO CALISTENIA", "PULL UPS", "4", "10", "2 MIN", 1, 2, "15 SEG"),
            ("Intermedio", "Jueves", "CIRCUITO CALISTENIA", "SENTADILLAS LIBRES", "4", "40", "2 MIN", 1, 3, "60 SEG"),
            ("Intermedio", "Viernes", "ESTÁTICOS Y CORE", "FROG STAND", "4", "30 SEG", "90 SEG", None, 1, "60 SEG"),
            ("Intermedio", "Viernes", "ESTÁTICOS Y CORE", "HANDSTAND EN PARED", "3", "40 SEG", "2 MIN", None, 2, "60 SEG"),
            ("Intermedio", "Viernes", "ESTÁTICOS Y CORE", "TOES TO BAR", "3", "8-10", "90 SEG", None, 3, "60 SEG"),
            ("Intermedio", "Sábado", "ACONDICIONAMIENTO CORE", "PLANCHA RKC", "3", "40 SEG", "60 SEG", None, 1, "45 SEG"),
            ("Intermedio", "Sábado", "ACONDICIONAMIENTO CORE", "SKIN THE CAT", "3", "5", "90 SEG", None, 2, "60 SEG"),
        ],
        "Avanzado": [
            ("Avanzado", "Lunes", "MUSCLE-UP Y FUERZA", "MUSCLE-UP EN BARRA", "4", "4-6", "3 MIN", None, 1, "90 SEG"),
            ("Avanzado", "Lunes", "MUSCLE-UP Y FUERZA", "HANDSTAND PUSH-UPS EN PARED", "4", "6-8", "2 MIN", None, 2, "60 SEG"),
            ("Avanzado", "Lunes", "MUSCLE-UP Y FUERZA", "FONDOS LASTRADOS", "4", "8-10", "2 MIN", None, 3, "60 SEG"),
            ("Avanzado", "Martes", "ESTÁTICOS DE TIRÓN", "FRONT LEVER HOLD (TUCK / STRADDLE)", "4", "20 SEG", "2 MIN", None, 1, "90 SEG"),
            ("Avanzado", "Martes", "ESTÁTICOS DE TIRÓN", "DOMINADAS EXPLOSIVAS AL PECHO", "4", "8", "2 MIN", None, 2, "60 SEG"),
            ("Avanzado", "Martes", "ESTÁTICOS DE TIRÓN", "REMO EN TUCK FRONT LEVER", "3", "6-8", "2 MIN", None, 3, "60 SEG"),
            ("Avanzado", "Miércoles", "PIERNA AVANZADA", "PISTOL SQUATS LIBRES", "4", "8 C/P", "2 MIN", None, 1, "60 SEG"),
            ("Avanzado", "Miércoles", "PIERNA AVANZADA", "NORDIC HAMSTRING CURL", "4", "6-8", "2 MIN", None, 2, "60 SEG"),
            ("Avanzado", "Miércoles", "PIERNA AVANZADA", "DRAGON FLAG COMPLETA", "3", "6", "90 SEG", None, 3, "60 SEG"),
            ("Avanzado", "Jueves", "CIRCUITO RESISTENCIA PRO", "MUSCLE-UPS", "4", "5", "3 MIN", 1, 1, "20 SEG"),
            ("Avanzado", "Jueves", "CIRCUITO RESISTENCIA PRO", "FONDOS EN BARRA", "4", "15", "3 MIN", 1, 2, "20 SEG"),
            ("Avanzado", "Jueves", "CIRCUITO RESISTENCIA PRO", "DOMINADAS ESTRICTAS", "4", "12", "3 MIN", 1, 3, "60 SEG"),
            ("Avanzado", "Viernes", "PLANCHE Y EMPUJE", "TUCK PLANCHE HOLD", "4", "20 SEG", "2 MIN", None, 1, "90 SEG"),
            ("Avanzado", "Viernes", "PLANCHE Y EMPUJE", "PSEUDO PLANCHE PUSH-UPS", "4", "8-10", "2 MIN", None, 2, "60 SEG"),
            ("Avanzado", "Viernes", "PLANCHE Y EMPUJE", "V-SIT HOLD", "3", "20 SEG", "90 SEG", None, 3, "60 SEG"),
            ("Avanzado", "Sábado", "SKILLS Y FLOW", "HUMAN FLAG PROGRESIONES", "3", "15 SEG", "2 MIN", None, 1, "60 SEG"),
            ("Avanzado", "Sábado", "SKILLS Y FLOW", "HANDSTAND LIBRE (PRÁCTICA)", "4", "30 SEG", "90 SEG", None, 2, "60 SEG"),
        ],
    }

    running = {
        "Principiante": [
            ("Principiante", "Lunes", "RODAJE SUAVE + CAMINATA", "CALENTAMIENTO CAMINATA RÁPIDA", "1", "5 MIN", "---", None, 1, "30 SEG"),
            ("Principiante", "Lunes", "RODAJE SUAVE + CAMINATA", "TROTE SUAVE ZONA 2", "1", "20 MIN", "---", None, 2, "60 SEG"),
            ("Principiante", "Martes", "TÉCNICA DE CARRERA", "SKIPPING BAJO", "3", "30 SEG", "60 SEG", None, 1, "45 SEG"),
            ("Principiante", "Martes", "TÉCNICA DE CARRERA", "TALONES AL GLÚTEO", "3", "30 SEG", "60 SEG", None, 2, "45 SEG"),
            ("Principiante", "Martes", "TÉCNICA DE CARRERA", "PROGRESIVOS SUAVES", "3", "60 M", "90 SEG", None, 3, "60 SEG"),
            ("Principiante", "Miércoles", "INTERVALOS INICIACIÓN (CACO)", "BLOQUE TROTE SUAVE", "6", "2 MIN", "90 SEG", None, 1, "60 SEG"),
            ("Principiante", "Jueves", "FUERZA PREVENTIVA", "SENTADILLA LIBRE", "3", "12", "60 SEG", 1, 1, "15 SEG"),
            ("Principiante", "Jueves", "FUERZA PREVENTIVA", "ZANCADAS ALTERNAS", "3", "10 C/P", "60 SEG", 1, 2, "15 SEG"),
            ("Principiante", "Jueves", "FUERZA PREVENTIVA", "ELEVACIÓN DE TALONES", "3", "15", "60 SEG", 1, 3, "60 SEG"),
            ("Principiante", "Viernes", "RODAJE AERÓBICO", "CARRERA CONTINUA SUAVE", "1", "25 MIN", "---", None, 1, "60 SEG"),
            ("Principiante", "Sábado", "FONDO SUAVE", "RODAJE CONTINUO", "1", "3.5 KM", "---", None, 1, "60 SEG"),
        ],
        "Intermedio": [
            ("Intermedio", "Lunes", "RODAJE AERÓBICO", "CARRERA CONTINUA ZONA 2", "1", "35 MIN", "---", None, 1, "60 SEG"),
            ("Intermedio", "Martes", "SERIES EN PISTA", "CALENTAMIENTO TROTE", "1", "10 MIN", "2 MIN", None, 1, "60 SEG"),
            ("Intermedio", "Martes", "SERIES EN PISTA", "SERIES 400M RITMO 5K", "6", "400 M", "90 SEG", None, 2, "60 SEG"),
            ("Intermedio", "Martes", "SERIES EN PISTA", "ENFRIAMIENTO SUAVE", "1", "10 MIN", "---", None, 3, "30 SEG"),
            ("Intermedio", "Miércoles", "FARTLEK", "CAMBIOS DE RITMO 2 MIN RÁPIDO / 1 SUAVE", "8", "3 MIN", "60 SEG", None, 1, "60 SEG"),
            ("Intermedio", "Jueves", "FUERZA PARA CORREDORES", "SENTADILLA BÚLGARA", "3", "10 C/P", "90 SEG", 1, 1, "15 SEG"),
            ("Intermedio", "Jueves", "FUERZA PARA CORREDORES", "PUENTE DE GLÚTEO UNILATERAL", "3", "12 C/P", "90 SEG", 1, 2, "15 SEG"),
            ("Intermedio", "Jueves", "FUERZA PARA CORREDORES", "PLANCHA LATERAL", "3", "30 SEG", "90 SEG", 1, 3, "60 SEG"),
            ("Intermedio", "Viernes", "TEMPO RUN", "RITMO UMBRAL SOSTENIDO", "1", "25 MIN", "---", None, 1, "60 SEG"),
            ("Intermedio", "Sábado", "TIRADA LARGA", "FONDO PROGRESIVO", "1", "10 KM", "---", None, 1, "60 SEG"),
        ],
        "Avanzado": [
            ("Avanzado", "Lunes", "RODAJE REGENERATIVO", "CARRERA SUAVE Z1-Z2", "1", "40 MIN", "---", None, 1, "60 SEG"),
            ("Avanzado", "Martes", "INTERVALOS VO2MAX", "CALENTAMIENTO + PROGRESIVOS", "1", "12 MIN", "2 MIN", None, 1, "60 SEG"),
            ("Avanzado", "Martes", "INTERVALOS VO2MAX", "SERIES 1000M", "5", "1 KM", "2 MIN", None, 2, "60 SEG"),
            ("Avanzado", "Martes", "INTERVALOS VO2MAX", "VUELTA A LA CALMA", "1", "10 MIN", "---", None, 3, "30 SEG"),
            ("Avanzado", "Miércoles", "CUESTAS Y POTENCIA", "CUESTAS EXPLOSIVAS", "8", "200 M", "90 SEG", None, 1, "60 SEG"),
            ("Avanzado", "Jueves", "POTENCIA Y CORE RUNNER", "SENTADILLA CON SALTO", "3", "8", "90 SEG", 1, 1, "15 SEG"),
            ("Avanzado", "Jueves", "POTENCIA Y CORE RUNNER", "ZANCADA PLIOMÉTRICA", "3", "10 C/P", "90 SEG", 1, 2, "15 SEG"),
            ("Avanzado", "Jueves", "POTENCIA Y CORE RUNNER", "PLANCHA DINÁMICA", "3", "45 SEG", "90 SEG", 1, 3, "60 SEG"),
            ("Avanzado", "Viernes", "RITMO COMPETICIÓN", "BLOQUE UMBRAL ANAERÓBICO", "1", "35 MIN", "---", None, 1, "60 SEG"),
            ("Avanzado", "Sábado", "FONDO LARGO", "TIRADA LARGA", "1", "18 KM", "---", None, 1, "60 SEG"),
        ],
    }

    gimnasio_formateado = {}
    for nivel, filas in gimnasio.items():
        conteo_por_dia = {}
        lista_nivel = []
        for row in filas:
            niv, dia, grupo, ej, ser, rep, desc = row
            conteo_por_dia[dia] = conteo_por_dia.get(dia, 0) + 1
            lista_nivel.append(
                (niv, dia, grupo, ej, ser, rep, desc, None, conteo_por_dia[dia], DESCANSO_EJERCICIO_DEFECTO)
            )
        gimnasio_formateado[nivel] = lista_nivel

    return {
        "Gimnasio": gimnasio_formateado,
        "Calistenia": calistenia,
        "Running": running,
    }


def _rutinas_iniciales():
    intermedio = [
        ("Intermedio", "Lunes", "PULL DAY", "REMO EN T CON APOYO", "4", "10-12", "3 MIN"),
        ("Intermedio", "Lunes", "PULL DAY", "JALÓN AL PECHO CON AGARRE NEUTRO", "4", "8-10", "3 MIN"),
        ("Intermedio", "Lunes", "PULL DAY", "PULL OVER CON CUERDA ALTA", "3", "8-10", "2 MIN"),
        ("Intermedio", "Lunes", "PULL DAY", "CURL EN MÁQUINA PREDICADOR", "4", "8-10", "2 MIN"),
        ("Intermedio", "Lunes", "PULL DAY", "CURL MARTILLO", "3", "8-10", "2 MIN"),
        ("Intermedio", "Martes", "LEG DAY", "BOX JUMP (Calentamiento)", "3", "10", "90 SEG"),
        ("Intermedio", "Martes", "LEG DAY", "SENTADILLA HACK", "3", "8-10", "3 MIN"),
        ("Intermedio", "Martes", "LEG DAY", "BÚLGARAS (Cada pierna)", "3", "8-10", "2 MIN"),
        ("Intermedio", "Martes", "LEG DAY", "EXTENSIÓN DE CUÁDRICEPS", "3", "12-15", "2 MIN"),
        ("Intermedio", "Martes", "LEG DAY", "ADUCTORES", "3", "10-12", "2 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "PRESS DE BANCA HORIZONTAL", "3", "8-10", "3 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "PRESS INCLINADO", "3", "8-10", "3 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "CRUCE DE POLEAS", "3", "8-10", "2 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "PRESS MILITAR SENTADO", "3", "8-10", "3 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "LATERALES", "3", "12-15", "2 MIN"),
        ("Intermedio", "Miércoles", "PUSH DAY", "EXTENSIONES EN POLEA (BISERIE)", "3", "8-10 C/U", "2 MIN"),
        ("Intermedio", "Jueves", "LEG DAY (Glúteo)", "PESO MUERTO RUMANO", "3", "10-12", "3 MIN"),
        ("Intermedio", "Jueves", "LEG DAY (Glúteo)", "HIP THRUST", "3", "8-10", "3 MIN"),
        ("Intermedio", "Jueves", "LEG DAY (Glúteo)", "CURL FEMORAL SENTADO", "4", "10-12", "2 MIN"),
        ("Intermedio", "Jueves", "LEG DAY (Glúteo)", "ELEVACIÓN DE PANTORRILLA PARADO", "4", "12-15", "90 SEG"),
        ("Intermedio", "Jueves", "LEG DAY (Glúteo)", "ELEVACIÓN DE PANTORRILLAS SENTADO", "3", "12-15", "90 SEG"),
        ("Intermedio", "Viernes", "UPPER & CORE", "DOMINADAS ASISTIDAS", "3", "10-12", "2 MIN"),
        ("Intermedio", "Viernes", "UPPER & CORE", "FONDOS EN PARALELAS", "3", "10-12", "2 MIN"),
        ("Intermedio", "Viernes", "UPPER & CORE", "PLANCHA ISOMÉTRICA", "3", "45 SEG", "1 MIN"),
        ("Intermedio", "Sábado", "CARDIO Y RECUPERACIÓN", "CAMINADORA INCLINADA", "1", "30 MIN", "---"),
        ("Intermedio", "Sábado", "CARDIO Y RECUPERACIÓN", "ESTIRAMIENTOS Y MOVILIDAD", "1", "15 MIN", "---"),
    ]
    principiante = [
        ("Principiante", "Lunes", "ADAPTACIÓN DE TREN SUPERIOR", "PRESS DE PECHO EN MÁQUINA", "3", "12-15", "90 SEG"),
        ("Principiante", "Lunes", "ADAPTACIÓN DE TREN SUPERIOR", "JALÓN AL PECHO EN POLEA", "3", "12-15", "90 SEG"),
        ("Principiante", "Lunes", "ADAPTACIÓN DE TREN SUPERIOR", "REMO SENTADO EN MÁQUINA", "2", "12-15", "2 MIN"),
        ("Principiante", "Martes", "PIERNA GUIADA", "PRENSA DE PIERNA", "3", "12-15", "2 MIN"),
        ("Principiante", "Martes", "PIERNA GUIADA", "EXTENSIÓN DE CUÁDRICEPS EN MÁQUINA", "2", "12-15", "90 SEG"),
        ("Principiante", "Martes", "PIERNA GUIADA", "CURL FEMORAL SENTADO", "2", "12-15", "90 SEG"),
        ("Principiante", "Miércoles", "MOVILIDAD Y CARDIO", "CAMINADORA A RITMO CÓMODO", "1", "20 MIN", "---"),
        ("Principiante", "Miércoles", "MOVILIDAD Y CARDIO", "MOVILIDAD DE CADERA Y HOMBROS", "2", "12-15", "90 SEG"),
        ("Principiante", "Jueves", "FUERZA BÁSICA", "SENTADILLA A BANCO", "3", "12-15", "2 MIN"),
        ("Principiante", "Jueves", "FUERZA BÁSICA", "PRESS DE HOMBRO EN MÁQUINA", "2", "12-15", "90 SEG"),
        ("Principiante", "Jueves", "FUERZA BÁSICA", "PUENTE DE GLÚTEO", "3", "12-15", "90 SEG"),
        ("Principiante", "Viernes", "CUERPO COMPLETO GUIADO", "PRESS DE PECHO EN MÁQUINA", "2", "12-15", "90 SEG"),
        ("Principiante", "Viernes", "CUERPO COMPLETO GUIADO", "JALÓN AL PECHO EN POLEA", "2", "12-15", "90 SEG"),
        ("Principiante", "Viernes", "CUERPO COMPLETO GUIADO", "PRENSA DE PIERNA", "2", "12-15", "2 MIN"),
        ("Principiante", "Sábado", "CARDIO Y RECUPERACIÓN", "BICICLETA ESTÁTICA SUAVE", "1", "20 MIN", "---"),
        ("Principiante", "Sábado", "CARDIO Y RECUPERACIÓN", "ESTIRAMIENTOS GUIADOS", "2", "12-15", "90 SEG"),
    ]
    avanzado = [
        ("Avanzado", "Lunes", "PULL PESADO + BISERIE", "PESO MUERTO CONVENCIONAL", "5", "6-8", "3 MIN"),
        ("Avanzado", "Lunes", "PULL PESADO + BISERIE", "REMO CON BARRA", "4", "6-8", "2 MIN"),
        ("Avanzado", "Lunes", "PULL PESADO + BISERIE", "BISERIE: DOMINADAS + CURL CON BARRA", "4", "8-10", "2 MIN"),
        ("Avanzado", "Martes", "PIERNA PESADA", "SENTADILLA CON BARRA", "5", "6-8", "3 MIN"),
        ("Avanzado", "Martes", "PIERNA PESADA", "PESO MUERTO RUMANO CON BARRA", "4", "6-8", "3 MIN"),
        ("Avanzado", "Martes", "PIERNA PESADA", "BISERIE: PRENSA + EXTENSIÓN DE CUÁDRICEPS", "4", "8-10", "2 MIN"),
        ("Avanzado", "Miércoles", "PUSH PESADO + BISERIE", "PRESS DE BANCA CON BARRA", "5", "6-8", "3 MIN"),
        ("Avanzado", "Miércoles", "PUSH PESADO + BISERIE", "PRESS MILITAR DE PIE", "4", "6-8", "3 MIN"),
        ("Avanzado", "Miércoles", "PUSH PESADO + BISERIE", "BISERIE: PRESS CERRADO + FONDOS", "4", "8-10", "2 MIN"),
        ("Avanzado", "Jueves", "CADENA POSTERIOR PESADA", "HIP THRUST CON BARRA", "5", "6-8", "3 MIN"),
        ("Avanzado", "Jueves", "CADENA POSTERIOR PESADA", "PESO MUERTO RUMANO", "4", "6-8", "3 MIN"),
        ("Avanzado", "Jueves", "CADENA POSTERIOR PESADA", "BISERIE: CURL FEMORAL + ZANCADAS", "4", "8-10", "2 MIN"),
        ("Avanzado", "Viernes", "TORSO DE ALTA INTENSIDAD", "PRESS INCLINADO CON MANCUERNAS", "4", "6-8", "2 MIN"),
        ("Avanzado", "Viernes", "TORSO DE ALTA INTENSIDAD", "REMO CON MANCUERNA PESADA", "4", "6-8", "2 MIN"),
        ("Avanzado", "Viernes", "TORSO DE ALTA INTENSIDAD", "BISERIE: ELEVACIONES LATERALES + FACE PULL", "4", "8-10", "90 SEG"),
        ("Avanzado", "Sábado", "ACONDICIONAMIENTO INTENSO", "EMPUJE DE TRINEO PESADO", "4", "6-8", "2 MIN"),
        ("Avanzado", "Sábado", "ACONDICIONAMIENTO INTENSO", "SENTADILLA FRONTAL CON BARRA", "4", "6-8", "3 MIN"),
        ("Avanzado", "Sábado", "ACONDICIONAMIENTO INTENSO", "BISERIE: FARMER WALK + ABDOMINALES CON CARGA", "4", "8-10", "2 MIN"),
    ]
    return {
        nivel: ejercicios
        for nivel, ejercicios in (
            ("Principiante", principiante),
            ("Intermedio", intermedio),
            ("Avanzado", avanzado),
        )
    }


def inicializar_bd():
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("BEGIN")

        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'usuario'"
        )
        columnas_usuario = (
            {fila[1] for fila in cursor.execute("PRAGMA table_info(usuario)")}
            if cursor.fetchone()
            else set()
        )
        esperadas_usuario = {
            "id",
            "nombre",
            "correo",
            "password",
            "edad",
            "nivel_experiencia",
            "proximo_pago",
            "dias_racha",
            "sesion_activa",
            "peso",
            "altura",
            "objetivo",
            "rutinas_inicializadas",
            "modalidad",
            "alarma_sonido",
            "alarma_volumen",
            "gemini_api_key",
        }
        columnas_base_usuario = {
            "id",
            "nombre",
            "correo",
            "password",
            "edad",
            "nivel_experiencia",
            "proximo_pago",
            "dias_racha",
            "sesion_activa",
            "peso",
            "altura",
            "objetivo",
        }
        if not columnas_usuario:
            _crear_tabla_usuario(cursor)
        elif columnas_base_usuario.issubset(columnas_usuario):
            columnas_aditivas_usuario = (
                ("rutinas_inicializadas", "INTEGER DEFAULT 0"),
                ("modalidad", f"TEXT DEFAULT '{MODALIDAD_DEFECTO}'"),
                ("alarma_sonido", f"TEXT DEFAULT '{SONIDO_ALARMA_DEFECTO}'"),
                ("alarma_volumen", f"REAL DEFAULT {VOLUMEN_ALARMA_DEFECTO}"),
                ("gemini_api_key", "TEXT DEFAULT ''"),
            )
            for nombre_col, definicion in columnas_aditivas_usuario:
                if nombre_col not in columnas_usuario:
                    cursor.execute(
                        f"ALTER TABLE usuario ADD COLUMN {nombre_col} {definicion}"
                    )
                    columnas_usuario.add(nombre_col)
            cursor.execute(
                "UPDATE usuario SET modalidad = ? WHERE modalidad IS NULL OR TRIM(modalidad) = ''",
                (MODALIDAD_DEFECTO,),
            )
            cursor.execute(
                "UPDATE usuario SET alarma_sonido = ? WHERE alarma_sonido IS NULL OR TRIM(alarma_sonido) = ''",
                (SONIDO_ALARMA_DEFECTO,),
            )
            cursor.execute(
                "UPDATE usuario SET alarma_volumen = ? WHERE alarma_volumen IS NULL",
                (VOLUMEN_ALARMA_DEFECTO,),
            )
            cursor.execute(
                "UPDATE usuario SET gemini_api_key = '' WHERE gemini_api_key IS NULL"
            )
            if not esperadas_usuario.issubset(columnas_usuario):
                _migrar_usuario(cursor, columnas_usuario)
        else:
            _migrar_usuario(cursor, columnas_usuario)

        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'rutinas'"
        )
        columnas_rutinas = (
            {fila[1] for fila in cursor.execute("PRAGMA table_info(rutinas)")}
            if cursor.fetchone()
            else set()
        )
        rutinas_actualizadas_desde_pre_modalidad = bool(
            columnas_rutinas and "modalidad" not in columnas_rutinas
        )
        esperadas_rutinas = {
            "id",
            "usuario_id",
            "dia_semana",
            "grupo_muscular",
            "ejercicio",
            "series",
            "repeticiones",
            "descanso",
            "nivel",
            "modalidad",
            "bloque_id",
            "orden",
            "descanso_ejercicio",
            "tipo_bloque",
            "bloque_nombre",
            "bloque_config",
            "tipo_objetivo",
        }
        columnas_base_rutinas = {
            "id",
            "usuario_id",
            "dia_semana",
            "grupo_muscular",
            "ejercicio",
            "series",
            "repeticiones",
            "descanso",
            "nivel",
        }
        if not columnas_rutinas:
            _crear_tabla_rutinas(cursor)
        elif columnas_base_rutinas.issubset(columnas_rutinas):
            orden_recien_agregada = "orden" not in columnas_rutinas
            columnas_aditivas_rutinas = (
                ("modalidad", f"TEXT DEFAULT '{MODALIDAD_DEFECTO}'"),
                ("bloque_id", "INTEGER DEFAULT NULL"),
                ("orden", "INTEGER DEFAULT 0"),
                ("descanso_ejercicio", f"TEXT DEFAULT '{DESCANSO_EJERCICIO_DEFECTO}'"),
                ("tipo_bloque", "TEXT DEFAULT 'estandar'"),
                ("bloque_nombre", "TEXT DEFAULT ''"),
                ("bloque_config", "TEXT DEFAULT '{}'"),
                ("tipo_objetivo", "TEXT DEFAULT 'reps'"),
            )
            for nombre_col, definicion in columnas_aditivas_rutinas:
                if nombre_col not in columnas_rutinas:
                    cursor.execute(
                        f"ALTER TABLE rutinas ADD COLUMN {nombre_col} {definicion}"
                    )
                    columnas_rutinas.add(nombre_col)
            cursor.execute(
                "UPDATE rutinas SET modalidad = ? WHERE modalidad IS NULL OR TRIM(modalidad) = ''",
                (MODALIDAD_DEFECTO,),
            )
            cursor.execute(
                "UPDATE rutinas SET descanso_ejercicio = ? WHERE descanso_ejercicio IS NULL OR TRIM(descanso_ejercicio) = ''",
                (DESCANSO_EJERCICIO_DEFECTO,),
            )
            cursor.execute(
                "UPDATE rutinas SET tipo_bloque = 'estandar' WHERE tipo_bloque IS NULL OR TRIM(tipo_bloque) = ''"
            )
            cursor.execute(
                "UPDATE rutinas SET bloque_nombre = '' WHERE bloque_nombre IS NULL"
            )
            cursor.execute(
                "UPDATE rutinas SET bloque_config = '{}' WHERE bloque_config IS NULL OR TRIM(bloque_config) = ''"
            )
            cursor.execute(
                "UPDATE rutinas SET tipo_objetivo = 'reps' WHERE tipo_objetivo IS NULL OR TRIM(tipo_objetivo) = ''"
            )
            if orden_recien_agregada:
                cursor.execute(
                    "UPDATE rutinas SET orden = id WHERE orden IS NULL OR orden = 0"
                )
            else:
                cursor.execute(
                    "UPDATE rutinas SET orden = id WHERE orden IS NULL"
                )
            if not esperadas_rutinas.issubset(columnas_rutinas):
                _migrar_rutinas(cursor, columnas_rutinas)
        else:
            _migrar_rutinas(cursor, columnas_rutinas)

        _crear_tabla_logros(cursor)
        _crear_tabla_sesiones(cursor)

        columnas_sesiones = {
            fila[1]
            for fila in cursor.execute("PRAGMA table_info(sesiones_entrenamiento)")
        }
        if "duracion_minutos" not in columnas_sesiones:
            cursor.execute(
                "ALTER TABLE sesiones_entrenamiento ADD COLUMN duracion_minutos INTEGER DEFAULT 0"
            )
        if "modalidad" not in columnas_sesiones:
            cursor.execute(
                f"ALTER TABLE sesiones_entrenamiento ADD COLUMN modalidad TEXT DEFAULT '{MODALIDAD_DEFECTO}'"
            )
            cursor.execute(
                "UPDATE sesiones_entrenamiento SET modalidad = ? WHERE modalidad IS NULL OR TRIM(modalidad) = ''",
                (MODALIDAD_DEFECTO,),
            )
        if "distancia_km" not in columnas_sesiones:
            cursor.execute(
                "ALTER TABLE sesiones_entrenamiento ADD COLUMN distancia_km REAL DEFAULT NULL"
            )

        for modalidad, niveles_dict in _rutinas_iniciales_por_modalidad().items():
            for nivel, ejercicios in niveles_dict.items():
                cursor.execute(
                    """
                    SELECT COUNT(*) FROM rutinas
                    WHERE nivel = ? AND COALESCE(modalidad, ?) = ? AND usuario_id IS NULL
                    """,
                    (nivel, MODALIDAD_DEFECTO, modalidad),
                )
                if cursor.fetchone()[0] == 0:
                    cursor.executemany(
                        """
                        INSERT INTO rutinas (
                            usuario_id, nivel, dia_semana, grupo_muscular, ejercicio,
                            series, repeticiones, descanso, modalidad, bloque_id,
                            orden, descanso_ejercicio, tipo_bloque, bloque_nombre,
                            bloque_config, tipo_objetivo
                        ) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                niv,
                                dia,
                                grupo,
                                ej,
                                ser,
                                rep,
                                desc,
                                modalidad,
                                b_id,
                                ord_val,
                                desc_ej,
                                "circuito" if b_id is not None else "estandar",
                                "",
                                json.dumps(
                                    construir_config_bloque(
                                        "circuito",
                                        {"rondas": int(ser) if str(ser).isdigit() else 3},
                                    )
                                )
                                if b_id is not None
                                else "{}",
                                _inferir_tipo_objetivo_texto(rep),
                            )
                            for niv, dia, grupo, ej, ser, rep, desc, b_id, ord_val, desc_ej in ejercicios
                        ],
                    )

        if rutinas_actualizadas_desde_pre_modalidad:
            cursor.execute(
                "SELECT id FROM usuario WHERE COALESCE(rutinas_inicializadas, 0) = 1"
            )
            usuarios_existentes = [fila[0] for fila in cursor.fetchall()]
            for uid_existente in usuarios_existentes:
                _clonar_rutinas_base(
                    cursor, uid_existente, modalidades=("Calistenia", "Running")
                )

        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def agrupar_rutina_en_bloques(ejercicios: list[dict]) -> list[dict]:
    """Agrupa ejercicios de un día en bloques ordenados con su configuración."""
    bloques: list[dict] = []
    por_bloque_id: dict[str, dict] = {}
    for item in ejercicios or []:
        if not isinstance(item, dict):
            continue
        tipo = _normalizar_tipo_bloque(item.get("tipo_bloque"))
        bid = _normalizar_bloque_id(item.get("bloque_id"))
        config = item.get("bloque_config_dict")
        if not isinstance(config, dict):
            config = construir_config_bloque(tipo, item.get("bloque_config"))
        nombre = str(item.get("bloque_nombre") or "").strip()

        if bid is not None:
            clave = str(bid)
            if clave in por_bloque_id:
                por_bloque_id[clave]["ejercicios"].append(item)
                continue
            bloque = {
                "tipo_bloque": tipo if tipo != "estandar" else "circuito",
                "bloque_id": bid,
                "nombre": nombre,
                "config": config if config else construir_config_bloque("circuito", {}),
                "ejercicios": [item],
            }
            por_bloque_id[clave] = bloque
            bloques.append(bloque)
        elif tipo != "estandar":
            bloques.append(
                {
                    "tipo_bloque": tipo,
                    "bloque_id": None,
                    "nombre": nombre,
                    "config": config,
                    "ejercicios": [item],
                }
            )
        else:
            bloques.append(
                {
                    "tipo_bloque": "estandar",
                    "bloque_id": None,
                    "nombre": nombre,
                    "config": {},
                    "ejercicios": [item],
                }
            )
    return bloques


def _clonar_rutinas_base(
    cursor, usuario_id: int, modalidades: tuple[str, ...] | None = None
):
    rutinas_base_defecto = _rutinas_iniciales_por_modalidad()
    modalidades_objetivo = modalidades or MODALIDADES
    for modalidad in modalidades_objetivo:
        for nivel in NIVELES_EXPERIENCIA:
            cursor.execute(
                """
                SELECT COUNT(*) FROM rutinas
                WHERE usuario_id = ? AND nivel = ? AND COALESCE(modalidad, ?) = ?
                """,
                (usuario_id, nivel, MODALIDAD_DEFECTO, modalidad),
            )
            if cursor.fetchone()[0] > 0:
                continue

            cursor.execute(
                """
                SELECT dia_semana, grupo_muscular, ejercicio, series, repeticiones,
                       descanso, nivel, COALESCE(modalidad, ?) AS modalidad,
                       bloque_id, COALESCE(orden, 0) AS orden,
                       COALESCE(descanso_ejercicio, ?) AS descanso_ejercicio,
                       COALESCE(NULLIF(TRIM(tipo_bloque), ''), 'estandar') AS tipo_bloque,
                       COALESCE(bloque_nombre, '') AS bloque_nombre,
                       COALESCE(NULLIF(TRIM(bloque_config), ''), '{}') AS bloque_config,
                       COALESCE(NULLIF(TRIM(tipo_objetivo), ''), 'reps') AS tipo_objetivo
                FROM rutinas
                WHERE usuario_id IS NULL AND nivel = ? AND COALESCE(modalidad, ?) = ?
                ORDER BY COALESCE(orden, 0) ASC, id ASC
                """,
                (
                    MODALIDAD_DEFECTO,
                    DESCANSO_EJERCICIO_DEFECTO,
                    nivel,
                    MODALIDAD_DEFECTO,
                    modalidad,
                ),
            )
            plantillas = cursor.fetchall()
            if plantillas:
                cursor.executemany(
                    """
                    INSERT INTO rutinas (
                        usuario_id, dia_semana, grupo_muscular, ejercicio,
                        series, repeticiones, descanso, nivel, modalidad,
                        bloque_id, orden, descanso_ejercicio, tipo_bloque,
                        bloque_nombre, bloque_config, tipo_objetivo
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            usuario_id,
                            fila["dia_semana"],
                            fila["grupo_muscular"],
                            fila["ejercicio"],
                            fila["series"],
                            fila["repeticiones"],
                            fila["descanso"],
                            fila["nivel"],
                            fila["modalidad"],
                            fila["bloque_id"],
                            fila["orden"],
                            fila["descanso_ejercicio"],
                            fila["tipo_bloque"],
                            fila["bloque_nombre"],
                            fila["bloque_config"],
                            fila["tipo_objetivo"],
                        )
                        for fila in plantillas
                    ],
                )
            else:
                ejercicios_nivel = rutinas_base_defecto.get(modalidad, {}).get(nivel, ())
                if ejercicios_nivel:
                    cursor.executemany(
                        """
                        INSERT INTO rutinas (
                            usuario_id, nivel, dia_semana, grupo_muscular, ejercicio,
                            series, repeticiones, descanso, modalidad, bloque_id,
                            orden, descanso_ejercicio, tipo_bloque, bloque_nombre,
                            bloque_config, tipo_objetivo
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                usuario_id,
                                niv,
                                dia,
                                grupo,
                                ej,
                                ser,
                                rep,
                                desc,
                                modalidad,
                                b_id,
                                ord_val,
                                desc_ej,
                                "circuito" if b_id is not None else "estandar",
                                "",
                                json.dumps(
                                    construir_config_bloque(
                                        "circuito",
                                        {"rondas": int(ser) if str(ser).isdigit() else 3},
                                    )
                                )
                                if b_id is not None
                                else "{}",
                                _inferir_tipo_objetivo_texto(rep),
                            )
                            for niv, dia, grupo, ej, ser, rep, desc, b_id, ord_val, desc_ej in ejercicios_nivel
                        ],
                    )


def _asegurar_rutinas_usuario(cursor, usuario_id: int) -> bool:
    cursor.execute(
        "SELECT rutinas_inicializadas FROM usuario WHERE id = ?",
        (usuario_id,),
    )
    fila = cursor.fetchone()
    if fila and not fila[0]:
        _clonar_rutinas_base(cursor, usuario_id)
        cursor.execute(
            "UPDATE usuario SET rutinas_inicializadas = 1 WHERE id = ?",
            (usuario_id,),
        )
        return True
    return False


def _crear_hash_password(password):
    salt = secrets.token_bytes(16)
    digest = pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERACIONES_PASSWORD
    )
    return f"pbkdf2_sha256${ITERACIONES_PASSWORD}${salt.hex()}${digest.hex()}"


def _verificar_password(password, password_guardado):
    try:
        algoritmo, iteraciones, salt_hex, digest_hex = password_guardado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return hmac.compare_digest(password, password_guardado)
        digest = pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iteraciones),
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def obtener_usuario_activo():
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM usuario WHERE sesion_activa = 1 LIMIT 1")
        usuario = cursor.fetchone()
        return dict(usuario) if usuario else None
    finally:
        conexion.close()


def obtener_logros_usuario():
    usuario = obtener_usuario_activo()
    if not usuario:
        return []

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            SELECT logros.*
            FROM logros
            JOIN usuario ON usuario.id = logros.usuario_id
            WHERE usuario.sesion_activa = 1 AND usuario.id = ?
            ORDER BY logros.fecha DESC, logros.id DESC
            """,
            (usuario["id"],),
        )
        return [dict(fila) for fila in cursor.fetchall()]
    finally:
        conexion.close()


def registrar_logro(
    ejercicio, categoria, peso=None, repeticiones=None, tiempo="", fecha="", descripcion=""
):
    usuario = obtener_usuario_activo()
    if not usuario:
        raise LookupError("No hay un usuario con sesión activa.")

    ejercicio = str(ejercicio or "").strip()
    if not ejercicio:
        raise ValueError("El ejercicio o la hazaña son obligatorios.")
    if categoria not in CATEGORIAS_LOGROS:
        raise ValueError("Selecciona una categoría de logro válida.")
    if not isinstance(fecha, str) or not fecha.strip():
        raise ValueError("La fecha del logro es obligatoria.")
    fecha = fecha.strip()
    try:
        fecha_validada = date.fromisoformat(fecha)
    except ValueError as error:
        raise ValueError("La fecha debe tener el formato YYYY-MM-DD.") from error
    if fecha_validada.isoformat() != fecha:
        raise ValueError("La fecha debe tener el formato YYYY-MM-DD.")

    if peso is not None and str(peso).strip():
        try:
            peso = float(peso)
        except (TypeError, ValueError) as error:
            raise ValueError("El peso debe ser un número válido.") from error
        if not math.isfinite(peso) or peso <= 0:
            raise ValueError("El peso debe ser mayor que cero.")
    else:
        peso = None

    if repeticiones is not None and str(repeticiones).strip():
        try:
            repeticiones = int(repeticiones)
        except (TypeError, ValueError) as error:
            raise ValueError("Las repeticiones deben ser un número entero.") from error
        if repeticiones < 1:
            raise ValueError("Las repeticiones deben ser mínimo 1.")
    else:
        repeticiones = None

    tiempo = str(tiempo or "").strip()
    descripcion = str(descripcion or "").strip()

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            INSERT INTO logros (
                usuario_id, ejercicio, categoria, peso, repeticiones,
                tiempo, fecha, descripcion
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                usuario["id"],
                ejercicio,
                categoria,
                peso,
                repeticiones,
                tiempo,
                fecha,
                descripcion,
            ),
        )
        conexion.commit()
    finally:
        conexion.close()


def eliminar_logro(id_logro):
    usuario = obtener_usuario_activo()
    if not usuario:
        raise LookupError("No hay un usuario con sesión activa.")

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "DELETE FROM logros WHERE id = ? AND usuario_id = ?",
            (id_logro, usuario["id"]),
        )
        conexion.commit()
    finally:
        conexion.close()


def hay_usuarios_registrados():
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT EXISTS(SELECT 1 FROM usuario)")
        return bool(cursor.fetchone()[0])
    finally:
        conexion.close()


def registrar_usuario(
    nombre,
    correo,
    password,
    edad,
    nivel_experiencia,
    proximo_pago,
    peso=0.0,
    altura=0.0,
    objetivo="Mantenimiento",
    modalidad=MODALIDAD_DEFECTO,
):
    nombre = nombre.strip()
    correo = correo.strip().lower()
    if not nombre or not correo or not password or not proximo_pago:
        raise ValueError("Todos los campos son obligatorios.")
    if nivel_experiencia not in NIVELES_EXPERIENCIA:
        raise ValueError("Selecciona un nivel de experiencia válido.")
    modalidad_normalizada = _normalizar_modalidad(modalidad)
    peso, altura = _validar_medidas(peso, altura)
    if objetivo not in ("Perder Grasa", "Ganar Masa", "Mantenimiento"):
        raise ValueError("Selecciona un objetivo físico válido.")
    try:
        edad = int(edad)
    except (TypeError, ValueError) as error:
        raise ValueError("La edad debe ser un número entero.") from error
    if edad <= 0:
        raise ValueError("La edad debe ser mayor que cero.")

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("UPDATE usuario SET sesion_activa = 0")
        cursor.execute(
            """
            INSERT INTO usuario (
                nombre, correo, password, edad, nivel_experiencia,
                proximo_pago, dias_racha, sesion_activa, peso, altura, objetivo,
                rutinas_inicializadas, modalidad, alarma_sonido, alarma_volumen,
                gemini_api_key
            ) VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?, ?, ?, 1, ?, ?, ?, '')
            """,
            (
                nombre,
                correo,
                _crear_hash_password(password),
                edad,
                nivel_experiencia,
                proximo_pago.strip(),
                peso,
                altura,
                objetivo,
                modalidad_normalizada,
                SONIDO_ALARMA_DEFECTO,
                VOLUMEN_ALARMA_DEFECTO,
            ),
        )
        nuevo_id = cursor.lastrowid
        _clonar_rutinas_base(cursor, nuevo_id)
        conexion.commit()
        return nuevo_id
    except sqlite3.IntegrityError as error:
        conexion.rollback()
        if "usuario.correo" in str(error).lower() or "unique" in str(error).lower():
            raise ValueError("Ya existe una cuenta con ese correo electrónico.") from error
        raise
    finally:
        conexion.close()


def iniciar_sesion(correo, password):
    correo = correo.strip().lower()
    usuario_id = None
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "SELECT id, password FROM usuario WHERE lower(correo) = ?",
            (correo,),
        )
        usuario = cursor.fetchone()
        if not usuario or not _verificar_password(password, usuario["password"]):
            return False

        usuario_id = usuario["id"]
        password_guardado = usuario["password"]
        if not password_guardado.startswith("pbkdf2_sha256$"):
            password_guardado = _crear_hash_password(password)
        cursor.execute("UPDATE usuario SET sesion_activa = 0")
        cursor.execute(
            "UPDATE usuario SET sesion_activa = 1, password = ? WHERE id = ?",
            (password_guardado, usuario_id),
        )
        conexion.commit()
    finally:
        conexion.close()

    if usuario_id is not None:
        sincronizar_racha_usuario(usuario_id)
    return True


def cerrar_sesion():
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("UPDATE usuario SET sesion_activa = 0")
        conexion.commit()
    finally:
        conexion.close()


def _validar_medidas(peso, altura):
    try:
        peso = float(peso)
        altura = float(altura)
    except (TypeError, ValueError) as error:
        raise ValueError("El peso y la altura deben ser números válidos.") from error
    if not math.isfinite(peso) or not math.isfinite(altura):
        raise ValueError("El peso y la altura deben ser números válidos.")
    if peso < 0 or altura < 0:
        raise ValueError("El peso y la altura no pueden ser negativos.")
    return peso, altura


def actualizar_perfil_usuario(
    nombre,
    edad,
    nivel_experiencia,
    proximo_pago,
    peso,
    altura,
    objetivo,
    modalidad=None,
):
    nombre = nombre.strip()
    proximo_pago = proximo_pago.strip()
    if not nombre or not proximo_pago:
        raise ValueError("El nombre y la fecha del próximo pago son obligatorios.")
    if nivel_experiencia not in NIVELES_EXPERIENCIA:
        raise ValueError("Selecciona un nivel de experiencia válido.")
    modalidad_normalizada = (
        _normalizar_modalidad(modalidad) if modalidad is not None else None
    )
    peso, altura = _validar_medidas(peso, altura)
    if objetivo not in ("Perder Grasa", "Ganar Masa", "Mantenimiento"):
        raise ValueError("Selecciona un objetivo físico válido.")
    try:
        edad = int(edad)
    except (TypeError, ValueError) as error:
        raise ValueError("La edad debe ser un número entero.") from error
    if edad <= 0:
        raise ValueError("La edad debe ser mayor que cero.")

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if modalidad_normalizada is not None:
            cursor.execute(
                """
                UPDATE usuario
                SET nombre = ?, edad = ?, nivel_experiencia = ?, proximo_pago = ?,
                    peso = ?, altura = ?, objetivo = ?, modalidad = ?
                WHERE sesion_activa = 1
                """,
                (
                    nombre,
                    edad,
                    nivel_experiencia,
                    proximo_pago,
                    peso,
                    altura,
                    objetivo,
                    modalidad_normalizada,
                ),
            )
        else:
            cursor.execute(
                """
                UPDATE usuario
                SET nombre = ?, edad = ?, nivel_experiencia = ?, proximo_pago = ?,
                    peso = ?, altura = ?, objetivo = ?
                WHERE sesion_activa = 1
                """,
                (
                    nombre,
                    edad,
                    nivel_experiencia,
                    proximo_pago,
                    peso,
                    altura,
                    objetivo,
                ),
            )
        if cursor.rowcount == 0:
            raise LookupError("No hay un usuario con sesión activa.")
        conexion.commit()
    finally:
        conexion.close()


def actualizar_modalidad_usuario(
    modalidad: str, usuario_id: int | None = None
) -> str:
    modalidad_normalizada = _normalizar_modalidad(modalidad)
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if usuario_id is not None:
            cursor.execute(
                "UPDATE usuario SET modalidad = ? WHERE id = ?",
                (modalidad_normalizada, usuario_id),
            )
        else:
            cursor.execute(
                "UPDATE usuario SET modalidad = ? WHERE sesion_activa = 1",
                (modalidad_normalizada,),
            )
        if cursor.rowcount == 0:
            raise LookupError("No hay un usuario con sesión activa.")
        conexion.commit()
        return modalidad_normalizada
    finally:
        conexion.close()


def establecer_usuario_activo(usuario_id: int) -> None:
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("UPDATE usuario SET sesion_activa = 0")
        cursor.execute(
            "UPDATE usuario SET sesion_activa = 1 WHERE id = ?",
            (int(usuario_id),),
        )
        if cursor.rowcount == 0:
            raise LookupError("Usuario no encontrado.")
        conexion.commit()
    finally:
        conexion.close()


def obtener_gemini_api_key(usuario_id: int | None = None) -> str:
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if usuario_id is not None:
            cursor.execute(
                "SELECT COALESCE(gemini_api_key, '') FROM usuario WHERE id = ?",
                (usuario_id,),
            )
        else:
            cursor.execute(
                "SELECT COALESCE(gemini_api_key, '') FROM usuario WHERE sesion_activa = 1 LIMIT 1"
            )
        fila = cursor.fetchone()
        return str(fila[0]) if fila and fila[0] is not None else ""
    finally:
        conexion.close()


def actualizar_configuracion_alarma(
    alarma_sonido: str | None = None,
    alarma_volumen: float | None = None,
    usuario_id: int | None = None,
) -> None:
    campos = []
    valores = []
    if alarma_sonido is not None:
        sonido_limpio = str(alarma_sonido).strip()
        if not sonido_limpio:
            raise ValueError("El sonido de alarma no puede estar vacío.")
        campos.append("alarma_sonido = ?")
        valores.append(sonido_limpio)
    if alarma_volumen is not None:
        try:
            vol = float(alarma_volumen)
        except (TypeError, ValueError) as error:
            raise ValueError("El volumen debe ser un número válido.") from error
        if not math.isfinite(vol) or vol < 0.0 or vol > 1.0:
            raise ValueError("El volumen debe estar entre 0.0 y 1.0.")
        campos.append("alarma_volumen = ?")
        valores.append(vol)
    if not campos:
        return

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if usuario_id is not None:
            valores.append(usuario_id)
            cursor.execute(
                f"UPDATE usuario SET {', '.join(campos)} WHERE id = ?",
                valores,
            )
        else:
            cursor.execute(
                f"UPDATE usuario SET {', '.join(campos)} WHERE sesion_activa = 1",
                valores,
            )
        if cursor.rowcount == 0:
            raise LookupError("No hay un usuario con sesión activa.")
        conexion.commit()
    finally:
        conexion.close()


def actualizar_gemini_api_key(
    api_key: str, usuario_id: int | None = None
) -> None:
    clave = str(api_key or "").strip()
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if usuario_id is not None:
            cursor.execute(
                "UPDATE usuario SET gemini_api_key = ? WHERE id = ?",
                (clave, usuario_id),
            )
        else:
            cursor.execute(
                "UPDATE usuario SET gemini_api_key = ? WHERE sesion_activa = 1",
                (clave,),
            )
        if cursor.rowcount == 0:
            raise LookupError("No hay un usuario con sesión activa.")
        conexion.commit()
    finally:
        conexion.close()


def guardar_sesion_entrenamiento(
    usuario_id,
    fecha,
    dia_semana,
    grupo_muscular,
    ejercicios_completados,
    series_totales,
    duracion_minutos=0,
    rpe=None,
    notas="",
    modalidad=None,
    distancia_km=None,
):
    fecha = str(fecha).strip()
    dia_semana = str(dia_semana).strip()
    grupo_muscular = str(grupo_muscular).strip()
    notas = (notas or "").strip()
    try:
        duracion_minutos = max(0, int(duracion_minutos))
    except (TypeError, ValueError):
        duracion_minutos = 0

    if rpe is not None:
        try:
            rpe = int(rpe)
            rpe = max(1, min(10, rpe))
        except (TypeError, ValueError):
            rpe = None

    if distancia_km is not None and str(distancia_km).strip() != "":
        try:
            distancia_km = float(distancia_km)
        except (TypeError, ValueError) as error:
            raise ValueError("La distancia en km debe ser un número válido.") from error
        if not math.isfinite(distancia_km) or distancia_km < 0:
            raise ValueError("La distancia en km no puede ser negativa.")
    else:
        distancia_km = None

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        if modalidad is not None:
            modalidad_sesion = _normalizar_modalidad(modalidad)
        else:
            cursor.execute(
                "SELECT COALESCE(NULLIF(TRIM(modalidad), ''), ?) FROM usuario WHERE id = ?",
                (MODALIDAD_DEFECTO, usuario_id),
            )
            fila_usuario = cursor.fetchone()
            modalidad_sesion = fila_usuario[0] if fila_usuario else MODALIDAD_DEFECTO

        cursor.execute(
            """
            INSERT INTO sesiones_entrenamiento (
                usuario_id, fecha, dia_semana, grupo_muscular,
                ejercicios_completados, series_totales, duracion_minutos,
                rpe, notas, modalidad, distancia_km
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                usuario_id,
                fecha,
                dia_semana,
                grupo_muscular,
                int(ejercicios_completados),
                int(series_totales),
                duracion_minutos,
                rpe,
                notas,
                modalidad_sesion,
                distancia_km,
            ),
        )
        conexion.commit()
        return cursor.lastrowid
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def obtener_sesiones_usuario(usuario_id, limite=20):
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            SELECT id, usuario_id, fecha, dia_semana, grupo_muscular,
                   ejercicios_completados, series_totales, duracion_minutos,
                   rpe, notas, COALESCE(NULLIF(TRIM(modalidad), ''), ?) AS modalidad,
                   distancia_km
            FROM sesiones_entrenamiento
            WHERE usuario_id = ?
            ORDER BY fecha DESC, id DESC
            LIMIT ?
            """,
            (MODALIDAD_DEFECTO, usuario_id, limite),
        )
        return cursor.fetchall()
    finally:
        conexion.close()


def obtener_metricas_historial():
    """
    Devuelve (total_sesiones, rpe_promedio) del usuario activo (sesion_activa = 1).
    """
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT id FROM usuario WHERE sesion_activa = 1 LIMIT 1")
        usuario = cursor.fetchone()
        if not usuario:
            return 0, 0.0
        usuario_id = usuario[0]
        cursor.execute(
            """
            SELECT COUNT(*), AVG(rpe)
            FROM sesiones_entrenamiento
            WHERE usuario_id = ?
            """,
            (usuario_id,),
        )
        fila = cursor.fetchone()
        total_sesiones = fila[0] if fila and fila[0] is not None else 0
        rpe_promedio = round(float(fila[1]), 1) if fila and fila[1] is not None else 0.0
        return total_sesiones, rpe_promedio
    finally:
        conexion.close()


def obtener_sesiones_mes(anio: int, mes: int) -> dict[str, list[dict]]:
    """
    Devuelve un diccionario donde la clave es la fecha en formato 'YYYY-MM-DD'
    y el valor es una lista cronológica de diccionarios con los datos de cada sesión:
    (id, fecha, dia_semana, grupo_muscular, ejercicios_completados, series_totales,
    duracion_minutos, rpe, notas).
    """
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT id FROM usuario WHERE sesion_activa = 1 LIMIT 1")
        usuario = cursor.fetchone()
        if not usuario:
            return {}
        usuario_id = usuario[0]
        prefijo_mes = f"{int(anio):04d}-{int(mes):02d}"
        cursor.execute(
            """
            SELECT id, fecha, dia_semana, grupo_muscular, ejercicios_completados,
                   series_totales, duracion_minutos, rpe, notas,
                   COALESCE(NULLIF(TRIM(modalidad), ''), ?) AS modalidad,
                   distancia_km
            FROM sesiones_entrenamiento
            WHERE usuario_id = ? AND fecha LIKE ?
            ORDER BY fecha ASC, id ASC
            """,
            (MODALIDAD_DEFECTO, usuario_id, f"{prefijo_mes}%"),
        )
        filas = cursor.fetchall()
        sesiones_por_dia: dict[str, list[dict]] = {}
        for fila in filas:
            clave_fecha = fila["fecha"][:10]
            sesiones_por_dia.setdefault(clave_fecha, []).append(
                {
                    "id": fila["id"],
                    "fecha": clave_fecha,
                    "dia_semana": fila["dia_semana"],
                    "grupo_muscular": fila["grupo_muscular"],
                    "ejercicios_completados": fila["ejercicios_completados"],
                    "series_totales": fila["series_totales"],
                    "duracion_minutos": (
                        fila["duracion_minutos"]
                        if "duracion_minutos" in fila.keys()
                        and fila["duracion_minutos"] is not None
                        else 0
                    ),
                    "rpe": fila["rpe"],
                    "notas": fila["notas"] or "",
                    "modalidad": (
                        fila["modalidad"]
                        if "modalidad" in fila.keys() and fila["modalidad"]
                        else MODALIDAD_DEFECTO
                    ),
                    "distancia_km": (
                        fila["distancia_km"]
                        if "distancia_km" in fila.keys()
                        else None
                    ),
                }
            )
        return sesiones_por_dia
    finally:
        conexion.close()


def obtener_frecuencia_semanal(num_semanas=4):
    """
    Retorna las sesiones agrupadas por semana para alimentar el gráfico de barras.
    Agrupa por las semanas recientes (Sem 1 a Sem N).
    """
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT id FROM usuario WHERE sesion_activa = 1 LIMIT 1")
        usuario = cursor.fetchone()
        if not usuario:
            return [
                {"etiqueta": f"Sem {i + 1}", "dias_entrenados": 0, "total_sesiones": 0}
                for i in range(num_semanas)
            ]
        usuario_id = usuario[0]
        hoy = date.today()
        # Lunes de la semana en curso
        lunes_actual = hoy - timedelta(days=hoy.weekday())

        resultado = []
        for i in range(num_semanas - 1, -1, -1):
            inicio_sem = lunes_actual - timedelta(weeks=i)
            fin_sem = inicio_sem + timedelta(days=6)
            inicio_iso = inicio_sem.isoformat()
            fin_iso = fin_sem.isoformat()

            cursor.execute(
                """
                SELECT COUNT(DISTINCT SUBSTR(fecha, 1, 10)), COUNT(*)
                FROM sesiones_entrenamiento
                WHERE usuario_id = ?
                  AND SUBSTR(fecha, 1, 10) >= ?
                  AND SUBSTR(fecha, 1, 10) <= ?
                """,
                (usuario_id, inicio_iso, fin_iso),
            )
            fila = cursor.fetchone()
            dias_entrenados = fila[0] if fila and fila[0] is not None else 0
            total_sesiones = fila[1] if fila and fila[1] is not None else 0
            num_sem = num_semanas - i
            resultado.append({
                "etiqueta": f"Sem {num_sem}",
                "dias_entrenados": min(7, dias_entrenados),
                "total_sesiones": total_sesiones,
                "inicio": inicio_iso,
                "fin": fin_iso,
            })
        return resultado
    finally:
        conexion.close()



def calcular_racha_desde_sesiones(
    usuario_id: int, fecha_referencia: str | None = None
) -> int:
    hoy = (
        date.fromisoformat(fecha_referencia[:10])
        if fecha_referencia
        else date.today()
    )
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            SELECT DISTINCT SUBSTR(fecha, 1, 10) AS fecha_dia
            FROM sesiones_entrenamiento
            WHERE usuario_id = ?
            """,
            (usuario_id,),
        )
        fechas: set[date] = set()
        for fila in cursor.fetchall():
            fecha_str = fila[0]
            if not fecha_str:
                continue
            try:
                fecha_dia = date.fromisoformat(str(fecha_str)[:10])
            except ValueError:
                continue
            if fecha_dia <= hoy:
                fechas.add(fecha_dia)
    finally:
        conexion.close()

    if hoy in fechas:
        cursor_dia = hoy
    elif (hoy - timedelta(days=1)) in fechas:
        cursor_dia = hoy - timedelta(days=1)
    else:
        return 0

    racha = 0
    while cursor_dia in fechas:
        racha += 1
        cursor_dia -= timedelta(days=1)
    return racha


def sincronizar_racha_usuario(
    usuario_id: int, fecha_referencia: str | None = None
) -> int:
    racha_real = calcular_racha_desde_sesiones(usuario_id, fecha_referencia)
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "UPDATE usuario SET dias_racha = ? WHERE id = ?",
            (racha_real, usuario_id),
        )
        conexion.commit()
        return racha_real
    finally:
        conexion.close()


def verificar_entrenamiento_hoy(usuario_id, fecha_iso=None):
    fecha_ref = fecha_iso[:10] if fecha_iso else date.today().isoformat()
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            SELECT COUNT(*) FROM sesiones_entrenamiento
            WHERE usuario_id = ? AND fecha LIKE ?
            """,
            (usuario_id, f"{fecha_ref}%"),
        )
        fila = cursor.fetchone()
        return bool(fila[0] > 0) if fila else False
    finally:
        conexion.close()


def incrementar_racha_usuario(
    usuario_id: int, fecha_iso: str | None = None
) -> int:
    fecha_ref = fecha_iso[:10] if fecha_iso else date.today().isoformat()
    ya_entreno_hoy = verificar_entrenamiento_hoy(usuario_id, fecha_ref)
    racha_sesiones = calcular_racha_desde_sesiones(usuario_id, fecha_ref)

    nueva_racha = racha_sesiones if ya_entreno_hoy else racha_sesiones + 1

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "UPDATE usuario SET dias_racha = ? WHERE id = ?",
            (nueva_racha, usuario_id),
        )
        conexion.commit()
        return nueva_racha
    finally:
        conexion.close()


def _resolver_usuario_contexto(
    cursor,
    usuario_id: int | None,
    nivel: str | None,
    modalidad: str | None = None,
):
    uid = usuario_id
    niv = nivel
    mod = _normalizar_modalidad(modalidad) if modalidad is not None else None
    if uid is None:
        cursor.execute(
            """
            SELECT id, nivel_experiencia,
                   COALESCE(NULLIF(TRIM(modalidad), ''), ?) AS modalidad
            FROM usuario
            WHERE sesion_activa = 1
            LIMIT 1
            """,
            (MODALIDAD_DEFECTO,),
        )
        fila = cursor.fetchone()
        if not fila:
            return None, None, None
        uid = fila["id"]
        if niv is None:
            niv = fila["nivel_experiencia"]
        if mod is None:
            mod = fila["modalidad"]
    elif niv is None or mod is None:
        cursor.execute(
            """
            SELECT nivel_experiencia,
                   COALESCE(NULLIF(TRIM(modalidad), ''), ?) AS modalidad
            FROM usuario
            WHERE id = ?
            """,
            (MODALIDAD_DEFECTO, uid),
        )
        fila = cursor.fetchone()
        if not fila:
            return None, None, None
        if niv is None:
            niv = fila["nivel_experiencia"]
        if mod is None:
            mod = fila["modalidad"]
    return uid, niv, mod


def _resolver_usuario_y_nivel(cursor, usuario_id: int | None, nivel: str | None):
    uid, niv, _ = _resolver_usuario_contexto(cursor, usuario_id, nivel, None)
    return uid, niv


def obtener_rutina_dia(
    dia_semana: str,
    nivel: str | None = None,
    usuario_id: int | None = None,
    modalidad: str | None = None,
) -> list[dict]:
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        uid, niv, mod = _resolver_usuario_contexto(
            cursor, usuario_id, nivel, modalidad
        )
        if not uid or not niv or not mod:
            return []
        if _asegurar_rutinas_usuario(cursor, uid):
            conexion.commit()
        cursor.execute(
            """
            SELECT id, usuario_id, dia_semana, grupo_muscular, ejercicio,
                   series, repeticiones, descanso, nivel,
                   COALESCE(NULLIF(TRIM(modalidad), ''), ?) AS modalidad,
                   bloque_id,
                   COALESCE(orden, 0) AS orden,
                   COALESCE(NULLIF(TRIM(descanso_ejercicio), ''), ?) AS descanso_ejercicio,
                   COALESCE(NULLIF(TRIM(tipo_bloque), ''), 'estandar') AS tipo_bloque,
                   COALESCE(bloque_nombre, '') AS bloque_nombre,
                   COALESCE(NULLIF(TRIM(bloque_config), ''), '{}') AS bloque_config,
                   COALESCE(NULLIF(TRIM(tipo_objetivo), ''), 'reps') AS tipo_objetivo
            FROM rutinas
            WHERE usuario_id = ?
              AND dia_semana = ?
              AND nivel = ?
              AND COALESCE(NULLIF(TRIM(modalidad), ''), ?) = ?
            ORDER BY COALESCE(orden, 0) ASC, id ASC
            """,
            (MODALIDAD_DEFECTO, DESCANSO_EJERCICIO_DEFECTO, uid, dia_semana, niv, MODALIDAD_DEFECTO, mod),
        )
        filas = []
        for fila in cursor.fetchall():
            item = dict(fila)
            item["tipo_bloque"] = _normalizar_tipo_bloque(item.get("tipo_bloque"))
            item["bloque_config_dict"] = _parsear_config_bloque(
                item["tipo_bloque"], item.get("bloque_config")
            )
            item["tipo_objetivo"] = _normalizar_tipo_objetivo(item.get("tipo_objetivo"))
            filas.append(item)
        return filas
    finally:
        conexion.close()


def obtener_resumen_rutinas_semana(
    dias_orden: list[str] | tuple[str, ...] | None = None,
    nivel: str | None = None,
    usuario_id: int | None = None,
    modalidad: str | None = None,
) -> list[tuple[str, str, int]]:
    if dias_orden is None:
        dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        uid, niv, mod = _resolver_usuario_contexto(
            cursor, usuario_id, nivel, modalidad
        )
        if not uid or not niv or not mod:
            return [(dia, "Descanso", 0) for dia in dias_orden]
        if _asegurar_rutinas_usuario(cursor, uid):
            conexion.commit()
        resumen: list[tuple[str, str, int]] = []
        for dia in dias_orden:
            cursor.execute(
                """
                SELECT grupo_muscular, COUNT(*)
                FROM rutinas
                WHERE usuario_id = ?
                  AND dia_semana = ?
                  AND nivel = ?
                  AND COALESCE(NULLIF(TRIM(modalidad), ''), ?) = ?
                GROUP BY grupo_muscular
                """,
                (uid, dia, niv, MODALIDAD_DEFECTO, mod),
            )
            resultado = cursor.fetchone()
            grupo = resultado[0] if resultado else "Descanso"
            cantidad = resultado[1] if resultado else 0
            resumen.append((dia, grupo, cantidad))
        return resumen
    finally:
        conexion.close()


def guardar_rutina_dia(
    dia_semana: str,
    grupo_muscular: str,
    ejercicios: list[dict],
    ids_eliminados: list[int] | None = None,
    nivel: str | None = None,
    usuario_id: int | None = None,
    modalidad: str | None = None,
) -> None:
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        uid, niv, mod = _resolver_usuario_contexto(
            cursor, usuario_id, nivel, modalidad
        )
        if not uid or not niv or not mod:
            raise LookupError("No hay un usuario con sesión activa.")

        _asegurar_rutinas_usuario(cursor, uid)
        nuevo_grupo = str(grupo_muscular or "").strip() or "ENTRENAMIENTO"

        for id_borrar in ids_eliminados or []:
            cursor.execute(
                """
                DELETE FROM rutinas
                WHERE id = ?
                  AND usuario_id = ?
                  AND dia_semana = ?
                  AND nivel = ?
                  AND COALESCE(NULLIF(TRIM(modalidad), ''), ?) = ?
                """,
                (id_borrar, uid, dia_semana, niv, MODALIDAD_DEFECTO, mod),
            )

        for indice, item in enumerate(ejercicios, start=1):
            reg_id = item.get("id")
            nombre_ej = str(item.get("ejercicio") or "").strip()
            series_val = str(item.get("series") or "").strip() or "0"
            reps_raw = (
                item.get("repeticiones")
                if "repeticiones" in item
                else item.get("reps")
            )
            reps_val = str(reps_raw or "").strip() or "0"
            desc_val = str(item.get("descanso") or "").strip() or "---"
            bloque_val = _normalizar_bloque_id(item.get("bloque_id"))
            orden_raw = item.get("orden")
            try:
                orden_val = int(orden_raw) if orden_raw is not None else indice
            except (TypeError, ValueError):
                orden_val = indice
            desc_ej_val = (
                str(item.get("descanso_ejercicio") or "").strip()
                or DESCANSO_EJERCICIO_DEFECTO
            )
            tipo_bloque_raw = item.get("tipo_bloque")
            if not tipo_bloque_raw and bloque_val is not None:
                tipo_bloque_val = "circuito"
            else:
                tipo_bloque_val = _normalizar_tipo_bloque(tipo_bloque_raw)
            bloque_nombre_val = str(item.get("bloque_nombre") or "").strip()
            config_raw = (
                item.get("bloque_config_dict")
                if "bloque_config_dict" in item
                else item.get("bloque_config")
            )
            bloque_config_dict = construir_config_bloque(tipo_bloque_val, config_raw)
            bloque_config_val = json.dumps(bloque_config_dict) if bloque_config_dict else "{}"
            tipo_objetivo_raw = item.get("tipo_objetivo")
            if tipo_objetivo_raw:
                tipo_objetivo_val = _normalizar_tipo_objetivo(tipo_objetivo_raw)
            else:
                tipo_objetivo_val = _inferir_tipo_objetivo_texto(reps_val)

            if not nombre_ej:
                if reg_id is not None:
                    cursor.execute(
                        """
                        DELETE FROM rutinas
                        WHERE id = ?
                          AND usuario_id = ?
                          AND dia_semana = ?
                          AND nivel = ?
                          AND COALESCE(NULLIF(TRIM(modalidad), ''), ?) = ?
                        """,
                        (reg_id, uid, dia_semana, niv, MODALIDAD_DEFECTO, mod),
                    )
                continue

            if reg_id is not None:
                cursor.execute(
                    """
                    UPDATE rutinas
                    SET grupo_muscular = ?, ejercicio = ?, series = ?,
                        repeticiones = ?, descanso = ?, modalidad = ?,
                        bloque_id = ?, orden = ?, descanso_ejercicio = ?,
                        tipo_bloque = ?, bloque_nombre = ?, bloque_config = ?,
                        tipo_objetivo = ?
                    WHERE id = ?
                      AND usuario_id = ?
                      AND dia_semana = ?
                      AND nivel = ?
                      AND COALESCE(NULLIF(TRIM(modalidad), ''), ?) = ?
                    """,
                    (
                        nuevo_grupo,
                        nombre_ej,
                        series_val,
                        reps_val,
                        desc_val,
                        mod,
                        bloque_val,
                        orden_val,
                        desc_ej_val,
                        tipo_bloque_val,
                        bloque_nombre_val,
                        bloque_config_val,
                        tipo_objetivo_val,
                        reg_id,
                        uid,
                        dia_semana,
                        niv,
                        MODALIDAD_DEFECTO,
                        mod,
                    ),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO rutinas (
                        usuario_id, dia_semana, grupo_muscular, ejercicio,
                        series, repeticiones, descanso, nivel, modalidad,
                        bloque_id, orden, descanso_ejercicio,
                        tipo_bloque, bloque_nombre, bloque_config, tipo_objetivo
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        dia_semana,
                        nuevo_grupo,
                        nombre_ej,
                        series_val,
                        reps_val,
                        desc_val,
                        niv,
                        mod,
                        bloque_val,
                        orden_val,
                        desc_ej_val,
                        tipo_bloque_val,
                        bloque_nombre_val,
                        bloque_config_val,
                        tipo_objetivo_val,
                    ),
                )

        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def agrupar_rutina_en_bloques(ejercicios: list[dict]) -> list[dict]:
    """Agrupa ejercicios de un día en bloques ordenados con su configuración."""
    bloques: list[dict] = []
    por_bloque_id: dict[str, dict] = {}
    for item in ejercicios or []:
        if not isinstance(item, dict):
            continue
        tipo = _normalizar_tipo_bloque(item.get("tipo_bloque"))
        bid = _normalizar_bloque_id(item.get("bloque_id"))
        config = item.get("bloque_config_dict")
        if not isinstance(config, dict):
            config = construir_config_bloque(tipo, item.get("bloque_config"))
        nombre = str(item.get("bloque_nombre") or "").strip()

        if bid is not None:
            clave = str(bid)
            if clave in por_bloque_id:
                por_bloque_id[clave]["ejercicios"].append(item)
                continue
            bloque = {
                "tipo_bloque": tipo if tipo != "estandar" else "circuito",
                "bloque_id": bid,
                "nombre": nombre,
                "config": config if config else construir_config_bloque("circuito", {}),
                "ejercicios": [item],
            }
            por_bloque_id[clave] = bloque
            bloques.append(bloque)
        elif tipo != "estandar":
            bloques.append(
                {
                    "tipo_bloque": tipo,
                    "bloque_id": None,
                    "nombre": nombre,
                    "config": config,
                    "ejercicios": [item],
                }
            )
        else:
            bloques.append(
                {
                    "tipo_bloque": "estandar",
                    "bloque_id": None,
                    "nombre": nombre,
                    "config": {},
                    "ejercicios": [item],
                }
            )
    return bloques


if __name__ == "__main__":
    inicializar_bd()
    print("Base de datos IronTrack inicializada con éxito.")
