import asyncio
from datetime import date, datetime, timezone
import inspect
import math
from pathlib import Path
import re
import sys
import time
from types import SimpleNamespace

RUTA_RAIZ = Path(__file__).resolve().parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

import flet as ft

try:
    import flet_audio
except ImportError:
    flet_audio = None

try:
    import flet_notifications
except ImportError:
    flet_notifications = None

import base_datos
from componentes import crear_pantalla, obtener_etiquetas_modalidad
from temas import aplicar_tema_pagina, obtener_tema_modalidad
from utilidades import DIRECTORIO_IMAGENES, calcular_escala

COLOR_CIAN = "#0ef8ff"
COLOR_FONDO = "#07111f"
COLOR_TARJETA = "#0a192f"
COLOR_TEXTO_SECUNDARIO = "#A0AEC0"
COLOR_ROJO = "#ff465b"
COLOR_DORADO = "#ffb300"

SONIDOS_PRESET = ("campana.wav", "pitido.wav", "gong.wav", "digital.wav")


def calcular_segundos_restantes(
    timestamp_fin: float | None, ahora: float | None = None
) -> int:
    if timestamp_fin is None:
        return 0
    referencia = time.time() if ahora is None else ahora
    return max(0, math.ceil(timestamp_fin - referencia))


def extraer_series(series_val) -> int:
    try:
        if isinstance(series_val, int):
            return max(1, series_val)
        nums = re.findall(r"\d+", str(series_val))
        if nums:
            return max(1, int(nums[0]))
    except Exception:
        pass
    return 3


def extraer_segundos(descanso_val) -> int:
    val = str(descanso_val or "").upper().strip()
    if not val or val == "---":
        return 90
    min_match = re.search(r"(\d+)\s*MIN", val)
    if min_match:
        return int(min_match.group(1)) * 60
    seg_match = re.search(r"(\d+)\s*(?:SEG|S\b)", val)
    if seg_match:
        return int(seg_match.group(1))
    nums = re.findall(r"\d+", val)
    if nums:
        num = int(nums[0])
        return num if num > 10 else num * 60
    return 90


def extraer_segundos_transicion(descanso_val) -> int:
    val = str(descanso_val or "").upper().strip()
    if not val or val == "---":
        return 60
    if val.startswith("-") or re.match(r"^\s*-\s*\d+", val):
        return 0
    if re.fullmatch(r"0+(?:\s*(?:SEG|MIN|S))?", val):
        return 0
    min_match = re.search(r"(\d+)\s*MIN", val)
    if min_match:
        return max(0, int(min_match.group(1)) * 60)
    seg_match = re.search(r"(\d+)\s*(?:SEG|S\b)", val)
    if seg_match:
        return max(0, int(seg_match.group(1)))
    nums = re.findall(r"\d+", val)
    if nums:
        num = int(nums[0])
        if num == 0:
            return 0
        return num if num > 10 else num * 60
    return 60


def es_objetivo_por_tiempo(reps_str: str) -> int | None:
    val = str(reps_str or "").upper().strip()
    if not val:
        return None
    min_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:MINUTOS?|MIN)\b", val)
    if min_match:
        cantidad = float(min_match.group(1).replace(",", "."))
        segundos = int(round(cantidad * 60))
        return segundos if segundos > 0 else None
    seg_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:SEGUNDOS?|SEG|S)\b", val)
    if seg_match:
        cantidad = float(seg_match.group(1).replace(",", "."))
        segundos = int(round(cantidad))
        return segundos if segundos > 0 else None
    return None


def formatear_tiempo(segundos: int) -> str:
    segundos = max(0, int(segundos))
    mins, segs = divmod(segundos, 60)
    return f"{mins:02d}:{segs:02d}"


def _mostrar_snackbar(page, snack: ft.SnackBar) -> None:
    page.snack_bar = snack
    snack.open = True
    if hasattr(page, "show_dialog"):
        try:
            page.show_dialog(snack)
        except Exception:
            pass
    page.update()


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


def _nombre_tipo_circuito(cantidad: int) -> str:
    if cantidad == 2:
        return "BISERIE"
    if cantidad == 3:
        return "TRISERIE"
    return "CIRCUITO"


def _normalizar_modalidad_local(modalidad: str | None) -> str:
    valor = str(modalidad or "Gimnasio").strip().lower()
    for opcion in base_datos.MODALIDADES:
        if valor == opcion.lower():
            return opcion
    return base_datos.MODALIDAD_DEFECTO


def _asegurar_servicios_page(page) -> dict:
    if not isinstance(getattr(page, "data", None), dict):
        page.data = {}
    servicios = page.data.setdefault("_servicios", {})
    if not hasattr(page, "services") or page.services is None:
        try:
            page.services = []
        except Exception:
            pass
    return servicios


def _registrar_servicio(page, servicio) -> None:
    if servicio is None:
        return
    _asegurar_servicios_page(page)
    lista_servicios = getattr(page, "services", None)
    if isinstance(lista_servicios, list) and servicio not in lista_servicios:
        lista_servicios.append(servicio)


def _resolver_modulo_flet_audio():
    return flet_audio if flet_audio is not None else sys.modules.get("flet_audio")


def crear_file_picker(page):
    servicios = _asegurar_servicios_page(page)
    picker = servicios.get("file_picker")
    if picker is None:
        picker = ft.FilePicker()
        servicios["file_picker"] = picker
    _registrar_servicio(page, picker)
    estado = page.data.get("entrenamiento_activo") if isinstance(page.data, dict) else None
    if isinstance(estado, dict):
        estado["file_picker"] = picker
    return picker


def obtener_haptic_feedback(page):
    servicios = _asegurar_servicios_page(page)
    haptic = servicios.get("haptic_feedback")
    if haptic is None:
        try:
            haptic = ft.HapticFeedback()
        except Exception:
            return None
        servicios["haptic_feedback"] = haptic
    _registrar_servicio(page, haptic)
    estado = page.data.get("entrenamiento_activo") if isinstance(page.data, dict) else None
    if isinstance(estado, dict):
        estado["haptic_feedback"] = haptic
    return haptic


async def disparar_haptica(page) -> bool:
    haptic = obtener_haptic_feedback(page)
    if haptic is None:
        return False
    try:
        res = haptic.heavy_impact()
        if inspect.isawaitable(res):
            await res
        return True
    except Exception:
        try:
            if hasattr(haptic, "vibrate"):
                res = haptic.vibrate()
                if inspect.isawaitable(res):
                    await res
                return True
        except Exception:
            pass
        return False


def resolver_ruta_audio(sonido_cfg: str | None) -> str:
    valor = str(sonido_cfg or "").strip()
    if not valor:
        return f"sonidos/{base_datos.SONIDO_ALARMA_DEFECTO}"
    if valor in SONIDOS_PRESET:
        return f"sonidos/{valor}"
    ruta_en_assets = DIRECTORIO_IMAGENES / "sonidos" / valor
    if ruta_en_assets.is_file():
        return f"sonidos/{valor}"
    ruta_directa = Path(valor)
    if ruta_directa.is_file():
        return str(ruta_directa)
    if "/" in valor or "\\" in valor:
        return valor
    return f"sonidos/{base_datos.SONIDO_ALARMA_DEFECTO}"


def obtener_audio_player(page, src: str, volume: float = 0.8):
    mod = _resolver_modulo_flet_audio()
    if mod is None or not hasattr(mod, "Audio"):
        return None
    servicios = _asegurar_servicios_page(page)
    player = servicios.get("audio_player")
    vol_norm = max(0.0, min(1.0, float(volume)))
    if player is None:
        player = mod.Audio(src=src, volume=vol_norm, autoplay=False)
        servicios["audio_player"] = player
    else:
        try:
            player.src = src
            player.volume = vol_norm
        except Exception:
            player = mod.Audio(src=src, volume=vol_norm, autoplay=False)
            servicios["audio_player"] = player
    _registrar_servicio(page, player)
    estado = page.data.get("entrenamiento_activo") if isinstance(page.data, dict) else None
    if isinstance(estado, dict):
        estado["audio_player"] = player
    return player


async def reproducir_alarma(
    page, ruta_sonido: str, volumen: float = 0.8
) -> bool:
    player = obtener_audio_player(page, ruta_sonido, volumen)
    if player is None:
        return False
    try:
        res = player.play()
        if inspect.isawaitable(res):
            await res
        return True
    except Exception:
        return False


def _obtener_config_alarma_actual(estado: dict | None = None) -> tuple[str, float]:
    sonido = base_datos.SONIDO_ALARMA_DEFECTO
    volumen = base_datos.VOLUMEN_ALARMA_DEFECTO
    if isinstance(estado, dict):
        if estado.get("alarma_sonido"):
            sonido = str(estado["alarma_sonido"])
        if estado.get("alarma_volumen") is not None:
            try:
                volumen = float(estado["alarma_volumen"])
            except (TypeError, ValueError):
                pass
    try:
        usuario = base_datos.obtener_usuario_activo()
    except Exception:
        usuario = None
    if usuario:
        if usuario.get("alarma_sonido"):
            sonido = str(usuario["alarma_sonido"])
        if usuario.get("alarma_volumen") is not None:
            try:
                volumen = float(usuario["alarma_volumen"])
            except (TypeError, ValueError):
                pass
    return sonido, max(0.0, min(1.0, volumen))


async def _activar_alarma_completa(page, estado: dict | None = None) -> None:
    sonido, volumen = _obtener_config_alarma_actual(estado)
    ruta_audio = resolver_ruta_audio(sonido)
    await reproducir_alarma(page, ruta_audio, volumen)
    await disparar_haptica(page)


NOTIF_ID_CRONOMETRO = 1001
NOTIF_ID_ALARMA = 1002


def _resolver_modulo_flet_notifications():
    return (
        flet_notifications
        if flet_notifications is not None
        else sys.modules.get("flet_notifications")
    )


def _resolver_simbolo_notif(mod, nombre: str):
    if mod is None:
        return None
    simbolo = getattr(mod, nombre, None)
    if simbolo is not None:
        return simbolo
    tipos = getattr(mod, "types", None)
    if tipos is not None:
        simbolo = getattr(tipos, nombre, None)
        if simbolo is not None:
            return simbolo
    submod_tipos = sys.modules.get("flet_notifications.types")
    if submod_tipos is not None:
        return getattr(submod_tipos, nombre, None)
    return None


def obtener_notificador(page):
    mod = _resolver_modulo_flet_notifications()
    if mod is None:
        return None
    cls = _resolver_simbolo_notif(mod, "Notifications")
    if cls is None:
        return None
    servicios = _asegurar_servicios_page(page)
    notificador = servicios.get("notificador")
    if (
        notificador is None
        or servicios.get("notificador_cls") is not cls
        or (isinstance(cls, type) and not isinstance(notificador, cls))
    ):
        notificador = cls()
        servicios["notificador"] = notificador
        servicios["notificador_cls"] = cls
    _registrar_servicio(page, notificador)
    estado = (
        page.data.get("entrenamiento_activo")
        if isinstance(getattr(page, "data", None), dict)
        else None
    )
    if isinstance(estado, dict):
        estado["notificador"] = notificador
    return notificador


def _construir_opciones_notificacion(mod, fecha_fin_utc: datetime):
    android_cls = _resolver_simbolo_notif(mod, "AndroidOptions")
    options_cls = _resolver_simbolo_notif(mod, "NotificationOptions")

    android_kwargs = {
        "ongoing": True,
        "uses_chronometer": True,
        "chronometer_count_down": True,
        "show_timestamp": True,
        "timestamp": fecha_fin_utc,
        "auto_cancel": False,
    }
    if android_cls is not None:
        try:
            android_opts = android_cls(**android_kwargs)
        except TypeError:
            try:
                sig = inspect.signature(android_cls)
                filtrados = {k: v for k, v in android_kwargs.items() if k in sig.parameters}
                android_opts = android_cls(**filtrados)
            except Exception:
                android_opts = SimpleNamespace(**android_kwargs)
    else:
        android_opts = SimpleNamespace(**android_kwargs)

    if options_cls is not None:
        try:
            return options_cls(android=android_opts)
        except Exception:
            return SimpleNamespace(android=android_opts)
    return SimpleNamespace(android=android_opts)


def _obtener_modo_alarma_notif(mod, exact: bool):
    schedule_cls = _resolver_simbolo_notif(mod, "AndroidScheduleMode")
    if exact:
        return (
            getattr(schedule_cls, "EXACT_ALLOW_WHILE_IDLE", "EXACT_ALLOW_WHILE_IDLE")
            if schedule_cls is not None
            else "EXACT_ALLOW_WHILE_IDLE"
        )
    return (
        getattr(schedule_cls, "INEXACT_ALLOW_WHILE_IDLE", "INEXACT_ALLOW_WHILE_IDLE")
        if schedule_cls is not None
        else "INEXACT_ALLOW_WHILE_IDLE"
    )


async def cancelar_notificaciones_activas(page) -> None:
    notifications = obtener_notificador(page)
    if notifications is None:
        return
    for notif_id in (NOTIF_ID_CRONOMETRO, NOTIF_ID_ALARMA):
        try:
            if hasattr(notifications, "cancel"):
                res = notifications.cancel(notif_id)
                if inspect.isawaitable(res):
                    await res
        except Exception:
            pass


def _programar_cancelacion_notificaciones(page) -> None:
    try:
        if obtener_notificador(page) is None:
            return
        if hasattr(page, "run_task"):
            page.run_task(cancelar_notificaciones_activas, page)
    except Exception:
        pass


def _obtener_temporizador_activo_para_ciclo(estado: dict):
    if estado.get("descanso_activo") and not estado.get("descanso_pausado"):
        return (
            "descanso",
            estado.get("timestamp_fin"),
            "Descanso en curso — IronTrack",
            "Tu descanso entre series está activo",
        )
    if estado.get("transicion_activa") and not estado.get("transicion_pausada"):
        return (
            "transicion",
            estado.get("timestamp_fin"),
            "Transición entre ejercicios — IronTrack",
            "Prepárate para el siguiente ejercicio",
        )
    cron = estado.get("cronometro_trabajo")
    if isinstance(cron, dict) and cron.get("activo") and not cron.get("pausado"):
        return (
            "trabajo",
            cron.get("timestamp_fin"),
            "Cronómetro de trabajo — IronTrack",
            "Bloque por tiempo en progreso",
        )
    return None, None, "", ""


async def manejar_cambio_ciclo_vida(page, state) -> None:
    estado = (
        page.data.get("entrenamiento_activo")
        if isinstance(getattr(page, "data", None), dict)
        else None
    )
    if not isinstance(estado, dict) or not estado.get("activo"):
        return

    estado_str = str(getattr(state, "value", state) or "").strip().lower()
    es_pausa = state in (ft.AppLifecycleState.PAUSE, ft.AppLifecycleState.HIDE) or estado_str in (
        "pause",
        "hide",
    )
    es_reanudacion = state in (
        ft.AppLifecycleState.RESUME,
        ft.AppLifecycleState.SHOW,
    ) or estado_str in ("resume", "show")

    tipo, timestamp_fin, titulo_notif, cuerpo_notif = _obtener_temporizador_activo_para_ciclo(
        estado
    )

    if es_pausa:
        if tipo is None or timestamp_fin is None:
            return
        restantes = calcular_segundos_restantes(timestamp_fin)
        if restantes <= 0:
            return
        notifications = obtener_notificador(page)
        if notifications is None:
            return

        fecha_fin_utc = datetime.fromtimestamp(timestamp_fin, tz=timezone.utc)
        mod = _resolver_modulo_flet_notifications()

        if hasattr(notifications, "request_permissions"):
            try:
                res_perm = notifications.request_permissions()
                if inspect.isawaitable(res_perm):
                    await res_perm
            except Exception:
                pass

        if hasattr(notifications, "show"):
            try:
                opciones = _construir_opciones_notificacion(mod, fecha_fin_utc)
                res_show = notifications.show(
                    id=NOTIF_ID_CRONOMETRO,
                    title=titulo_notif,
                    body=cuerpo_notif,
                    options=opciones,
                )
                if inspect.isawaitable(res_show):
                    await res_show
            except Exception:
                pass

        if hasattr(notifications, "schedule"):
            puede_exacta = True
            if hasattr(notifications, "can_schedule_exact_alarms"):
                try:
                    res_can = notifications.can_schedule_exact_alarms()
                    if inspect.isawaitable(res_can):
                        res_can = await res_can
                    puede_exacta = bool(res_can)
                except Exception:
                    puede_exacta = False

            modo_exacto = _obtener_modo_alarma_notif(mod, exact=True)
            modo_inexacto = _obtener_modo_alarma_notif(mod, exact=False)
            titulo_alarma = "¡Tiempo cumplido! — IronTrack"
            cuerpo_alarma = "Tu temporizador en IronTrack ha finalizado."

            if puede_exacta:
                try:
                    res_sched = notifications.schedule(
                        id=NOTIF_ID_ALARMA,
                        when=fecha_fin_utc,
                        title=titulo_alarma,
                        body=cuerpo_alarma,
                        schedule_mode=modo_exacto,
                    )
                    if inspect.isawaitable(res_sched):
                        await res_sched
                except Exception:
                    try:
                        res_fallback = notifications.schedule(
                            id=NOTIF_ID_ALARMA,
                            when=fecha_fin_utc,
                            title=titulo_alarma,
                            body=cuerpo_alarma,
                            schedule_mode=modo_inexacto,
                        )
                        if inspect.isawaitable(res_fallback):
                            await res_fallback
                    except Exception:
                        pass
            else:
                try:
                    res_inexact = notifications.schedule(
                        id=NOTIF_ID_ALARMA,
                        when=fecha_fin_utc,
                        title=titulo_alarma,
                        body=cuerpo_alarma,
                        schedule_mode=modo_inexacto,
                    )
                    if inspect.isawaitable(res_inexact):
                        await res_inexact
                except Exception:
                    pass
        return

    if es_reanudacion:
        await cancelar_notificaciones_activas(page)
        if tipo is None or timestamp_fin is None:
            return
        restantes = calcular_segundos_restantes(timestamp_fin)
        callbacks = estado.get("ui_callbacks") or {}

        if tipo == "descanso":
            if restantes <= 0:
                estado["descanso_seg_restantes"] = 0
                estado["descanso_activo"] = False
                estado["timestamp_fin"] = None
                estado["rest_token"] = estado.get("rest_token", 0) + 1
                estado["bucle_descanso_corriendo"] = False
                if callable(callbacks.get("on_tick")):
                    callbacks["on_tick"]()
                if callable(callbacks.get("on_finish")):
                    callbacks["on_finish"]()
                await _activar_alarma_completa(page, estado)
            else:
                estado["descanso_seg_restantes"] = restantes
                if callable(callbacks.get("on_tick")):
                    callbacks["on_tick"]()
        elif tipo == "transicion":
            if restantes <= 0:
                estado["transicion_seg_restantes"] = 0
                estado["timestamp_fin"] = None
                estado["transicion_token"] = estado.get("transicion_token", 0) + 1
                estado["bucle_transicion_corriendo"] = False
                await _activar_alarma_completa(page, estado)
                if callable(callbacks.get("on_trans_finish")):
                    callbacks["on_trans_finish"]()
                elif callable(callbacks.get("on_trans_tick")):
                    estado["transicion_activa"] = False
                    callbacks["on_trans_tick"]()
            else:
                estado["transicion_seg_restantes"] = restantes
                if callable(callbacks.get("on_trans_tick")):
                    callbacks["on_trans_tick"]()
        elif tipo == "trabajo":
            cron = estado.get("cronometro_trabajo") or {}
            if restantes <= 0:
                cron["seg_restantes"] = 0
                cron["activo"] = False
                cron["pausado"] = False
                cron["timestamp_fin"] = None
                cron["work_token"] = cron.get("work_token", 0) + 1
                estado["bucle_trabajo_corriendo"] = False
                if callable(callbacks.get("on_work_tick")):
                    callbacks["on_work_tick"]()
                await _activar_alarma_completa(page, estado)
            else:
                cron["seg_restantes"] = restantes
                if callable(callbacks.get("on_work_tick")):
                    callbacks["on_work_tick"]()


def limpiar_estado_entrenamiento_activo(page: ft.Page) -> None:
    if isinstance(getattr(page, "data", None), dict) and "entrenamiento_activo" in page.data:
        estado = page.data.get("entrenamiento_activo")
        if isinstance(estado, dict):
            estado["activo"] = False
            estado["descanso_activo"] = False
            estado["bucle_descanso_corriendo"] = False
            estado["rest_token"] = estado.get("rest_token", 0) + 1
            estado["transicion_activa"] = False
            estado["bucle_transicion_corriendo"] = False
            estado["transicion_token"] = estado.get("transicion_token", 0) + 1
            estado["timestamp_fin"] = None
            cron = estado.get("cronometro_trabajo")
            if isinstance(cron, dict):
                cron["activo"] = False
                cron["pausado"] = False
                cron["timestamp_fin"] = None
                cron["work_token"] = cron.get("work_token", 0) + 1
            estado["bucle_trabajo_corriendo"] = False
        page.data.pop("entrenamiento_activo", None)
    _programar_cancelacion_notificaciones(page)


def calcular_etapas_emom(config: dict, ejercicios: list[dict]) -> list[dict]:
    """Genera las rondas (minutos) de un bloque EMOM."""
    cfg = base_datos.construir_config_bloque("emom", config)
    rondas = cfg["rondas"]
    ejercicios_etapa = [
        {
            "nombre": ej.get("nombre", "EJERCICIO"),
            "objetivo": ej.get("reps", "5"),
            "tipo_objetivo": ej.get("tipo_objetivo", "reps"),
        }
        for ej in (ejercicios or [])
    ]
    return [
        {
            "numero": minuto,
            "total": rondas,
            "duracion_seg": 60,
            "ejercicios": ejercicios_etapa,
        }
        for minuto in range(1, rondas + 1)
    ]


def calcular_etapas_tabata(config: dict, ejercicios: list[dict]) -> list[dict]:
    """Genera la secuencia de intervalos trabajo/descanso de un bloque Tabata."""
    cfg = base_datos.construir_config_bloque("tabata", config)
    intervalos = cfg["intervalos"]
    trabajo_seg = cfg["trabajo_seg"]
    descanso_seg = cfg["descanso_seg"]
    nombres = [ej.get("nombre", "EJERCICIO") for ej in (ejercicios or [])] or ["EJERCICIO"]
    etapas = []
    for idx in range(1, intervalos + 1):
        ej_nombre = nombres[(idx - 1) % len(nombres)]
        etapas.append(
            {
                "intervalo": idx,
                "total": intervalos,
                "fase": "trabajo",
                "duracion_seg": trabajo_seg,
                "ejercicio": ej_nombre,
            }
        )
        if descanso_seg > 0 and idx < intervalos:
            etapas.append(
                {
                    "intervalo": idx,
                    "total": intervalos,
                    "fase": "descanso",
                    "duracion_seg": descanso_seg,
                    "ejercicio": ej_nombre,
                }
            )
    return etapas


def calcular_etapas_piramide(config: dict, ejercicios: list[dict]) -> list[dict]:
    """Genera los niveles progresivos de un bloque Pirámide."""
    cfg = base_datos.construir_config_bloque("piramide", config)
    niveles = cfg["niveles"]
    descanso_seg = cfg["descanso_entre_niveles_seg"]
    es_estatico = any(
        ej.get("tipo_objetivo") == "tiempo" for ej in (ejercicios or [])
    )
    unidad = "SEG" if es_estatico else "REPS"
    return [
        {
            "nivel": idx,
            "total": len(niveles),
            "objetivo": valor,
            "unidad": unidad,
            "descanso_seg": descanso_seg if idx < len(niveles) else 0,
        }
        for idx, valor in enumerate(niveles, start=1)
    ]


def calcular_etapas_circuito(config: dict, ejercicios: list[dict]) -> list[dict]:
    """Genera las rondas y orden de ejercicios de un bloque Circuito."""
    cfg = base_datos.construir_config_bloque("circuito", config)
    rondas = cfg["rondas"]
    desc_ej = cfg["descanso_entre_ejercicios_seg"]
    desc_ronda = cfg["descanso_entre_rondas_seg"]
    lista_ej = [
        {
            "nombre": ej.get("nombre", "EJERCICIO"),
            "objetivo": ej.get("reps", "10"),
            "tipo_objetivo": ej.get("tipo_objetivo", "reps"),
        }
        for ej in (ejercicios or [])
    ]
    return [
        {
            "ronda": r,
            "total": rondas,
            "ejercicios": lista_ej,
            "descanso_entre_ejercicios_seg": desc_ej,
            "descanso_entre_rondas_seg": desc_ronda if r < rondas else 0,
        }
        for r in range(1, rondas + 1)
    ]


def _normalizar_ejercicios(ejercicios_datos: list) -> list[dict]:
    lista_ejercicios = []
    for idx, ej in enumerate(ejercicios_datos or []):
        if isinstance(ej, dict):
            nombre = ej.get("ejercicio") or ej.get("nombre") or "EJERCICIO"
            series_str = ej.get("series", "3")
            reps_raw = ej.get("repeticiones") if "repeticiones" in ej else ej.get("reps", "10")
            reps_str = reps_raw if reps_raw is not None else "10"
            desc_str = ej.get("descanso", "90 SEG")
            bloque_id = _normalizar_bloque_id(ej.get("bloque_id"))
            orden_raw = ej.get("orden")
            try:
                orden_val = int(orden_raw) if orden_raw is not None else idx
            except (TypeError, ValueError):
                orden_val = idx
            desc_ej_str = str(
                ej.get("descanso_ejercicio") or base_datos.DESCANSO_EJERCICIO_DEFECTO
            ).strip()
            tipo_bloque_raw = ej.get("tipo_bloque")
            if not tipo_bloque_raw and bloque_id is not None:
                tipo_bloque = "circuito"
            else:
                tipo_bloque = base_datos._normalizar_tipo_bloque(tipo_bloque_raw)
            bloque_nombre = str(ej.get("bloque_nombre") or "").strip()
            config_raw = (
                ej.get("bloque_config_dict")
                if "bloque_config_dict" in ej
                else ej.get("bloque_config")
            )
            bloque_config = base_datos.construir_config_bloque(tipo_bloque, config_raw)
            tipo_obj_raw = ej.get("tipo_objetivo")
            tipo_objetivo = (
                base_datos._normalizar_tipo_objetivo(tipo_obj_raw)
                if tipo_obj_raw
                else base_datos._inferir_tipo_objetivo_texto(str(reps_str))
            )
        else:
            if len(ej) >= 4:
                nombre, series_str, reps_str, desc_str = ej[0], ej[1], ej[2], ej[3]
            else:
                nombre, series_str, reps_str, desc_str = str(ej[0]), "3", "10", "90 SEG"
            bloque_id = _normalizar_bloque_id(ej[4]) if len(ej) >= 5 else None
            try:
                orden_val = int(ej[5]) if len(ej) >= 6 and ej[5] is not None else idx
            except (TypeError, ValueError):
                orden_val = idx
            desc_ej_str = (
                str(ej[6]).strip()
                if len(ej) >= 7 and ej[6] is not None and str(ej[6]).strip()
                else base_datos.DESCANSO_EJERCICIO_DEFECTO
            )
            tipo_bloque = "circuito" if bloque_id is not None else "estandar"
            bloque_nombre = ""
            bloque_config = base_datos.construir_config_bloque(tipo_bloque, {})
            tipo_objetivo = base_datos._inferir_tipo_objetivo_texto(str(reps_str))

        series_tot = extraer_series(series_str)
        if tipo_bloque == "emom":
            series_tot = bloque_config.get("rondas", series_tot)
        elif tipo_bloque == "tabata":
            series_tot = bloque_config.get("intervalos", 8)
        elif tipo_bloque == "piramide":
            series_tot = len(bloque_config.get("niveles") or [2, 4, 6, 8, 10, 8, 6, 4, 2])

        desc_seg = extraer_segundos(desc_str)
        desc_ej_seg = extraer_segundos_transicion(desc_ej_str)
        reps_texto = str(reps_str)
        tiempo_trabajo = es_objetivo_por_tiempo(reps_texto)
        if tiempo_trabajo is None and tipo_objetivo == "tiempo" and reps_texto.strip().isdigit():
            val_seg = int(reps_texto.strip())
            tiempo_trabajo = val_seg if val_seg > 0 else None

        lista_ejercicios.append(
            {
                "nombre": str(nombre).upper(),
                "series_totales": series_tot,
                "reps": reps_texto,
                "descanso_str": str(desc_str),
                "descanso_seg": desc_seg,
                "bloque_id": bloque_id,
                "orden": orden_val,
                "descanso_ejercicio_str": desc_ej_str or base_datos.DESCANSO_EJERCICIO_DEFECTO,
                "descanso_ejercicio_seg": desc_ej_seg,
                "tiempo_trabajo_seg": tiempo_trabajo,
                "tipo_bloque": tipo_bloque,
                "bloque_nombre": bloque_nombre,
                "bloque_config": bloque_config,
                "tipo_objetivo": tipo_objetivo,
            }
        )

    if not lista_ejercicios:
        lista_ejercicios.append(
            {
                "nombre": "DESCANSO TOTAL",
                "series_totales": 1,
                "reps": "0",
                "descanso_str": "---",
                "descanso_seg": 60,
                "bloque_id": None,
                "orden": 0,
                "descanso_ejercicio_str": "0 SEG",
                "descanso_ejercicio_seg": 0,
                "tiempo_trabajo_seg": None,
                "tipo_bloque": "estandar",
                "bloque_nombre": "",
                "bloque_config": {},
                "tipo_objetivo": "reps",
            }
        )
    return lista_ejercicios


def _construir_bloques_entrenamiento(lista_ejercicios: list[dict]) -> list[dict]:
    conteo_bloques: dict = {}
    for ej in lista_ejercicios:
        bid = ej.get("bloque_id")
        if bid is not None:
            conteo_bloques[bid] = conteo_bloques.get(bid, 0) + 1

    bloques: list[dict] = []
    visitados: set = set()

    def _crear_bloque_tipado(tipo_b: str, bid, indices: list[int], miembros: list[dict]) -> dict:
        primero = miembros[0]
        cfg = primero.get("bloque_config") or base_datos.construir_config_bloque(tipo_b, {})
        nombre_b = primero.get("bloque_nombre") or ""
        if tipo_b == "emom":
            etapas = calcular_etapas_emom(cfg, miembros)
            titulo = f"EMOM ({cfg['duracion_minutos']} MIN)"
            series_tot = cfg["rondas"]
            desc_seg = 60
            desc_str = "60 SEG"
        elif tipo_b == "tabata":
            etapas = calcular_etapas_tabata(cfg, miembros)
            etq = "CLÁSICO" if cfg.get("es_clasico", True) else "PERSONALIZADO"
            titulo = f"TABATA {etq}"
            series_tot = cfg["intervalos"]
            desc_seg = cfg["descanso_seg"]
            desc_str = f"{desc_seg} SEG"
        elif tipo_b == "piramide":
            etapas = calcular_etapas_piramide(cfg, miembros)
            mod_p = str(cfg.get("modalidad_piramide") or "completa").upper()
            titulo = f"PIRÁMIDE {mod_p}"
            series_tot = len(cfg["niveles"])
            desc_seg = cfg["descanso_entre_niveles_seg"]
            desc_str = f"{desc_seg} SEG"
        else:
            etapas = calcular_etapas_circuito(cfg, miembros)
            titulo = _nombre_tipo_circuito(len(indices))
            series_tot = max(m["series_totales"] for m in miembros)
            desc_seg = primero["descanso_seg"]
            desc_str = primero["descanso_str"]

        if nombre_b:
            titulo = f"{titulo} · {nombre_b.upper()}"

        return {
            "tipo": tipo_b,
            "bloque_id": bid,
            "bloque_nombre": nombre_b,
            "config": cfg,
            "etapas": etapas,
            "indices": indices,
            "miembros": miembros,
            "titulo": titulo,
            "series_totales": series_tot,
            "descanso_seg": desc_seg,
            "descanso_str": desc_str,
            "descanso_ejercicio_seg": primero["descanso_ejercicio_seg"],
            "descanso_ejercicio_str": primero["descanso_ejercicio_str"],
        }

    for idx, ej in enumerate(lista_ejercicios):
        bid = ej.get("bloque_id")
        tipo_item = ej.get("tipo_bloque", "estandar")
        es_metodo_unitario = tipo_item in ("emom", "tabata", "piramide")
        if bid is not None and (conteo_bloques.get(bid, 0) >= 2 or es_metodo_unitario):
            if bid in visitados:
                continue
            visitados.add(bid)
            indices = [i for i, item in enumerate(lista_ejercicios) if item.get("bloque_id") == bid]
            miembros = [lista_ejercicios[i] for i in indices]
            tipo_b = tipo_item if tipo_item != "estandar" else "circuito"
            bloques.append(_crear_bloque_tipado(tipo_b, bid, indices, miembros))
        elif es_metodo_unitario:
            bloques.append(_crear_bloque_tipado(tipo_item, None, [idx], [ej]))
        else:
            bloques.append(
                {
                    "tipo": "individual",
                    "bloque_id": None,
                    "bloque_nombre": "",
                    "config": {},
                    "etapas": [],
                    "indices": [idx],
                    "miembros": [ej],
                    "titulo": ej["nombre"],
                    "series_totales": ej["series_totales"],
                    "descanso_seg": ej["descanso_seg"],
                    "descanso_str": ej["descanso_str"],
                    "descanso_ejercicio_seg": ej["descanso_ejercicio_seg"],
                    "descanso_ejercicio_str": ej["descanso_ejercicio_str"],
                }
            )
    return bloques


def mostrar_entrenamiento_activo(
    page: ft.Page,
    dia: str,
    grupo: str,
    ejercicios_datos: list,
    abrir_menu,
    actualizar_pantalla,
    volver_a_inicio,
    restaurar_estado: bool = False,
    modalidad: str | None = None,
):
    actualizar_pantalla("entrenamiento_activo", (dia, grupo))
    escala = calcular_escala(page)
    usuario = base_datos.obtener_usuario_activo()
    usuario_id = usuario["id"] if usuario else None

    if not isinstance(getattr(page, "data", None), dict):
        page.data = {}

    estado_guardado = page.data.get("entrenamiento_activo")
    if (
        restaurar_estado
        and isinstance(estado_guardado, dict)
        and estado_guardado.get("activo")
    ):
        estado = estado_guardado
        modalidad_efectiva = _normalizar_modalidad_local(
            modalidad or estado.get("modalidad") or (usuario.get("modalidad") if usuario else None)
        )
        estado["modalidad"] = modalidad_efectiva
        lista_ejercicios = estado.get("lista_ejercicios") or _normalizar_ejercicios(
            ejercicios_datos
        )
        estado["lista_ejercicios"] = lista_ejercicios
        bloques = _construir_bloques_entrenamiento(lista_ejercicios)
        estado["bloques"] = bloques
        if len(estado.get("series_hechas", [])) != len(lista_ejercicios):
            estado["series_hechas"] = [0] * len(lista_ejercicios)
        estado["dia"] = dia
        estado["grupo"] = grupo
        if ejercicios_datos:
            estado["ejercicios_datos"] = list(ejercicios_datos)
        estado["volver_a_inicio"] = volver_a_inicio
        estado.setdefault("checklist_ronda", {})
        estado.setdefault("transicion_activa", False)
        estado.setdefault("transicion_siguiente_idx", None)
        estado.setdefault("transicion_siguiente_bloque_idx", None)
        estado.setdefault("transicion_seg_restantes", 0)
        estado.setdefault("transicion_seg_totales", 60)
        estado.setdefault("transicion_pausada", False)
        estado.setdefault("bucle_transicion_corriendo", False)
        estado.setdefault("transicion_token", 0)
        estado.setdefault("timestamp_fin", None)
        estado.setdefault("bucle_trabajo_corriendo", False)
        if not isinstance(estado.get("cronometro_trabajo"), dict):
            estado["cronometro_trabajo"] = {
                "activo": False,
                "pausado": False,
                "seg_restantes": 0,
                "seg_totales": 0,
                "timestamp_fin": None,
                "work_token": 0,
            }
        # Sincronizar bloque_idx con ejercicio_idx si hace falta
        if "bloque_idx" not in estado or not (0 <= estado["bloque_idx"] < len(bloques)):
            ej_idx_guardado = estado.get("ejercicio_idx", 0)
            b_encontrado = 0
            for bi, blq in enumerate(bloques):
                if ej_idx_guardado in blq["indices"]:
                    b_encontrado = bi
                    break
            estado["bloque_idx"] = b_encontrado
        estado["ejercicio_idx"] = bloques[estado["bloque_idx"]]["indices"][0]
    else:
        if isinstance(estado_guardado, dict):
            estado_guardado["activo"] = False
            estado_guardado["descanso_activo"] = False
            estado_guardado["bucle_descanso_corriendo"] = False
            estado_guardado["rest_token"] = estado_guardado.get("rest_token", 0) + 1
            estado_guardado["transicion_activa"] = False
            estado_guardado["bucle_transicion_corriendo"] = False
            estado_guardado["transicion_token"] = estado_guardado.get("transicion_token", 0) + 1
            cron_ant = estado_guardado.get("cronometro_trabajo")
            if isinstance(cron_ant, dict):
                cron_ant["activo"] = False
                cron_ant["work_token"] = cron_ant.get("work_token", 0) + 1

        modalidad_efectiva = _normalizar_modalidad_local(
            modalidad or (usuario.get("modalidad") if usuario else None)
        )
        lista_ejercicios = _normalizar_ejercicios(ejercicios_datos)
        bloques = _construir_bloques_entrenamiento(lista_ejercicios)
        tiempo_inicial_bloque = _tiempo_trabajo_bloque(bloques[0], lista_ejercicios)
        sonido_usr = (
            str(usuario.get("alarma_sonido") or base_datos.SONIDO_ALARMA_DEFECTO)
            if usuario
            else base_datos.SONIDO_ALARMA_DEFECTO
        )
        volumen_usr = (
            float(usuario.get("alarma_volumen"))
            if usuario and usuario.get("alarma_volumen") is not None
            else base_datos.VOLUMEN_ALARMA_DEFECTO
        )
        estado = {
            "activo": True,
            "dia": dia,
            "grupo": grupo,
            "modalidad": modalidad_efectiva,
            "ejercicios_datos": list(ejercicios_datos) if ejercicios_datos else [],
            "lista_ejercicios": lista_ejercicios,
            "bloques": bloques,
            "bloque_idx": 0,
            "volver_a_inicio": volver_a_inicio,
            "ejercicio_idx": bloques[0]["indices"][0],
            "series_hechas": [0] * len(lista_ejercicios),
            "checklist_ronda": {},
            "descanso_activo": False,
            "descanso_seg_restantes": 0,
            "descanso_seg_totales": 90,
            "descanso_pausado": False,
            "bucle_descanso_corriendo": False,
            "rest_token": 0,
            "transicion_activa": False,
            "transicion_siguiente_idx": None,
            "transicion_siguiente_bloque_idx": None,
            "transicion_seg_restantes": 0,
            "transicion_seg_totales": 60,
            "transicion_pausada": False,
            "bucle_transicion_corriendo": False,
            "transicion_token": 0,
            "timestamp_fin": None,
            "cronometro_trabajo": {
                "activo": False,
                "pausado": False,
                "seg_restantes": tiempo_inicial_bloque or 0,
                "seg_totales": tiempo_inicial_bloque or 0,
                "timestamp_fin": None,
                "work_token": 0,
            },
            "bucle_trabajo_corriendo": False,
            "alarma_sonido": sonido_usr,
            "alarma_volumen": volumen_usr,
            "entrenamiento_concluido": False,
            "tiempo_inicio": time.time(),
            "ui_callbacks": {
                "on_tick": lambda: None,
                "on_finish": lambda: None,
                "on_trans_tick": lambda: None,
                "on_trans_finish": lambda: None,
                "on_work_tick": lambda: None,
            },
        }
        page.data["entrenamiento_activo"] = estado

    etiquetas = obtener_etiquetas_modalidad(estado["modalidad"])
    tema = aplicar_tema_pagina(page, estado["modalidad"])
    COLOR_CIAN = str(tema["primario"])
    COLOR_FONDO = str(tema["sobre_primario"])
    COLOR_TARJETA = str(tema["tarjeta"])
    COLOR_TEXTO_SECUNDARIO = str(tema["texto_secundario"])
    COLOR_PRIMARIO_SUAVE = str(tema["primario_suave"])
    COLOR_PRIMARIO_BORDE = str(tema["primario_borde"])
    _asegurar_servicios_page(page)

    # Controles visuales reactivos
    barra_progreso = ft.ProgressBar(
        value=0.0,
        color=COLOR_CIAN,
        bgcolor="#14FFFFFF",
        height=10,
        border_radius=5,
    )
    texto_progreso_resumen = ft.Text(
        f"{etiquetas['series']}: 0 / 0 (0%)",
        color=COLOR_CIAN,
        size=round(13 * escala),
        weight=ft.FontWeight.BOLD,
    )
    texto_ejercicio_contador = ft.Text(
        f"EJERCICIO 1 DE {len(bloques)}",
        color="white",
        size=round(13 * escala),
        weight=ft.FontWeight.W_600,
    )

    texto_nombre_ejercicio = ft.Text(
        "",
        color="white",
        size=round(18 * escala),
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    badge_reps = ft.Text("", color=COLOR_CIAN, size=round(13 * escala), weight=ft.FontWeight.BOLD)
    badge_descanso = ft.Text("", color=COLOR_CIAN, size=round(13 * escala), weight=ft.FontWeight.BOLD)
    fila_chips_series = ft.Row(
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=8,
        wrap=True,
    )
    titulo_subseccion_series = ft.Text(
        "SERIES DEL EJERCICIO:",
        size=12,
        color=COLOR_TEXTO_SECUNDARIO,
        weight=ft.FontWeight.BOLD,
    )
    columna_checklist_circuito = ft.Column(
        spacing=6,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        visible=False,
    )

    # Panel Cronómetro de Trabajo (para bloques por tiempo)
    texto_reloj_trabajo = ft.Text(
        "00:00",
        size=round(26 * escala),
        color=COLOR_CIAN,
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    barra_trabajo = ft.ProgressBar(
        value=1.0,
        color=COLOR_CIAN,
        bgcolor="#14FFFFFF",
        height=6,
        border_radius=3,
    )
    texto_boton_trabajo = ft.Text(
        "▶ INICIAR CRONÓMETRO (00:45)",
        color=COLOR_CIAN,
        size=12,
        weight=ft.FontWeight.BOLD,
    )
    boton_trabajo_principal = ft.Container(
        content=texto_boton_trabajo,
        padding=ft.Padding(12, 8, 12, 8),
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=8,
        border=ft.Border.all(1, COLOR_CIAN),
        ink=True,
    )
    boton_trabajo_reiniciar = ft.Container(
        content=ft.Text("↺ REINICIAR", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(12, 8, 12, 8),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
        ink=True,
    )
    panel_cronometro_trabajo = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "CRONÓMETRO DE TRABAJO",
                    size=11,
                    color=COLOR_TEXTO_SECUNDARIO,
                    weight=ft.FontWeight.BOLD,
                ),
                texto_reloj_trabajo,
                barra_trabajo,
                ft.Row(
                    controls=[boton_trabajo_principal, boton_trabajo_reiniciar],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8,
                    wrap=True,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
        ),
        padding=12,
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=10,
        border=ft.Border.all(1, COLOR_PRIMARIO_BORDE),
        visible=False,
    )

    texto_boton_accion = ft.Text(
        "✓ COMPLETAR SERIE 1",
        color=COLOR_FONDO,
        weight=ft.FontWeight.BOLD,
        size=round(14 * escala),
    )
    boton_accion_principal = ft.Container(
        content=texto_boton_accion,
        bgcolor=COLOR_CIAN,
        border_radius=12,
        height=round(50 * escala),
        alignment=ft.Alignment(0, 0),
        ink=True,
    )

    # Panel de Temporizador de Descanso entre Series / Rondas
    texto_reloj_descanso = ft.Text(
        "01:30",
        size=round(36 * escala),
        color=COLOR_CIAN,
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    barra_descanso = ft.ProgressBar(
        value=1.0,
        color=COLOR_CIAN,
        bgcolor="#14FFFFFF",
        height=8,
        border_radius=4,
    )
    texto_estado_descanso = ft.Text(
        "DESCANSO ACTIVO",
        size=round(11 * escala),
        color=COLOR_TEXTO_SECUNDARIO,
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    boton_pausar_descanso = ft.Container(
        content=ft.Text("PAUSAR", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(12, 6, 12, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
    )
    boton_saltar_descanso = ft.Container(
        content=ft.Text("SALTAR", color=COLOR_CIAN, size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(12, 6, 12, 6),
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=8,
        border=ft.Border.all(1, COLOR_CIAN),
    )
    boton_mas_tiempo = ft.Container(
        content=ft.Text("+30s", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(12, 6, 12, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
    )

    tarjeta_descanso = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.TIMER_OUTLINED, color=COLOR_CIAN, size=18),
                        texto_estado_descanso,
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=6,
                ),
                texto_reloj_descanso,
                barra_descanso,
                ft.Row(
                    controls=[
                        boton_mas_tiempo,
                        boton_pausar_descanso,
                        boton_saltar_descanso,
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        padding=14,
        bgcolor=COLOR_TARJETA,
        border_radius=12,
        border=ft.Border.all(1.5, COLOR_CIAN),
        visible=False,
    )

    # Panel de Transición Editable Entre Ejercicios / Bloques
    texto_reloj_transicion = ft.Text(
        "01:00",
        size=round(34 * escala),
        color=COLOR_DORADO,
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    barra_transicion = ft.ProgressBar(
        value=1.0,
        color=COLOR_DORADO,
        bgcolor="#14FFFFFF",
        height=8,
        border_radius=4,
    )
    texto_preview_siguiente_titulo = ft.Text(
        "SIGUIENTE: ---",
        size=round(14 * escala),
        color="white",
        weight=ft.FontWeight.BOLD,
        text_align=ft.TextAlign.CENTER,
    )
    texto_preview_siguiente_detalle = ft.Text(
        "",
        size=round(12 * escala),
        color=COLOR_CIAN,
        text_align=ft.TextAlign.CENTER,
    )
    boton_trans_menos15 = ft.Container(
        content=ft.Text("-15s", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
        ink=True,
    )
    boton_trans_mas15 = ft.Container(
        content=ft.Text("+15s", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
        ink=True,
    )
    boton_trans_mas30 = ft.Container(
        content=ft.Text("+30s", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
        ink=True,
    )
    boton_trans_pausar = ft.Container(
        content=ft.Text("PAUSAR", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
        ink=True,
    )
    boton_ir_siguiente = ft.Container(
        content=ft.Text("IR AL SIGUIENTE ▶", color=COLOR_FONDO, size=13, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(16, 10, 16, 10),
        bgcolor=COLOR_DORADO,
        border_radius=10,
        alignment=ft.Alignment(0, 0),
        ink=True,
    )

    tarjeta_transicion = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "DESCANSO ENTRE EJERCICIOS",
                    size=round(12 * escala),
                    color=COLOR_DORADO,
                    weight=ft.FontWeight.BOLD,
                    text_align=ft.TextAlign.CENTER,
                ),
                texto_reloj_transicion,
                barra_transicion,
                ft.Container(
                    content=ft.Column(
                        controls=[
                            texto_preview_siguiente_titulo,
                            texto_preview_siguiente_detalle,
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=3,
                    ),
                    padding=10,
                    bgcolor="#14FFFFFF",
                    border_radius=8,
                ),
                ft.Row(
                    controls=[
                        boton_trans_menos15,
                        boton_trans_mas15,
                        boton_trans_mas30,
                        boton_trans_pausar,
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=6,
                    wrap=True,
                ),
                boton_ir_siguiente,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        padding=14,
        bgcolor=COLOR_TARJETA,
        border_radius=12,
        border=ft.Border.all(1.5, COLOR_DORADO),
        visible=False,
    )

    # Navegación entre ejercicios / bloques
    boton_ej_anterior = ft.Container(
        content=ft.Text("◀ ANTERIOR", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(14, 8, 14, 8),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
    )
    boton_ej_siguiente = ft.Container(
        content=ft.Text("SIGUIENTE ▶", color="white", size=12, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(14, 8, 14, 8),
        bgcolor="#14FFFFFF",
        border_radius=8,
        border=ft.Border.all(1, "#33FFFFFF"),
    )
    boton_concluir_entrenamiento = ft.Container(
        content=ft.Text(
            "★ FINALIZAR ENTRENAMIENTO",
            color=COLOR_CIAN,
            size=round(13 * escala),
            weight=ft.FontWeight.BOLD,
        ),
        padding=ft.Padding(16, 10, 16, 10),
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=10,
        border=ft.Border.all(1.5, COLOR_CIAN),
        alignment=ft.Alignment(0, 0),
    )

    def calcular_metricas():
        totales = sum(ej["series_totales"] for ej in lista_ejercicios)
        completadas = sum(estado["series_hechas"])
        porcentaje = (completadas / totales) if totales > 0 else 0.0
        return completadas, totales, min(1.0, porcentaje)

    def _rondas_hechas_bloque(bloque: dict) -> int:
        hechas = max(estado["series_hechas"][i] for i in bloque["indices"])
        return min(bloque["series_totales"], hechas)

    def _buscar_siguiente_bloque(b_actual: int) -> int | None:
        if b_actual + 1 < len(bloques):
            return b_actual + 1
        for bi, blq in enumerate(bloques):
            if bi != b_actual and _rondas_hechas_bloque(blq) < blq["series_totales"]:
                return bi
        return None

    def _actualizar_panel_trabajo_ui(tiempo_bloque: int | None):
        cron = estado["cronometro_trabajo"]
        if tiempo_bloque is None:
            panel_cronometro_trabajo.visible = False
            return
        panel_cronometro_trabajo.visible = True
        if cron.get("seg_totales", 0) <= 0:
            cron["seg_totales"] = tiempo_bloque
            cron["seg_restantes"] = tiempo_bloque
        restantes = max(0, int(cron.get("seg_restantes", tiempo_bloque)))
        totales_t = max(1, int(cron.get("seg_totales", tiempo_bloque)))
        texto_reloj_trabajo.value = formatear_tiempo(restantes)
        barra_trabajo.value = restantes / totales_t
        if cron.get("activo") and not cron.get("pausado"):
            texto_boton_trabajo.value = "⏸ PAUSAR CRONÓMETRO"
        elif cron.get("activo") and cron.get("pausado"):
            texto_boton_trabajo.value = "▶ REANUDAR CRONÓMETRO"
        else:
            texto_boton_trabajo.value = f"▶ INICIAR CRONÓMETRO ({formatear_tiempo(totales_t)})"

    def _actualizar_preview_transicion():
        sig_b_idx = estado.get("transicion_siguiente_bloque_idx")
        if sig_b_idx is None or not (0 <= sig_b_idx < len(bloques)):
            texto_preview_siguiente_titulo.value = "SIGUIENTE: ENTRENAMIENTO"
            texto_preview_siguiente_detalle.value = ""
            return
        blq_sig = bloques[sig_b_idx]
        if blq_sig["tipo"] in ("circuito", "emom", "tabata", "piramide"):
            nombres = " + ".join(m["nombre"] for m in blq_sig["miembros"])
            texto_preview_siguiente_titulo.value = f"SIGUIENTE: {blq_sig['titulo']} ({nombres})"
            texto_preview_siguiente_detalle.value = (
                f"{blq_sig['series_totales']} etapas · "
                f"{etiquetas['descanso']}: {blq_sig['descanso_str']}"
            )
        else:
            ej_sig = blq_sig["miembros"][0]
            texto_preview_siguiente_titulo.value = f"SIGUIENTE: {ej_sig['nombre']}"
            texto_preview_siguiente_detalle.value = (
                f"{blq_sig['series_totales']} {etiquetas['series']} · "
                f"{ej_sig['reps']} {etiquetas['repeticiones']}"
            )

    def _avanzar_etapa_bloque(bloque: dict, b_idx: int, descanso_siguiente_seg: int):
        etapas_antes = _rondas_hechas_bloque(bloque)
        if etapas_antes >= bloque["series_totales"]:
            return
        for m_idx in bloque["indices"]:
            estado["series_hechas"][m_idx] = min(
                estado["series_hechas"][m_idx] + 1,
                lista_ejercicios[m_idx]["series_totales"],
            )
        estado["checklist_ronda"] = {}

        completadas, totales, _ = calcular_metricas()
        etapas_ahora = _rondas_hechas_bloque(bloque)
        _reiniciar_estado_trabajo(_tiempo_trabajo_bloque(bloque, lista_ejercicios, estado))
        actualizar_ui()

        if completadas >= totales:
            saltar_descanso(actualizar=False)
            cancelar_transicion(actualizar=False)
            abrir_modal_rpe()
            return

        if etapas_ahora < bloque["series_totales"]:
            if descanso_siguiente_seg > 0:
                iniciar_descanso(descanso_siguiente_seg)
        else:
            sig_b = _buscar_siguiente_bloque(b_idx)
            if sig_b is not None:
                iniciar_transicion(sig_b, bloque["descanso_ejercicio_seg"])

    def al_completar_minuto_emom(_e=None):
        b_idx = estado.get("bloque_idx", 0)
        bloque = bloques[b_idx]
        cron = estado.get("cronometro_trabajo") or {}
        seg_rest = int(cron.get("seg_restantes", 0)) if cron.get("activo") else 0
        descanso_emom = seg_rest if 0 < seg_rest < 60 else 60
        _avanzar_etapa_bloque(bloque, b_idx, descanso_emom)

    def al_completar_intervalo_tabata(_e=None):
        b_idx = estado.get("bloque_idx", 0)
        bloque = bloques[b_idx]
        descanso_tabata = int((bloque.get("config") or {}).get("descanso_seg", 10))
        _avanzar_etapa_bloque(bloque, b_idx, descanso_tabata)

    def al_completar_nivel_piramide(_e=None):
        b_idx = estado.get("bloque_idx", 0)
        bloque = bloques[b_idx]
        descanso_niv = int((bloque.get("config") or {}).get("descanso_entre_niveles_seg", 45))
        _avanzar_etapa_bloque(bloque, b_idx, descanso_niv)

    def actualizar_ui():
        b_idx = max(0, min(len(bloques) - 1, estado.get("bloque_idx", 0)))
        estado["bloque_idx"] = b_idx
        bloque = bloques[b_idx]
        idx_primero = bloque["indices"][0]
        estado["ejercicio_idx"] = idx_primero

        # 1. Barra de progreso general
        completadas, totales, porcentaje = calcular_metricas()
        barra_progreso.value = porcentaje
        texto_progreso_resumen.value = (
            f"{etiquetas['series']}: {completadas} / {totales} ({int(porcentaje * 100)}%)"
        )

        tipo_b = bloque["tipo"]
        if tipo_b in ("circuito", "emom", "tabata", "piramide"):
            etapas_tot = bloque["series_totales"]
            etapas_hechas = _rondas_hechas_bloque(bloque)
            etapa_actual = min(etapas_hechas + 1, etapas_tot)
            cfg = bloque.get("config") or {}
            texto_ejercicio_contador.value = (
                f"BLOQUE {b_idx + 1} DE {len(bloques)} · {bloque['titulo']}"
            )

            if tipo_b == "emom":
                texto_nombre_ejercicio.value = (
                    f"{bloque['titulo']} · MINUTO {etapa_actual} DE {etapas_tot}"
                    if etapas_hechas < etapas_tot
                    else f"{bloque['titulo']} · COMPLETADO ({etapas_tot}/{etapas_tot})"
                )
                badge_reps.value = f"DURACIÓN: {cfg.get('duracion_minutos', etapas_tot)} MIN"
                badge_descanso.value = "DESCANSO: RESTO DEL MINUTO"
                titulo_subseccion_series.value = f"TAREA DEL MINUTO {etapa_actual}:"
                fila_chips_series.visible = False
                columna_checklist_circuito.visible = True
                columna_checklist_circuito.controls.clear()
                for m_idx in bloque["indices"]:
                    ej_m = lista_ejercicios[m_idx]
                    columna_checklist_circuito.controls.append(
                        ft.Container(
                            content=ft.Row(
                                controls=[
                                    ft.Text(
                                        ej_m["nombre"],
                                        color="white",
                                        size=round(13 * escala),
                                        weight=ft.FontWeight.W_600,
                                        expand=True,
                                    ),
                                    ft.Text(
                                        f"{ej_m['reps']} / MIN",
                                        color=COLOR_CIAN,
                                        size=round(12 * escala),
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            padding=ft.Padding(10, 8, 10, 8),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                        )
                    )
                etiqueta_boton = f"✓ COMPLETAR MINUTO {etapa_actual}"
                handler_etapa = al_completar_minuto_emom

            elif tipo_b == "tabata":
                trab = cfg.get("trabajo_seg", 20)
                desc_t = cfg.get("descanso_seg", 10)
                ej_turno = bloque["miembros"][(etapa_actual - 1) % len(bloque["miembros"])]
                texto_nombre_ejercicio.value = (
                    f"{bloque['titulo']} · INTERVALO {etapa_actual} DE {etapas_tot}"
                    if etapas_hechas < etapas_tot
                    else f"{bloque['titulo']} · COMPLETADO ({etapas_tot}/{etapas_tot})"
                )
                badge_reps.value = f"TRABAJO: {trab}s"
                badge_descanso.value = f"DESCANSO: {desc_t}s"
                titulo_subseccion_series.value = f"EJERCICIO INTERVALO {etapa_actual}:"
                fila_chips_series.visible = False
                columna_checklist_circuito.visible = True
                columna_checklist_circuito.controls.clear()
                columna_checklist_circuito.controls.append(
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Text(
                                    ej_turno["nombre"],
                                    color="white",
                                    size=round(14 * escala),
                                    weight=ft.FontWeight.BOLD,
                                    expand=True,
                                ),
                                ft.Text(
                                    f"{trab}s ON / {desc_t}s OFF",
                                    color=COLOR_CIAN,
                                    size=round(12 * escala),
                                    weight=ft.FontWeight.BOLD,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        padding=ft.Padding(10, 8, 10, 8),
                        bgcolor="#14FFFFFF",
                        border_radius=8,
                    )
                )
                etiqueta_boton = f"✓ COMPLETAR INTERVALO {etapa_actual}"
                handler_etapa = al_completar_intervalo_tabata

            elif tipo_b == "piramide":
                niveles = cfg.get("niveles") or [2, 4, 6, 8, 10, 8, 6, 4, 2]
                valor_niv = niveles[min(etapa_actual - 1, len(niveles) - 1)]
                es_estatico = any(m.get("tipo_objetivo") == "tiempo" for m in bloque["miembros"])
                unidad_niv = "SEG" if es_estatico else "REPS"
                texto_nombre_ejercicio.value = (
                    f"{bloque['titulo']} · NIVEL {etapa_actual} DE {etapas_tot}"
                    if etapas_hechas < etapas_tot
                    else f"{bloque['titulo']} · COMPLETADO ({etapas_tot}/{etapas_tot})"
                )
                badge_reps.value = f"NIVEL ACTUAL: {valor_niv} {unidad_niv}"
                badge_descanso.value = f"DESCANSO: {cfg.get('descanso_entre_niveles_seg', 45)} SEG"
                titulo_subseccion_series.value = "NIVELES DE LA PIRÁMIDE:"
                columna_checklist_circuito.visible = True
                columna_checklist_circuito.controls.clear()
                for m_idx in bloque["indices"]:
                    ej_m = lista_ejercicios[m_idx]
                    columna_checklist_circuito.controls.append(
                        ft.Container(
                            content=ft.Row(
                                controls=[
                                    ft.Text(
                                        ej_m["nombre"],
                                        color="white",
                                        size=round(13 * escala),
                                        weight=ft.FontWeight.W_600,
                                        expand=True,
                                    ),
                                    ft.Text(
                                        f"{valor_niv} {unidad_niv}",
                                        color=COLOR_CIAN,
                                        size=round(12 * escala),
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            padding=ft.Padding(10, 8, 10, 8),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                        )
                    )
                fila_chips_series.visible = True
                fila_chips_series.controls.clear()
                for n_idx, val_n in enumerate(niveles, start=1):
                    if n_idx <= etapas_hechas:
                        chip_p = ft.Container(
                            content=ft.Text(f"✓ {val_n}", color=COLOR_FONDO, size=11, weight=ft.FontWeight.BOLD),
                            padding=ft.Padding(8, 5, 8, 5),
                            bgcolor=COLOR_CIAN,
                            border_radius=8,
                        )
                    elif n_idx == etapas_hechas + 1:
                        chip_p = ft.Container(
                            content=ft.Text(f"▶ {val_n}", color=COLOR_CIAN, size=11, weight=ft.FontWeight.BOLD),
                            padding=ft.Padding(8, 5, 8, 5),
                            bgcolor=COLOR_PRIMARIO_SUAVE,
                            border_radius=8,
                            border=ft.Border.all(1.5, COLOR_CIAN),
                        )
                    else:
                        chip_p = ft.Container(
                            content=ft.Text(f"{val_n}", color=COLOR_TEXTO_SECUNDARIO, size=11),
                            padding=ft.Padding(8, 5, 8, 5),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                            border=ft.Border.all(1, "#33FFFFFF"),
                        )
                    fila_chips_series.controls.append(chip_p)

                etiqueta_boton = f"✓ COMPLETAR NIVEL {etapa_actual} ({valor_niv} {unidad_niv})"
                handler_etapa = al_completar_nivel_piramide

            else:
                texto_nombre_ejercicio.value = (
                    f"{bloque['titulo']} · RONDA {etapa_actual} DE {etapas_tot}"
                    if etapas_hechas < etapas_tot
                    else f"{bloque['titulo']} · COMPLETADO ({etapas_tot}/{etapas_tot})"
                )
                badge_reps.value = f"{etiquetas['series']}: {etapas_tot}"
                badge_descanso.value = f"{etiquetas['descanso']} RONDA: {bloque['descanso_str']}"

                titulo_subseccion_series.value = f"CHECKLIST RONDA {etapa_actual}:"
                fila_chips_series.visible = False
                columna_checklist_circuito.visible = True
                columna_checklist_circuito.controls.clear()

                checklist = estado.get("checklist_ronda") or {}
                for m_idx in bloque["indices"]:
                    ej_m = lista_ejercicios[m_idx]
                    ya_completo = estado["series_hechas"][m_idx] >= ej_m["series_totales"]
                    marcado = bool(
                        checklist.get(m_idx, checklist.get(str(m_idx), False)) or ya_completo
                    )
                    sufijo = " ✓" if ya_completo else ""
                    cb = ft.Checkbox(
                        label=f"{ej_m['nombre']} ({ej_m['reps']} {etiquetas['repeticiones']}){sufijo}",
                        value=marcado,
                        active_color=COLOR_CIAN,
                        check_color=COLOR_FONDO,
                        label_style=ft.TextStyle(color="white", size=round(13 * escala)),
                        on_change=lambda e, idx_m=m_idx: al_marcar_checklist(idx_m, e),
                    )
                    columna_checklist_circuito.controls.append(
                        ft.Container(
                            content=cb,
                            padding=ft.Padding(8, 4, 8, 4),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                        )
                    )
                etiqueta_boton = f"✓ COMPLETAR RONDA {etapa_actual}"
                handler_etapa = al_completar_ronda

            if etapas_hechas < etapas_tot:
                texto_boton_accion.value = etiqueta_boton
                texto_boton_accion.color = COLOR_FONDO
                boton_accion_principal.bgcolor = COLOR_CIAN
                boton_accion_principal.border = None
                boton_accion_principal.on_click = handler_etapa
            else:
                if b_idx < len(bloques) - 1:
                    texto_boton_accion.value = "✓ BLOQUE LISTO - SIGUIENTE ▶"
                    texto_boton_accion.color = COLOR_CIAN
                    boton_accion_principal.bgcolor = COLOR_PRIMARIO_SUAVE
                    boton_accion_principal.border = ft.Border.all(1.5, COLOR_CIAN)
                    boton_accion_principal.on_click = lambda _: cambiar_bloque(b_idx + 1)
                else:
                    texto_boton_accion.value = "★ TODOS LOS EJERCICIOS COMPLETADOS"
                    texto_boton_accion.color = COLOR_CIAN
                    boton_accion_principal.bgcolor = COLOR_PRIMARIO_SUAVE
                    boton_accion_principal.border = ft.Border.all(1.5, COLOR_CIAN)
                    boton_accion_principal.on_click = lambda _: abrir_modal_rpe()
        else:
            ej_actual = lista_ejercicios[idx_primero]
            series_hechas_ej = estado["series_hechas"][idx_primero]
            series_tot_ej = ej_actual["series_totales"]

            texto_ejercicio_contador.value = f"EJERCICIO {b_idx + 1} DE {len(bloques)}"
            texto_nombre_ejercicio.value = ej_actual["nombre"]
            badge_reps.value = f"OBJETIVO: {ej_actual['reps']} {etiquetas['repeticiones']}"
            badge_descanso.value = f"{etiquetas['descanso']}: {ej_actual['descanso_str']}"

            titulo_subseccion_series.value = f"{etiquetas['series']} DEL EJERCICIO:"
            columna_checklist_circuito.visible = False
            fila_chips_series.visible = True
            fila_chips_series.controls.clear()
            for s in range(1, series_tot_ej + 1):
                if s <= series_hechas_ej:
                    chip = ft.Container(
                        content=ft.Text(f"✓ Serie {s}", color=COLOR_FONDO, size=11, weight=ft.FontWeight.BOLD),
                        padding=ft.Padding(10, 6, 10, 6),
                        bgcolor=COLOR_CIAN,
                        border_radius=8,
                        border=ft.Border.all(1, COLOR_CIAN),
                    )
                elif s == series_hechas_ej + 1:
                    chip = ft.Container(
                        content=ft.Text(f"▶ Serie {s}", color=COLOR_CIAN, size=11, weight=ft.FontWeight.BOLD),
                        padding=ft.Padding(10, 6, 10, 6),
                        bgcolor=COLOR_PRIMARIO_SUAVE,
                        border_radius=8,
                        border=ft.Border.all(1.5, COLOR_CIAN),
                    )
                else:
                    chip = ft.Container(
                        content=ft.Text(f"Serie {s}", color=COLOR_TEXTO_SECUNDARIO, size=11),
                        padding=ft.Padding(10, 6, 10, 6),
                        bgcolor="#14FFFFFF",
                        border_radius=8,
                        border=ft.Border.all(1, "#33FFFFFF"),
                    )
                fila_chips_series.controls.append(chip)

            if series_hechas_ej < series_tot_ej:
                sig_serie = series_hechas_ej + 1
                texto_boton_accion.value = f"✓ COMPLETAR SERIE {sig_serie}"
                texto_boton_accion.color = COLOR_FONDO
                boton_accion_principal.bgcolor = COLOR_CIAN
                boton_accion_principal.border = None
                boton_accion_principal.on_click = al_completar_serie
            else:
                if b_idx < len(bloques) - 1:
                    texto_boton_accion.value = "✓ EJERCICIO LISTO - SIGUIENTE ▶"
                    texto_boton_accion.color = COLOR_CIAN
                    boton_accion_principal.bgcolor = COLOR_PRIMARIO_SUAVE
                    boton_accion_principal.border = ft.Border.all(1.5, COLOR_CIAN)
                    boton_accion_principal.on_click = lambda _: cambiar_bloque(b_idx + 1)
                else:
                    texto_boton_accion.value = "★ TODOS LOS EJERCICIOS COMPLETADOS"
                    texto_boton_accion.color = COLOR_CIAN
                    boton_accion_principal.bgcolor = COLOR_PRIMARIO_SUAVE
                    boton_accion_principal.border = ft.Border.all(1.5, COLOR_CIAN)
                    boton_accion_principal.on_click = lambda _: abrir_modal_rpe()

        # Cronómetro de trabajo
        tiempo_bloque = _tiempo_trabajo_bloque(bloque, lista_ejercicios, estado)
        _actualizar_panel_trabajo_ui(tiempo_bloque)

        # Estado de botones anterior / siguiente
        boton_ej_anterior.opacity = 1.0 if b_idx > 0 else 0.35
        boton_ej_anterior.on_click = (lambda _: cambiar_bloque(b_idx - 1)) if b_idx > 0 else None

        boton_ej_siguiente.opacity = 1.0 if b_idx < len(bloques) - 1 else 0.35
        boton_ej_siguiente.on_click = (
            (lambda _: cambiar_bloque(b_idx + 1)) if b_idx < len(bloques) - 1 else None
        )

        page.update()

    # --- Lógica del Temporizador de Descanso entre Series / Rondas ---
    def al_actualizar_tick_descanso():
        restantes = max(0, estado.get("descanso_seg_restantes", 0))
        totales = max(1, estado.get("descanso_seg_totales", 90))
        if restantes <= 0:
            texto_reloj_descanso.value = "¡A ENTRENAR!"
            texto_reloj_descanso.color = COLOR_CIAN
            barra_descanso.value = 0.0
        else:
            texto_reloj_descanso.value = formatear_tiempo(restantes)
            texto_reloj_descanso.color = COLOR_CIAN
            barra_descanso.value = restantes / totales
        page.update()

    def al_finalizar_descanso():
        tarjeta_descanso.visible = False
        page.update()

    # --- Lógica del Temporizador de Transición entre Ejercicios ---
    def al_actualizar_tick_transicion():
        restantes = max(0, estado.get("transicion_seg_restantes", 0))
        totales = max(1, estado.get("transicion_seg_totales", 60))
        texto_reloj_transicion.value = formatear_tiempo(restantes)
        barra_transicion.value = restantes / totales if restantes > 0 else 0.0
        _actualizar_preview_transicion()
        page.update()

    def al_actualizar_tick_trabajo():
        cron = estado["cronometro_trabajo"]
        restantes = max(0, int(cron.get("seg_restantes", 0)))
        totales = max(1, int(cron.get("seg_totales", 1)))
        texto_reloj_trabajo.value = formatear_tiempo(restantes)
        barra_trabajo.value = restantes / totales if restantes > 0 else 0.0
        if cron.get("activo") and not cron.get("pausado"):
            texto_boton_trabajo.value = "⏸ PAUSAR CRONÓMETRO"
        elif cron.get("activo") and cron.get("pausado"):
            texto_boton_trabajo.value = "▶ REANUDAR CRONÓMETRO"
        else:
            texto_boton_trabajo.value = f"▶ INICIAR CRONÓMETRO ({formatear_tiempo(totales)})"
        page.update()

    estado["ui_callbacks"] = {
        "on_tick": al_actualizar_tick_descanso,
        "on_finish": al_finalizar_descanso,
        "on_trans_tick": al_actualizar_tick_transicion,
        "on_trans_finish": lambda: _concluir_transicion_y_avanzar(),
        "on_work_tick": al_actualizar_tick_trabajo,
    }

    if estado.get("descanso_activo"):
        restantes_init = max(0, estado.get("descanso_seg_restantes", 0))
        totales_init = max(1, estado.get("descanso_seg_totales", 90))
        texto_reloj_descanso.value = formatear_tiempo(restantes_init)
        texto_reloj_descanso.color = COLOR_CIAN
        barra_descanso.value = restantes_init / totales_init
        tarjeta_descanso.visible = True
        boton_pausar_descanso.content.value = (
            "REANUDAR" if estado.get("descanso_pausado") else "PAUSAR"
        )

    if estado.get("transicion_activa"):
        restantes_t = max(0, estado.get("transicion_seg_restantes", 0))
        totales_t = max(1, estado.get("transicion_seg_totales", 60))
        texto_reloj_transicion.value = formatear_tiempo(restantes_t)
        barra_transicion.value = restantes_t / totales_t
        _actualizar_preview_transicion()
        tarjeta_transicion.visible = True
        boton_trans_pausar.content.value = (
            "REANUDAR" if estado.get("transicion_pausada") else "PAUSAR"
        )

    async def bucle_descanso(token_actual: int):
        estado["bucle_descanso_corriendo"] = True
        try:
            while (
                estado.get("activo")
                and estado.get("descanso_activo")
                and estado.get("rest_token") == token_actual
                and estado.get("descanso_seg_restantes", 0) > 0
            ):
                await asyncio.sleep(1)
                if not (
                    estado.get("activo")
                    and estado.get("descanso_activo")
                    and estado.get("rest_token") == token_actual
                ):
                    break
                if not estado.get("descanso_pausado"):
                    if estado.get("timestamp_fin") is not None:
                        estado["descanso_seg_restantes"] = calcular_segundos_restantes(
                            estado["timestamp_fin"]
                        )
                    else:
                        estado["descanso_seg_restantes"] = max(
                            0, estado.get("descanso_seg_restantes", 0) - 1
                        )
                    estado["ui_callbacks"]["on_tick"]()

            if (
                estado.get("activo")
                and estado.get("descanso_activo")
                and estado.get("rest_token") == token_actual
                and estado.get("descanso_seg_restantes", 0) <= 0
            ):
                estado["descanso_activo"] = False
                estado["timestamp_fin"] = None
                estado["ui_callbacks"]["on_tick"]()
                if not (
                    estado.get("activo")
                    and estado.get("rest_token") == token_actual
                ):
                    return
                await _activar_alarma_completa(page, estado)
                await cancelar_notificaciones_activas(page)
                _mostrar_snackbar(
                    page,
                    ft.SnackBar(
                        content=ft.Text(
                            "¡Tiempo de descanso cumplido! A por la siguiente serie 🔥",
                            color=COLOR_FONDO,
                            weight=ft.FontWeight.BOLD,
                        ),
                        bgcolor=COLOR_CIAN,
                        duration=3000,
                    ),
                )
                await asyncio.sleep(1.8)
                if (
                    estado.get("activo")
                    and estado.get("rest_token") == token_actual
                    and not estado.get("descanso_activo")
                ):
                    estado["ui_callbacks"]["on_finish"]()
        finally:
            if estado.get("rest_token") == token_actual:
                estado["bucle_descanso_corriendo"] = False

    def iniciar_descanso(segundos: int):
        cancelar_transicion(actualizar=False)
        estado["rest_token"] = estado.get("rest_token", 0) + 1
        token_nuevo = estado["rest_token"]
        estado["descanso_seg_totales"] = max(1, int(segundos))
        estado["descanso_seg_restantes"] = estado["descanso_seg_totales"]
        estado["descanso_activo"] = True
        estado["descanso_pausado"] = False
        estado["timestamp_fin"] = time.time() + estado["descanso_seg_totales"]
        texto_reloj_descanso.value = formatear_tiempo(estado["descanso_seg_restantes"])
        texto_reloj_descanso.color = COLOR_CIAN
        barra_descanso.value = 1.0
        tarjeta_descanso.visible = True
        boton_pausar_descanso.content.value = "PAUSAR"
        page.update()

        page.run_task(bucle_descanso, token_nuevo)

    def pausar_o_reanudar_descanso(_e=None):
        if not estado["descanso_activo"]:
            return
        estado["descanso_pausado"] = not estado["descanso_pausado"]
        if estado["descanso_pausado"]:
            estado["timestamp_fin"] = None
        else:
            estado["timestamp_fin"] = time.time() + max(0, estado["descanso_seg_restantes"])
        boton_pausar_descanso.content.value = "REANUDAR" if estado["descanso_pausado"] else "PAUSAR"
        page.update()

    def saltar_descanso(_e=None, actualizar: bool = True):
        estado["descanso_activo"] = False
        estado["rest_token"] = estado.get("rest_token", 0) + 1
        estado["bucle_descanso_corriendo"] = False
        if not estado.get("transicion_activa"):
            estado["timestamp_fin"] = None
        tarjeta_descanso.visible = False
        _programar_cancelacion_notificaciones(page)
        if actualizar:
            page.update()

    def agregar_tiempo_descanso(_e=None):
        if not estado["descanso_activo"]:
            return
        estado["descanso_seg_restantes"] += 30
        estado["descanso_seg_totales"] += 30
        if not estado.get("descanso_pausado"):
            estado["timestamp_fin"] = time.time() + estado["descanso_seg_restantes"]
        texto_reloj_descanso.value = formatear_tiempo(estado["descanso_seg_restantes"])
        barra_descanso.value = (
            estado["descanso_seg_restantes"] / max(1, estado["descanso_seg_totales"])
        )
        page.update()

    boton_pausar_descanso.on_click = pausar_o_reanudar_descanso
    boton_saltar_descanso.on_click = lambda e: saltar_descanso(e, True)
    boton_mas_tiempo.on_click = agregar_tiempo_descanso

    # --- Transición entre ejercicios ---
    def cancelar_transicion(actualizar: bool = True):
        estado["transicion_activa"] = False
        estado["transicion_token"] = estado.get("transicion_token", 0) + 1
        estado["bucle_transicion_corriendo"] = False
        if not estado.get("descanso_activo"):
            estado["timestamp_fin"] = None
        tarjeta_transicion.visible = False
        _programar_cancelacion_notificaciones(page)
        if actualizar:
            page.update()

    def _concluir_transicion_y_avanzar():
        sig_b = estado.get("transicion_siguiente_bloque_idx")
        cancelar_transicion(actualizar=False)
        if sig_b is not None and 0 <= sig_b < len(bloques):
            cambiar_bloque(sig_b)
        else:
            page.update()

    async def bucle_transicion(token_actual: int):
        estado["bucle_transicion_corriendo"] = True
        try:
            while (
                estado.get("activo")
                and estado.get("transicion_activa")
                and estado.get("transicion_token") == token_actual
                and estado.get("transicion_seg_restantes", 0) > 0
            ):
                await asyncio.sleep(1)
                if not (
                    estado.get("activo")
                    and estado.get("transicion_activa")
                    and estado.get("transicion_token") == token_actual
                ):
                    break
                if not estado.get("transicion_pausada"):
                    if estado.get("timestamp_fin") is not None:
                        estado["transicion_seg_restantes"] = calcular_segundos_restantes(
                            estado["timestamp_fin"]
                        )
                    else:
                        estado["transicion_seg_restantes"] = max(
                            0, estado.get("transicion_seg_restantes", 0) - 1
                        )
                    estado["ui_callbacks"]["on_trans_tick"]()

            if (
                estado.get("activo")
                and estado.get("transicion_activa")
                and estado.get("transicion_token") == token_actual
                and estado.get("transicion_seg_restantes", 0) <= 0
            ):
                await _activar_alarma_completa(page, estado)
                await cancelar_notificaciones_activas(page)
                if (
                    estado.get("activo")
                    and estado.get("transicion_activa")
                    and estado.get("transicion_token") == token_actual
                ):
                    _concluir_transicion_y_avanzar()
        finally:
            if estado.get("transicion_token") == token_actual:
                estado["bucle_transicion_corriendo"] = False

    def iniciar_transicion(siguiente_bloque_idx: int, segundos: int):
        saltar_descanso(actualizar=False)
        _detener_cronometro_trabajo()
        if segundos <= 0:
            cambiar_bloque(siguiente_bloque_idx)
            return
        estado["transicion_token"] = estado.get("transicion_token", 0) + 1
        token_nuevo = estado["transicion_token"]
        estado["transicion_activa"] = True
        estado["transicion_pausada"] = False
        estado["transicion_siguiente_bloque_idx"] = siguiente_bloque_idx
        estado["transicion_siguiente_idx"] = bloques[siguiente_bloque_idx]["indices"][0]
        estado["transicion_seg_totales"] = int(segundos)
        estado["transicion_seg_restantes"] = int(segundos)
        estado["timestamp_fin"] = time.time() + int(segundos)
        texto_reloj_transicion.value = formatear_tiempo(int(segundos))
        barra_transicion.value = 1.0
        _actualizar_preview_transicion()
        tarjeta_transicion.visible = True
        boton_trans_pausar.content.value = "PAUSAR"
        page.update()

        page.run_task(bucle_transicion, token_nuevo)

    def ajustar_transicion(delta: int):
        if not estado.get("transicion_activa"):
            return
        nuevos_seg = max(0, int(estado.get("transicion_seg_restantes", 0)) + delta)
        if nuevos_seg <= 0:
            estado["transicion_seg_restantes"] = 0
            estado["timestamp_fin"] = time.time()
            page.run_task(_activar_alarma_completa, page, estado)
            _concluir_transicion_y_avanzar()
            return
        estado["transicion_seg_restantes"] = nuevos_seg
        if nuevos_seg > estado.get("transicion_seg_totales", 0) or delta > 0:
            estado["transicion_seg_totales"] = max(
                nuevos_seg, estado.get("transicion_seg_totales", 0) + max(0, delta)
            )
        if not estado.get("transicion_pausada"):
            estado["timestamp_fin"] = time.time() + nuevos_seg
        al_actualizar_tick_transicion()

    def pausar_o_reanudar_transicion(_e=None):
        if not estado.get("transicion_activa"):
            return
        estado["transicion_pausada"] = not estado.get("transicion_pausada")
        if estado["transicion_pausada"]:
            estado["timestamp_fin"] = None
        else:
            estado["timestamp_fin"] = time.time() + max(
                0, estado.get("transicion_seg_restantes", 0)
            )
        boton_trans_pausar.content.value = (
            "REANUDAR" if estado["transicion_pausada"] else "PAUSAR"
        )
        page.update()

    boton_trans_menos15.on_click = lambda _e: ajustar_transicion(-15)
    boton_trans_mas15.on_click = lambda _e: ajustar_transicion(15)
    boton_trans_mas30.on_click = lambda _e: ajustar_transicion(30)
    boton_trans_pausar.on_click = pausar_o_reanudar_transicion
    boton_ir_siguiente.on_click = lambda _e: _concluir_transicion_y_avanzar()

    # --- Cronómetro de Trabajo para Bloques por Tiempo ---
    def _detener_cronometro_trabajo():
        cron = estado.get("cronometro_trabajo")
        if isinstance(cron, dict):
            cron["activo"] = False
            cron["pausado"] = False
            cron["timestamp_fin"] = None
            cron["work_token"] = cron.get("work_token", 0) + 1
        estado["bucle_trabajo_corriendo"] = False

    def _reiniciar_estado_trabajo(tiempo_seg: int | None):
        _detener_cronometro_trabajo()
        cron = estado["cronometro_trabajo"]
        cron["seg_totales"] = tiempo_seg or 0
        cron["seg_restantes"] = tiempo_seg or 0

    async def bucle_trabajo(token_actual: int):
        estado["bucle_trabajo_corriendo"] = True
        cron = estado["cronometro_trabajo"]
        try:
            while (
                estado.get("activo")
                and cron.get("activo")
                and cron.get("work_token") == token_actual
                and cron.get("seg_restantes", 0) > 0
            ):
                await asyncio.sleep(1)
                if not (
                    estado.get("activo")
                    and cron.get("activo")
                    and cron.get("work_token") == token_actual
                ):
                    break
                if not cron.get("pausado"):
                    if cron.get("timestamp_fin") is not None:
                        cron["seg_restantes"] = calcular_segundos_restantes(
                            cron["timestamp_fin"]
                        )
                    else:
                        cron["seg_restantes"] = max(0, cron.get("seg_restantes", 0) - 1)
                    estado["ui_callbacks"]["on_work_tick"]()

            if (
                estado.get("activo")
                and cron.get("activo")
                and cron.get("work_token") == token_actual
                and cron.get("seg_restantes", 0) <= 0
            ):
                cron["activo"] = False
                cron["pausado"] = False
                cron["timestamp_fin"] = None
                estado["ui_callbacks"]["on_work_tick"]()
                await _activar_alarma_completa(page, estado)
                await cancelar_notificaciones_activas(page)
                _mostrar_snackbar(
                    page,
                    ft.SnackBar(
                        content=ft.Text(
                            "¡Tiempo de trabajo completado! 🔥",
                            color=COLOR_FONDO,
                            weight=ft.FontWeight.BOLD,
                        ),
                        bgcolor=COLOR_CIAN,
                        duration=3000,
                    ),
                )
        finally:
            if cron.get("work_token") == token_actual:
                estado["bucle_trabajo_corriendo"] = False

    def al_click_trabajo_principal(_e=None):
        bloque = bloques[estado.get("bloque_idx", 0)]
        tiempo_bloque = _tiempo_trabajo_bloque(bloque, lista_ejercicios, estado)
        if tiempo_bloque is None:
            return
        cron = estado["cronometro_trabajo"]
        if not cron.get("activo"):
            cron["work_token"] = cron.get("work_token", 0) + 1
            cron["seg_totales"] = tiempo_bloque
            cron["seg_restantes"] = (
                cron["seg_restantes"] if cron.get("seg_restantes", 0) > 0 else tiempo_bloque
            )
            cron["activo"] = True
            cron["pausado"] = False
            cron["timestamp_fin"] = time.time() + cron["seg_restantes"]
            al_actualizar_tick_trabajo()
            page.run_task(bucle_trabajo, cron["work_token"])
        else:
            cron["pausado"] = not cron.get("pausado", False)
            if cron["pausado"]:
                cron["timestamp_fin"] = None
            else:
                cron["timestamp_fin"] = time.time() + max(0, cron.get("seg_restantes", 0))
            al_actualizar_tick_trabajo()

    def al_reiniciar_trabajo(_e=None):
        bloque = bloques[estado.get("bloque_idx", 0)]
        tiempo_bloque = _tiempo_trabajo_bloque(bloque, lista_ejercicios, estado)
        _reiniciar_estado_trabajo(tiempo_bloque)
        al_actualizar_tick_trabajo()

    boton_trabajo_principal.on_click = al_click_trabajo_principal
    boton_trabajo_reiniciar.on_click = al_reiniciar_trabajo

    # --- Acciones de Entrenamiento ---
    def cambiar_bloque(nuevo_b_idx: int):
        if 0 <= nuevo_b_idx < len(bloques):
            estado["bloque_idx"] = nuevo_b_idx
            estado["ejercicio_idx"] = bloques[nuevo_b_idx]["indices"][0]
            estado["checklist_ronda"] = {}
            saltar_descanso(actualizar=False)
            cancelar_transicion(actualizar=False)
            _reiniciar_estado_trabajo(
                _tiempo_trabajo_bloque(bloques[nuevo_b_idx], lista_ejercicios, estado)
            )
            actualizar_ui()

    def cambiar_ejercicio(nuevo_idx: int):
        for bi, blq in enumerate(bloques):
            if nuevo_idx in blq["indices"]:
                cambiar_bloque(bi)
                return

    def al_marcar_checklist(member_idx: int, e):
        checklist = estado.setdefault("checklist_ronda", {})
        valor = getattr(e, "data", None)
        if valor is None and getattr(e, "control", None) is not None:
            valor = e.control.value
        if isinstance(valor, str):
            valor = valor.lower() == "true"
        checklist[member_idx] = bool(valor)
        page.update()

    def al_completar_serie(_e=None):
        b_idx = estado.get("bloque_idx", 0)
        bloque = bloques[b_idx]
        idx = bloque["indices"][0]
        ej = lista_ejercicios[idx]
        if estado["series_hechas"][idx] < ej["series_totales"]:
            estado["series_hechas"][idx] += 1
            completadas, totales, _ = calcular_metricas()
            actualizar_ui()

            if completadas >= totales:
                saltar_descanso(actualizar=False)
                cancelar_transicion(actualizar=False)
                abrir_modal_rpe()
                return

            if estado["series_hechas"][idx] < ej["series_totales"]:
                iniciar_descanso(ej["descanso_seg"])
            else:
                sig_b = _buscar_siguiente_bloque(b_idx)
                if sig_b is not None:
                    iniciar_transicion(sig_b, bloque["descanso_ejercicio_seg"])

    def al_completar_ronda(_e=None):
        b_idx = estado.get("bloque_idx", 0)
        bloque = bloques[b_idx]
        rondas_antes = _rondas_hechas_bloque(bloque)
        if rondas_antes >= bloque["series_totales"]:
            return

        for m_idx in bloque["indices"]:
            estado["series_hechas"][m_idx] = min(
                estado["series_hechas"][m_idx] + 1,
                lista_ejercicios[m_idx]["series_totales"],
            )
        estado["checklist_ronda"] = {}

        completadas, totales, _ = calcular_metricas()
        rondas_ahora = _rondas_hechas_bloque(bloque)
        actualizar_ui()

        if completadas >= totales:
            saltar_descanso(actualizar=False)
            cancelar_transicion(actualizar=False)
            abrir_modal_rpe()
            return

        if rondas_ahora < bloque["series_totales"]:
            iniciar_descanso(bloque["descanso_seg"])
        else:
            sig_b = _buscar_siguiente_bloque(b_idx)
            if sig_b is not None:
                iniciar_transicion(sig_b, bloque["descanso_ejercicio_seg"])

    # --- Modal de Configuración de Mini Alarma ---
    def abrir_modal_alarma(_e=None):
        sonido_actual, volumen_actual = _obtener_config_alarma_actual(estado)
        sel = {"sonido": sonido_actual, "volumen": volumen_actual}

        texto_tono_actual = ft.Text(
            f"Tono seleccionado: {Path(sel['sonido']).name if ('/' in sel['sonido'] or chr(92) in sel['sonido']) else sel['sonido']}",
            color=COLOR_CIAN,
            size=12,
            weight=ft.FontWeight.BOLD,
            text_align=ft.TextAlign.CENTER,
        )
        texto_volumen = ft.Text(
            f"Volumen: {int(round(sel['volumen'] * 100))}%",
            color="white",
            size=12,
            weight=ft.FontWeight.W_600,
        )

        chips_tonos: dict[str, ft.Container] = {}

        def _refrescar_chips_tonos():
            nombre_mostrar = (
                Path(sel["sonido"]).name
                if ("/" in sel["sonido"] or "\\" in sel["sonido"])
                else sel["sonido"]
            )
            texto_tono_actual.value = f"Tono seleccionado: {nombre_mostrar}"
            for nombre_preset, chip in chips_tonos.items():
                activo = sel["sonido"] == nombre_preset
                chip.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                chip.border = ft.Border.all(1.5, COLOR_CIAN if activo else "#33FFFFFF")
                chip.content.color = COLOR_FONDO if activo else "white"

        def seleccionar_preset(nombre_preset: str):
            sel["sonido"] = nombre_preset
            _refrescar_chips_tonos()
            page.update()

        for preset in SONIDOS_PRESET:
            activo = sel["sonido"] == preset
            chip = ft.Container(
                content=ft.Text(
                    preset,
                    color=COLOR_FONDO if activo else "white",
                    size=11,
                    weight=ft.FontWeight.BOLD,
                ),
                padding=ft.Padding(10, 6, 10, 6),
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#33FFFFFF"),
                ink=True,
                on_click=lambda _, p=preset: seleccionar_preset(p),
            )
            chips_tonos[preset] = chip

        async def elegir_tono_personalizado(_e2=None):
            picker = crear_file_picker(page)
            res = picker.pick_files(
                dialog_title="Selecciona un tono de alarma",
                file_type=ft.FilePickerFileType.AUDIO,
                with_data=True,
            )
            archivos = await res if inspect.isawaitable(res) else res
            if not archivos:
                return
            archivo = archivos[0]
            ruta_local = getattr(archivo, "path", None)
            datos_bytes = getattr(archivo, "bytes", None)
            if ruta_local:
                sel["sonido"] = str(ruta_local)
                _refrescar_chips_tonos()
                page.update()
            elif datos_bytes:
                nombre_limpio = Path(
                    getattr(archivo, "name", None) or "tono_personalizado.wav"
                ).name
                dir_custom = base_datos.obtener_ruta_bd().parent / "sonidos_custom"
                dir_custom.mkdir(parents=True, exist_ok=True)
                destino = dir_custom / nombre_limpio
                destino.write_bytes(datos_bytes)
                sel["sonido"] = str(destino)
                _refrescar_chips_tonos()
                page.update()
            else:
                _mostrar_snackbar(
                    page,
                    ft.SnackBar(
                        content=ft.Text(
                            "No se pudo acceder al archivo de audio seleccionado.",
                            color="white",
                            weight=ft.FontWeight.BOLD,
                        ),
                        bgcolor=COLOR_ROJO,
                        duration=3000,
                    ),
                )

        def al_cambiar_volumen(e):
            val = getattr(e, "data", None)
            if val is None and getattr(e, "control", None) is not None:
                val = e.control.value
            try:
                sel["volumen"] = max(0.0, min(1.0, float(val)))
            except (TypeError, ValueError):
                return
            texto_volumen.value = f"Volumen: {int(round(sel['volumen'] * 100))}%"
            page.update()

        slider_volumen = ft.Slider(
            min=0.0,
            max=1.0,
            divisions=10,
            value=sel["volumen"],
            active_color=COLOR_CIAN,
            inactive_color="#33FFFFFF",
            on_change=al_cambiar_volumen,
        )

        async def probar_alarma(_e2=None):
            try:
                vol_actual = max(0.0, min(1.0, float(slider_volumen.value)))
            except (TypeError, ValueError):
                vol_actual = sel["volumen"]
            sel["volumen"] = vol_actual
            await reproducir_alarma(page, resolver_ruta_audio(sel["sonido"]), vol_actual)
            await disparar_haptica(page)

        def cerrar_modal_alarma(_e2=None):
            page.overlay.clear()
            page.update()

        def guardar_alarma(_e2=None):
            try:
                vol_actual = max(0.0, min(1.0, float(slider_volumen.value)))
            except (TypeError, ValueError):
                vol_actual = sel["volumen"]
            sel["volumen"] = vol_actual
            estado["alarma_sonido"] = sel["sonido"]
            estado["alarma_volumen"] = vol_actual
            if usuario_id is not None:
                base_datos.actualizar_configuracion_alarma(
                    sel["sonido"], vol_actual, usuario_id=usuario_id
                )
            elif base_datos.obtener_usuario_activo():
                base_datos.actualizar_configuracion_alarma(sel["sonido"], vol_actual)
            page.overlay.clear()
            _mostrar_snackbar(
                page,
                ft.SnackBar(
                    content=ft.Text(
                        "Configuración de alarma guardada.",
                        color=COLOR_FONDO,
                        weight=ft.FontWeight.BOLD,
                    ),
                    bgcolor=COLOR_CIAN,
                    duration=2500,
                ),
            )

        modal_alarma = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    "🔔 CONFIGURAR ALARMA",
                                    size=16,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                ),
                                ft.Container(
                                    content=ft.Text("✕", color="white", size=18, weight=ft.FontWeight.BOLD),
                                    padding=4,
                                    on_click=cerrar_modal_alarma,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        texto_tono_actual,
                        ft.Row(
                            controls=list(chips_tonos.values()),
                            alignment=ft.MainAxisAlignment.CENTER,
                            wrap=True,
                            spacing=6,
                        ),
                        ft.Container(
                            content=ft.Text(
                                "ELEGIR TONO PERSONALIZADO",
                                color=COLOR_CIAN,
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                text_align=ft.TextAlign.CENTER,
                            ),
                            padding=ft.Padding(12, 8, 12, 8),
                            bgcolor=COLOR_PRIMARIO_SUAVE,
                            border_radius=8,
                            border=ft.Border.all(1, COLOR_CIAN),
                            alignment=ft.Alignment(0, 0),
                            ink=True,
                            on_click=elegir_tono_personalizado,
                        ),
                        texto_volumen,
                        slider_volumen,
                        ft.Row(
                            controls=[
                                ft.Container(
                                    content=ft.Text("PROBAR", color="white", weight=ft.FontWeight.BOLD, size=12),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor="#14FFFFFF",
                                    border_radius=8,
                                    border=ft.Border.all(1, "#33FFFFFF"),
                                    ink=True,
                                    on_click=probar_alarma,
                                ),
                                ft.Container(
                                    content=ft.Text("GUARDAR", color=COLOR_FONDO, weight=ft.FontWeight.BOLD, size=12),
                                    padding=ft.Padding(16, 10, 16, 10),
                                    bgcolor=COLOR_CIAN,
                                    border_radius=8,
                                    ink=True,
                                    on_click=guardar_alarma,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.END,
                            spacing=10,
                        ),
                    ],
                    spacing=12,
                    tight=True,
                ),
                width=min(360, max(260, (page.width or 400) - 32)),
                padding=20,
                bgcolor=COLOR_TARJETA,
                border_radius=14,
                border=ft.Border.all(1.5, COLOR_CIAN),
            ),
            bgcolor="#CC000000",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(modal_alarma)
        page.update()

    # --- Diálogo de Confirmación para Salir ---
    def confirmar_salida(_e=None):
        def cerrar_dialogo(_e2=None):
            page.overlay.clear()
            page.update()

        def salir_definitivo(_e2=None):
            saltar_descanso(actualizar=False)
            cancelar_transicion(actualizar=False)
            limpiar_estado_entrenamiento_activo(page)
            page.overlay.clear()
            page.update()
            volver_a_inicio()

        dialogo = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "¿ABANDONAR ENTRENAMIENTO?",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            color=COLOR_CIAN,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Text(
                            "Si sales ahora, las series registradas en esta sesión no se guardarán en tu historial.",
                            size=13,
                            color="white",
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Row(
                            controls=[
                                ft.Container(
                                    content=ft.Text(
                                        "SEGUIR ENTRENANDO",
                                        color="white",
                                        weight=ft.FontWeight.BOLD,
                                        size=12,
                                    ),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor="#14FFFFFF",
                                    border_radius=8,
                                    border=ft.Border.all(1, "#33FFFFFF"),
                                    on_click=cerrar_dialogo,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "SALIR",
                                        color="white",
                                        weight=ft.FontWeight.BOLD,
                                        size=12,
                                    ),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor=COLOR_ROJO,
                                    border_radius=8,
                                    on_click=salir_definitivo,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                            spacing=12,
                        ),
                    ],
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    tight=True,
                ),
                width=min(360, max(260, (page.width or 400) - 32)),
                padding=22,
                bgcolor=COLOR_TARJETA,
                border_radius=14,
                border=ft.Border.all(1.5, COLOR_ROJO),
            ),
            bgcolor="#CC000000",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(dialogo)
        page.update()

    # --- Modal Final de Esfuerzo Percibido (RPE) ---
    def abrir_modal_rpe(_e=None):
        saltar_descanso(actualizar=False)
        cancelar_transicion(actualizar=False)
        _detener_cronometro_trabajo()

        completadas, totales, _ = calcular_metricas()
        ejercicios_completos = sum(
            1
            for i, ej in enumerate(lista_ejercicios)
            if estado["series_hechas"][i] >= ej["series_totales"]
        )

        rpe_seleccionado = {"valor": 8}
        campo_notas = ft.TextField(
            label="Notas de la sesión (opcional)",
            hint_text="Sensaciones, récord personal, energía...",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            multiline=True,
            min_lines=2,
            max_lines=3,
        )

        es_running = estado["modalidad"] == "Running"
        campo_distancia = (
            ft.TextField(
                label="Distancia recorrida (km) - Opcional",
                hint_text="ej. 5.2",
                color="white",
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=COLOR_CIAN,
                text_size=13,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            if es_running
            else None
        )

        descripciones_rpe = {
            1: "RPE 1-4: Esfuerzo muy suave / Calentamiento ligero.",
            2: "RPE 1-4: Esfuerzo suave, sin fatiga muscular.",
            3: "RPE 1-4: Ritmo de recuperación activa.",
            4: "RPE 1-4: Esfuerzo fácil, calentamiento completado.",
            5: "RPE 5: Moderado - Podrías realizar 5 o más repeticiones más (RIR 5+).",
            6: "RPE 6: Moderado / Exigente - 4 repeticiones en recámara (RIR 4).",
            7: "RPE 7: Vigoroso - 3 repeticiones en recámara (RIR 3). Buena velocidad de barra.",
            8: "RPE 8: Duro - 2 repeticiones en recámara (RIR 2). Esfuerzo intenso.",
            9: "RPE 9: Muy duro - Solo 1 repetición en recámara (RIR 1). Cerca del límite.",
            10: "RPE 10: Esfuerzo máximo absoluto - Fallo muscular o 0 reps en recámara.",
        }

        texto_desc_rpe = ft.Text(
            descripciones_rpe[8],
            color=COLOR_CIAN,
            size=12,
            weight=ft.FontWeight.W_500,
            text_align=ft.TextAlign.CENTER,
        )

        botones_rpe = {}

        def seleccionar_rpe(valor):
            rpe_seleccionado["valor"] = valor
            texto_desc_rpe.value = descripciones_rpe.get(valor, "")
            for num, btn in botones_rpe.items():
                activo = num == valor
                btn.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                btn.border = ft.Border.all(1.5, COLOR_CIAN if activo else "#33FFFFFF")
                btn.content.color = COLOR_FONDO if activo else "white"
            page.update()

        chips_rpe_fila1 = []
        chips_rpe_fila2 = []
        for valor in range(1, 11):
            activo = valor == rpe_seleccionado["valor"]
            btn = ft.Container(
                content=ft.Text(
                    str(valor),
                    color=COLOR_FONDO if activo else "white",
                    weight=ft.FontWeight.BOLD,
                    size=13,
                    text_align=ft.TextAlign.CENTER,
                ),
                width=38,
                height=38,
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#33FFFFFF"),
                alignment=ft.Alignment(0, 0),
                ink=True,
                on_click=lambda _, v=valor: seleccionar_rpe(v),
            )
            botones_rpe[valor] = btn
            if valor <= 5:
                chips_rpe_fila1.append(btn)
            else:
                chips_rpe_fila2.append(btn)

        def cerrar_modal(_e=None):
            page.overlay.clear()
            page.update()

        def guardar_y_finalizar(_e):
            if estado.get("entrenamiento_concluido"):
                return

            distancia_val = None
            if campo_distancia is not None:
                raw_dist = str(campo_distancia.value or "").strip().replace(",", ".")
                if raw_dist:
                    try:
                        distancia_val = float(raw_dist)
                        if not math.isfinite(distancia_val) or distancia_val < 0:
                            raise ValueError("Distancia negativa")
                    except ValueError:
                        _mostrar_snackbar(
                            page,
                            ft.SnackBar(
                                content=ft.Text(
                                    "Ingresa una distancia en km válida (>= 0).",
                                    color="white",
                                    weight=ft.FontWeight.BOLD,
                                ),
                                bgcolor=COLOR_ROJO,
                                duration=3000,
                            ),
                        )
                        return

            estado["entrenamiento_concluido"] = True

            if usuario_id:
                segundos_transcurridos = time.time() - estado.get("tiempo_inicio", time.time())
                minutos_duracion = max(1, int(round(segundos_transcurridos / 60)))
                resumen_bloques = []
                for blq in bloques:
                    if blq["tipo"] in ("emom", "tabata", "piramide", "circuito"):
                        hechas_blq = _rondas_hechas_bloque(blq)
                        resumen_bloques.append(
                            f"{blq['titulo']} {hechas_blq}/{blq['series_totales']}"
                        )
                notas_final = (campo_notas.value or "").strip()
                if resumen_bloques:
                    prefijo_bloques = f"[Bloques: {', '.join(resumen_bloques)}]"
                    notas_final = (
                        f"{prefijo_bloques} {notas_final}".strip()
                        if notas_final
                        else prefijo_bloques
                    )
                base_datos.guardar_sesion_entrenamiento(
                    usuario_id=usuario_id,
                    fecha=date.today().isoformat(),
                    dia_semana=dia,
                    grupo_muscular=grupo,
                    ejercicios_completados=ejercicios_completos,
                    series_totales=completadas,
                    duracion_minutos=minutos_duracion,
                    rpe=rpe_seleccionado["valor"],
                    notas=notas_final,
                    modalidad=estado["modalidad"],
                    distancia_km=distancia_val,
                )
                nueva_racha = base_datos.incrementar_racha_usuario(usuario_id)
            else:
                nueva_racha = 0

            limpiar_estado_entrenamiento_activo(page)
            page.overlay.clear()
            page.update()

            _mostrar_snackbar(
                page,
                ft.SnackBar(
                    content=ft.Text(
                        f"¡Entrenamiento guardado con éxito! Racha actual: {nueva_racha} días 🔥",
                        color=COLOR_FONDO,
                        weight=ft.FontWeight.BOLD,
                    ),
                    bgcolor=COLOR_CIAN,
                    duration=3500,
                ),
            )
            volver_a_inicio()

        controles_modal_rpe = [
            ft.Row(
                controls=[
                    ft.Text(
                        "EVALUACIÓN DE ENTRENAMIENTO",
                        size=16,
                        weight=ft.FontWeight.BOLD,
                        color=COLOR_CIAN,
                    ),
                    ft.Container(
                        content=ft.Text("✕", color="white", size=18, weight=ft.FontWeight.BOLD),
                        padding=6,
                        border_radius=6,
                        on_click=cerrar_modal,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                ft.Text("EJERCICIOS", size=11, color=COLOR_TEXTO_SECUNDARIO),
                                ft.Text(
                                    f"{ejercicios_completos} / {len(lista_ejercicios)}",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color="white",
                                ),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Column(
                            controls=[
                                ft.Text("SERIES REALIZADAS", size=11, color=COLOR_TEXTO_SECUNDARIO),
                                ft.Text(
                                    f"{completadas} / {totales}",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                ),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Column(
                            controls=[
                                ft.Text("GRUPO", size=11, color=COLOR_TEXTO_SECUNDARIO),
                                ft.Text(
                                    grupo.split()[0] if grupo else "SESIÓN",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color="white",
                                ),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_AROUND,
                ),
                padding=12,
                bgcolor="#14FFFFFF",
                border_radius=10,
            ),
            ft.Text(
                "ESFUERZO PERCIBIDO (ESCALA RPE 1-10):",
                color="white",
                weight=ft.FontWeight.BOLD,
                size=12,
            ),
            ft.Row(controls=chips_rpe_fila1, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
            ft.Row(controls=chips_rpe_fila2, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
            ft.Container(
                content=texto_desc_rpe,
                padding=ft.Padding(8, 4, 8, 4),
                alignment=ft.Alignment(0, 0),
            ),
        ]
        if campo_distancia is not None:
            controles_modal_rpe.append(campo_distancia)
        controles_modal_rpe.extend(
            [
                campo_notas,
                ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Text("VOLVER", color="white", weight=ft.FontWeight.BOLD, size=12),
                            padding=ft.Padding(14, 10, 14, 10),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                            border=ft.Border.all(1, "#33FFFFFF"),
                            on_click=cerrar_modal,
                        ),
                        ft.Container(
                            content=ft.Text(
                                "GUARDAR Y REGISTRAR",
                                color=COLOR_FONDO,
                                weight=ft.FontWeight.BOLD,
                                size=13,
                            ),
                            padding=ft.Padding(16, 10, 16, 10),
                            bgcolor=COLOR_CIAN,
                            border_radius=8,
                            on_click=guardar_y_finalizar,
                            ink=True,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.END,
                    spacing=10,
                ),
            ]
        )

        modal_rpe = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=controles_modal_rpe,
                    spacing=12,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
                width=min(360, max(260, (page.width or 400) - 32)),
                padding=20,
                bgcolor=COLOR_TARJETA,
                border_radius=14,
                border=ft.Border.all(1.5, COLOR_CIAN),
            ),
            bgcolor="#CC000000",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(modal_rpe)
        page.update()

    boton_concluir_entrenamiento.on_click = lambda _: abrir_modal_rpe()

    # --- Cabecera Personalizada ---
    boton_salir_header = ft.Container(
        content=ft.Row(
            controls=[
                ft.Text("← SALIR", color=COLOR_CIAN, size=12, weight=ft.FontWeight.BOLD),
            ],
            spacing=4,
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        padding=ft.Padding(10, 8, 10, 8),
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=8,
        border=ft.Border.all(1, COLOR_CIAN),
        on_click=confirmar_salida,
        tooltip="Salir del entrenamiento",
    )

    boton_alarma_header = ft.Container(
        content=ft.Text("🔔 ALARMA", color=COLOR_CIAN, size=11, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 8, 10, 8),
        bgcolor=COLOR_PRIMARIO_SUAVE,
        border_radius=8,
        border=ft.Border.all(1, COLOR_CIAN),
        on_click=abrir_modal_alarma,
        tooltip="Configurar sonido y volumen de alarma",
    )

    fila_header = ft.Row(
        controls=[
            boton_salir_header,
            ft.Column(
                controls=[
                    ft.Text(
                        "MODO ENTRENAMIENTO ACTIVO",
                        size=round(15 * escala),
                        weight=ft.FontWeight.BOLD,
                        color=COLOR_CIAN,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        f"{dia.upper()} • {grupo.upper()} ({estado['modalidad'].upper()})",
                        size=round(11 * escala),
                        weight=ft.FontWeight.W_600,
                        color="white",
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=2,
                expand=True,
            ),
            boton_alarma_header,
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    # --- Tarjeta del Ejercicio / Bloque Actual ---
    tarjeta_ejercicio = ft.Container(
        content=ft.Column(
            controls=[
                texto_ejercicio_contador,
                texto_nombre_ejercicio,
                ft.Row(
                    controls=[
                        ft.Container(
                            content=badge_reps,
                            padding=ft.Padding(10, 4, 10, 4),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                        ),
                        ft.Container(
                            content=badge_descanso,
                            padding=ft.Padding(10, 4, 10, 4),
                            bgcolor="#14FFFFFF",
                            border_radius=8,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8,
                    wrap=True,
                ),
                panel_cronometro_trabajo,
                ft.Divider(color="#22FFFFFF", thickness=1),
                titulo_subseccion_series,
                fila_chips_series,
                columna_checklist_circuito,
                ft.Container(height=4),
                boton_accion_principal,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        ),
        padding=18,
        bgcolor=COLOR_TARJETA,
        border_radius=14,
        border=ft.Border(
            left=ft.BorderSide(3.5, COLOR_CIAN),
            top=ft.BorderSide(0.5, "#33FFFFFF"),
            right=ft.BorderSide(0.5, "#33FFFFFF"),
            bottom=ft.BorderSide(0.5, "#33FFFFFF"),
        ),
    )

    # --- Contenedor Principal Ensamblado ---
    ancho_disponible = max(300, (page.width or 400) - 32)
    ancho_contenido = min(540, ancho_disponible)

    contenido = ft.Column(
        controls=[
            fila_header,
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                texto_progreso_resumen,
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        barra_progreso,
                    ],
                    spacing=6,
                ),
                padding=12,
                bgcolor="#1AFFFFFF",
                border_radius=10,
                border=ft.Border.all(0.5, "#33FFFFFF"),
            ),
            tarjeta_ejercicio,
            tarjeta_descanso,
            tarjeta_transicion,
            ft.Row(
                controls=[
                    boton_ej_anterior,
                    boton_ej_siguiente,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            boton_concluir_entrenamiento,
            ft.Container(height=16),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
        width=ancho_contenido,
    )

    page.controls.clear()
    page.add(
        crear_pantalla(
            ft.Row(controls=[contenido], alignment=ft.MainAxisAlignment.CENTER),
            modalidad=estado["modalidad"],
        )
    )
    actualizar_ui()
    if (
        restaurar_estado
        and estado.get("descanso_activo")
        and not estado.get("bucle_descanso_corriendo")
    ):
        page.run_task(bucle_descanso, estado.get("rest_token", 0))
    if (
        restaurar_estado
        and estado.get("transicion_activa")
        and not estado.get("bucle_transicion_corriendo")
    ):
        page.run_task(bucle_transicion, estado.get("transicion_token", 0))
    if (
        restaurar_estado
        and estado["cronometro_trabajo"].get("activo")
        and not estado.get("bucle_trabajo_corriendo")
    ):
        page.run_task(bucle_trabajo, estado["cronometro_trabajo"].get("work_token", 0))


def _tiempo_trabajo_bloque(
    bloque: dict,
    lista_ejercicios: list[dict],
    estado: dict | None = None,
) -> int | None:
    tipo_b = bloque.get("tipo", "individual")
    cfg = bloque.get("config") or {}
    if tipo_b == "emom":
        return 60
    if tipo_b == "tabata":
        return max(1, int(cfg.get("trabajo_seg", 20)))
    if tipo_b == "piramide":
        es_estatico = any(
            lista_ejercicios[idx].get("tipo_objetivo") == "tiempo"
            for idx in bloque["indices"]
        )
        if not es_estatico:
            return None
        niveles = cfg.get("niveles") or [2, 4, 6, 8, 10, 8, 6, 4, 2]
        hechas = 0
        if isinstance(estado, dict) and isinstance(estado.get("series_hechas"), list):
            hechas = max(
                estado["series_hechas"][idx]
                for idx in bloque["indices"]
                if idx < len(estado["series_hechas"])
            )
        nivel_idx = min(hechas, len(niveles) - 1)
        return max(1, int(niveles[nivel_idx]))
    if tipo_b == "individual":
        return lista_ejercicios[bloque["indices"][0]].get("tiempo_trabajo_seg")
    for idx in bloque["indices"]:
        t = lista_ejercicios[idx].get("tiempo_trabajo_seg")
        if t is not None:
            return t
    return None
