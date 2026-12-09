from calendar import monthrange
from datetime import date, datetime
from pathlib import Path
import sys

RUTA_RAIZ = Path(__file__).resolve().parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

import flet as ft

try:
    import flet_charts as ftc
    ft.BarChart = ftc.BarChart
    ft.BarChartGroup = ftc.BarChartGroup
    ft.BarChartRod = ftc.BarChartRod
    ft.ChartAxis = ftc.ChartAxis
    ft.ChartAxisLabel = ftc.ChartAxisLabel
    ft.ChartGridLines = ftc.ChartGridLines
except ImportError:
    ftc = None

import base_datos
from componentes import crear_pantalla, encabezado
from temas import aplicar_tema_pagina

COLOR_CIAN = "#0ef8ff"
COLOR_FONDO = "#07111f"
COLOR_TARJETA = "#0a192f"
COLOR_CELDA_OSCURA = "#0d1f38"
COLOR_CIAN_TRANSLUCIDO = "#1F0ef8ff"
COLOR_TEXTO_SECUNDARIO = "#A0AEC0"
COLOR_BORDE_TENUE = "#14FFFFFF"
COLOR_BORDE_MEDIO = "#1AFFFFFF"

NOMBRES_MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"
]
DIAS_SEMANA_HEADERS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]


def obtener_info_rpe(valor):
    if valor is None or valor == "":
        return {
            "etiqueta": "Sin RPE",
            "descripcion": "Sin registro de intensidad",
            "color": "#A0AEC0",
            "bg": "#14FFFFFF",
        }
    try:
        val = int(valor)
    except (TypeError, ValueError):
        return {
            "etiqueta": "N/A",
            "descripcion": "No especificado",
            "color": "#A0AEC0",
            "bg": "#14FFFFFF",
        }

    if val <= 4:
        return {
            "etiqueta": f"RPE {val} · Ligero",
            "descripcion": "Esfuerzo suave / Calentamiento activo (RIR 5+)",
            "color": "#38ef7d",
            "bg": "#1A38ef7d",
        }
    elif val <= 7:
        return {
            "etiqueta": f"RPE {val} · Óptimo",
            "descripcion": "Intensidad ideal para hipertrofia (3-4 reps en recámara)",
            "color": "#0ef8ff",
            "bg": "#1A0ef8ff",
        }
    elif val <= 9:
        return {
            "etiqueta": f"RPE {val} · Pesado",
            "descripcion": "Esfuerzo alto y exigente (1-2 reps en recámara)",
            "color": "#ffb300",
            "bg": "#1Affb300",
        }
    else:
        return {
            "etiqueta": f"RPE {val} · Fallo absoluto",
            "descripcion": "Máximo esfuerzo neuromuscular (0 reps en recámara)",
            "color": "#ff465b",
            "bg": "#1Aff465b",
        }


def mostrar_historial(page: ft.Page, abrir_menu, actualizar_pantalla):
    actualizar_pantalla("historial")
    usuario = base_datos.obtener_usuario_activo()
    if not usuario:
        return
    modalidad_activa = usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO
    tema = aplicar_tema_pagina(page, modalidad_activa)
    COLOR_CIAN = str(tema["primario"])
    COLOR_FONDO = str(tema["sobre_primario"])
    COLOR_TARJETA = str(tema["tarjeta"])
    COLOR_CIAN_TRANSLUCIDO = str(tema["primario_fondo"])
    COLOR_CELDA_OSCURA = str(tema["superficie"])

    hoy = date.today()
    estado_calendario = {
        "anio": hoy.year,
        "mes": hoy.month,
    }

    def cerrar_modal(_e=None):
        page.overlay.clear()
        page.update()

    def abrir_modal_sesion(sesiones_dia):
        if sesiones_dia is None:
            return
        if isinstance(sesiones_dia, dict):
            sesiones = [sesiones_dia]
        elif isinstance(sesiones_dia, (list, tuple)):
            sesiones = [s for s in sesiones_dia if isinstance(s, dict)]
        else:
            return

        if not sesiones:
            return

        primera_sesion = sesiones[0]
        dia_semana = str(primera_sesion.get("dia_semana", "DÍA")).upper()
        fecha = primera_sesion.get("fecha", "")
        total_sesiones = len(sesiones)
        titulo_modal = (
            f"SESIÓN: {dia_semana} - {fecha}"
            if total_sesiones == 1
            else f"SESIONES ({total_sesiones}): {dia_semana} - {fecha}"
        )

        tarjetas_sesiones = []
        for idx, sesion in enumerate(sesiones, start=1):
            grupo = str(sesion.get("grupo_muscular", "ENTRENAMIENTO")).upper()
            ejercicios = sesion.get("ejercicios_completados", 0)
            series = sesion.get("series_totales", 0)
            duracion = sesion.get("duracion_minutos", 0)
            rpe = sesion.get("rpe")
            notas = (sesion.get("notas") or "").strip()
            modalidad_sesion = str(
                sesion.get("modalidad") or base_datos.MODALIDAD_DEFECTO
            )
            distancia_km = sesion.get("distancia_km")
            rpe_info = obtener_info_rpe(rpe)

            controles_tarjeta = []
            if total_sesiones > 1:
                controles_tarjeta.append(
                    ft.Container(
                        content=ft.Text(
                            f"SESIÓN #{idx}",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color=COLOR_CIAN,
                        ),
                        padding=ft.Padding(8, 3, 8, 3),
                        bgcolor=COLOR_CIAN_TRANSLUCIDO,
                        border=ft.Border.all(1, COLOR_CIAN),
                        border_radius=6,
                    )
                )

            filas_progreso = [
                ft.Row(
                    controls=[
                        ft.Text(
                            "PROGRESO:",
                            size=11,
                            color=COLOR_TEXTO_SECUNDARIO,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            f"{ejercicios} ejercicios · {series} series totales",
                            size=12,
                            color="white",
                            weight=ft.FontWeight.W_500,
                        ),
                    ],
                    spacing=6,
                ),
                ft.Row(
                    controls=[
                        ft.Text(
                            "DURACIÓN:",
                            size=11,
                            color=COLOR_TEXTO_SECUNDARIO,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            f"{duracion} minutos",
                            size=12,
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                        ),
                    ],
                    spacing=6,
                ),
            ]
            if distancia_km is not None and float(distancia_km) > 0:
                filas_progreso.append(
                    ft.Text(
                        f"DISTANCIA: {float(distancia_km):g} km",
                        size=12,
                        color=COLOR_CIAN,
                        weight=ft.FontWeight.BOLD,
                    )
                )

            controles_tarjeta.extend(
                [
                    # Grupo muscular entrenado
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Text("❄️", size=18),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            f"SESIÓN · {modalidad_sesion}",
                                            size=10,
                                            color=COLOR_TEXTO_SECUNDARIO,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        ft.Text(
                                            grupo,
                                            size=14,
                                            weight=ft.FontWeight.BOLD,
                                            color="white",
                                        ),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=12,
                        bgcolor=COLOR_CELDA_OSCURA,
                        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
                        border_radius=10,
                    ),
                    # Progreso y Duración
                    ft.Container(
                        content=ft.Column(
                            controls=filas_progreso,
                            spacing=6,
                        ),
                        padding=12,
                        bgcolor="#081528",
                        border=ft.Border.all(1, COLOR_BORDE_TENUE),
                        border_radius=10,
                    ),
                    # Sensación RPE
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "SENSACIÓN RPE:",
                                    size=11,
                                    color=COLOR_TEXTO_SECUNDARIO,
                                    weight=ft.FontWeight.BOLD,
                                ),
                                ft.Row(
                                    controls=[
                                        ft.Container(
                                            content=ft.Text(
                                                rpe_info["etiqueta"],
                                                size=11,
                                                weight=ft.FontWeight.BOLD,
                                                color=rpe_info["color"],
                                            ),
                                            padding=ft.Padding(8, 4, 8, 4),
                                            bgcolor=rpe_info["bg"],
                                            border=ft.Border.all(1, rpe_info["color"]),
                                            border_radius=6,
                                        ),
                                    ],
                                ),
                                ft.Text(
                                    rpe_info["descripcion"],
                                    size=11,
                                    color=COLOR_TEXTO_SECUNDARIO,
                                ),
                            ],
                            spacing=6,
                        ),
                        padding=12,
                        bgcolor="#081528",
                        border=ft.Border.all(1, COLOR_BORDE_TENUE),
                        border_radius=10,
                    ),
                    # Notas del atleta
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "NOTAS DEL ATLETA:",
                                    size=11,
                                    color=COLOR_TEXTO_SECUNDARIO,
                                    weight=ft.FontWeight.BOLD,
                                ),
                                ft.Text(
                                    notas if notas else "Sin notas registradas",
                                    size=12,
                                    italic=True,
                                    color="white" if notas else COLOR_TEXTO_SECUNDARIO,
                                ),
                            ],
                            spacing=4,
                        ),
                        padding=12,
                        bgcolor="#081528",
                        border=ft.Border.all(1, COLOR_BORDE_TENUE),
                        border_radius=10,
                    ),
                ]
            )

            tarjetas_sesiones.append(
                ft.Container(
                    content=ft.Column(
                        controls=controles_tarjeta,
                        spacing=10,
                        tight=True,
                    ),
                    padding=12 if total_sesiones > 1 else 0,
                    bgcolor="#071426" if total_sesiones > 1 else ft.Colors.TRANSPARENT,
                    border=(
                        ft.Border.all(1, COLOR_BORDE_MEDIO)
                        if total_sesiones > 1
                        else None
                    ),
                    border_radius=10 if total_sesiones > 1 else 0,
                )
            )

        ancho_modal = min(420, max(260, (page.width or 400) - 32))
        alto_max_lista = min(440, max(240, int((page.height or 700) - 220)))
        alto_lista = (
            alto_max_lista
            if total_sesiones > 1 or (page.height is not None and page.height < 600)
            else None
        )

        lista_sesiones = ft.Column(
            controls=tarjetas_sesiones,
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            tight=True,
        )

        modal = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        # Cabecera del modal
                        ft.Row(
                            controls=[
                                ft.Text(
                                    titulo_modal,
                                    size=13,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                    expand=True,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "✕",
                                        color=COLOR_TEXTO_SECUNDARIO,
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                    padding=4,
                                    border_radius=4,
                                    on_click=cerrar_modal,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Divider(color=COLOR_BORDE_MEDIO, thickness=1),
                        ft.Container(
                            content=lista_sesiones,
                            height=alto_lista,
                        ),
                        # Botón CERRAR
                        ft.Container(
                            content=ft.Text(
                                "CERRAR",
                                color=COLOR_FONDO,
                                weight=ft.FontWeight.BOLD,
                                size=13,
                            ),
                            alignment=ft.Alignment(0, 0),
                            padding=12,
                            bgcolor=COLOR_CIAN,
                            border_radius=8,
                            on_click=cerrar_modal,
                            ink=True,
                        ),
                    ],
                    spacing=10,
                    tight=True,
                ),
                width=ancho_modal,
                padding=18,
                bgcolor=COLOR_TARJETA,
                border_radius=14,
                border=ft.Border.all(1.5, COLOR_CIAN),
            ),
            bgcolor="#D907111F",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(modal)
        page.update()

    def abrir_modal_descanso(fecha_str):
        ancho_modal = min(380, (page.width or 400) - 32)
        modal = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    f"FECHA: {fecha_str}",
                                    size=13,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "✕",
                                        color=COLOR_TEXTO_SECUNDARIO,
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                    padding=4,
                                    border_radius=4,
                                    on_click=cerrar_modal,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Divider(color=COLOR_BORDE_MEDIO, thickness=1),
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Text("❄️", size=32, text_align=ft.TextAlign.CENTER),
                                    ft.Text(
                                        "«Día de descanso o sin registro en el Winter Arc»",
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color="white",
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                    ft.Text(
                                        "La recuperación estratégica es parte esencial de la disciplina Winter Arc. Mantén el enfoque y la nutrición listos para el próximo asalto.",
                                        size=11,
                                        color=COLOR_TEXTO_SECUNDARIO,
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                ],
                                spacing=8,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            padding=16,
                            bgcolor=COLOR_CELDA_OSCURA,
                            border=ft.Border.all(1, COLOR_BORDE_MEDIO),
                            border_radius=10,
                        ),
                        ft.Container(
                            content=ft.Text(
                                "CERRAR",
                                color=COLOR_FONDO,
                                weight=ft.FontWeight.BOLD,
                                size=13,
                            ),
                            alignment=ft.Alignment(0, 0),
                            padding=12,
                            bgcolor=COLOR_CIAN,
                            border_radius=8,
                            on_click=cerrar_modal,
                            ink=True,
                        ),
                    ],
                    spacing=12,
                    tight=True,
                ),
                width=ancho_modal,
                padding=18,
                bgcolor=COLOR_TARJETA,
                border_radius=14,
                border=ft.Border.all(1.5, COLOR_BORDE_MEDIO),
            ),
            bgcolor="#D907111F",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(modal)
        page.update()

    # --- Calendario Gélido Mensual ---
    columna_matriz_calendario = ft.Column(spacing=6)
    texto_mes_anio = ft.Text(
        "",
        size=15,
        weight=ft.FontWeight.BOLD,
        color="white",
    )

    def refrescar_calendario():
        mes = estado_calendario["mes"]
        anio = estado_calendario["anio"]
        texto_mes_anio.value = f"{NOMBRES_MESES[mes - 1]} {anio}".upper()

        sesiones = base_datos.obtener_sesiones_mes(anio, mes)
        primer_dia_sem, num_dias = monthrange(anio, mes)

        filas_calendario = []

        # Encabezados de días: Lu, Ma, Mi, Ju, Vi, Sá, Do
        celdas_headers = [
            ft.Container(
                content=ft.Text(
                    dia,
                    size=11,
                    weight=ft.FontWeight.BOLD,
                    color=COLOR_TEXTO_SECUNDARIO,
                    text_align=ft.TextAlign.CENTER,
                ),
                alignment=ft.Alignment(0, 0),
                expand=1,
                height=26,
            )
            for dia in DIAS_SEMANA_HEADERS
        ]
        filas_calendario.append(ft.Row(controls=celdas_headers, spacing=6))

        # Celdas del mes
        celdas_semana = []
        for _ in range(primer_dia_sem):
            celdas_semana.append(
                ft.Container(
                    expand=1,
                    height=46,
                    bgcolor=ft.Colors.TRANSPARENT,
                )
            )

        for dia_num in range(1, num_dias + 1):
            fecha_iso = f"{anio:04d}-{mes:02d}-{dia_num:02d}"
            sesiones_dia = sesiones.get(fecha_iso, [])
            if isinstance(sesiones_dia, dict):
                sesiones_dia = [sesiones_dia]

            if sesiones_dia:
                indicador_sesion = (
                    f"❄️×{len(sesiones_dia)}" if len(sesiones_dia) > 1 else "❄️"
                )
                celda = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(
                                str(dia_num),
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                color="white",
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                indicador_sesion,
                                size=10,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=1,
                    ),
                    expand=1,
                    height=46,
                    bgcolor=COLOR_CIAN_TRANSLUCIDO,
                    border=ft.Border.all(1.5, COLOR_CIAN),
                    border_radius=8,
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, s=sesiones_dia: abrir_modal_sesion(s),
                    ink=True,
                )
            else:
                celda = ft.Container(
                    content=ft.Text(
                        str(dia_num),
                        size=12,
                        weight=ft.FontWeight.W_500,
                        color=COLOR_TEXTO_SECUNDARIO,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    expand=1,
                    height=46,
                    bgcolor=COLOR_CELDA_OSCURA,
                    border=ft.Border.all(1, COLOR_BORDE_TENUE),
                    border_radius=8,
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, f=fecha_iso: abrir_modal_descanso(f),
                    ink=True,
                )

            celdas_semana.append(celda)

            if len(celdas_semana) == 7:
                filas_calendario.append(ft.Row(controls=celdas_semana, spacing=6))
                celdas_semana = []

        if celdas_semana:
            while len(celdas_semana) < 7:
                celdas_semana.append(
                    ft.Container(
                        expand=1,
                        height=46,
                        bgcolor=ft.Colors.TRANSPARENT,
                    )
                )
            filas_calendario.append(ft.Row(controls=celdas_semana, spacing=6))

        columna_matriz_calendario.controls = filas_calendario

    def cambiar_mes(delta):
        nuevo_mes = estado_calendario["mes"] + delta
        nuevo_anio = estado_calendario["anio"]
        if nuevo_mes < 1:
            nuevo_mes = 12
            nuevo_anio -= 1
        elif nuevo_mes > 12:
            nuevo_mes = 1
            nuevo_anio += 1
        estado_calendario["mes"] = nuevo_mes
        estado_calendario["anio"] = nuevo_anio
        refrescar_calendario()
        page.update()

    refrescar_calendario()

    # Controles de navegación de mes
    boton_mes_ant = ft.Container(
        content=ft.Text("◀", color=COLOR_CIAN, size=13, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor=COLOR_CELDA_OSCURA,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
        border_radius=8,
        on_click=lambda _: cambiar_mes(-1),
        ink=True,
    )
    boton_mes_sig = ft.Container(
        content=ft.Text("▶", color=COLOR_CIAN, size=13, weight=ft.FontWeight.BOLD),
        padding=ft.Padding(10, 6, 10, 6),
        bgcolor=COLOR_CELDA_OSCURA,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
        border_radius=8,
        on_click=lambda _: cambiar_mes(1),
        ink=True,
    )

    tarjeta_calendario = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        boton_mes_ant,
                        texto_mes_anio,
                        boton_mes_sig,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Divider(color=COLOR_BORDE_TENUE, thickness=1),
                columna_matriz_calendario,
            ],
            spacing=10,
        ),
        padding=16,
        bgcolor=COLOR_TARJETA,
        border_radius=12,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
    )

    # --- Gráfico de Frecuencia Semanal ---
    def construir_grafico_semanal():
        datos_semanales = base_datos.obtener_frecuencia_semanal(num_semanas=4)
        if not datos_semanales:
            return ft.Container(
                content=ft.Text(
                    "Sin datos registrados aún",
                    color=COLOR_TEXTO_SECUNDARIO,
                    size=12,
                ),
                padding=20,
                alignment=ft.Alignment(0, 0),
            )

        if ftc and hasattr(ftc, "BarChart"):
            grupos = []
            etiquetas_x = []
            for idx, sem in enumerate(datos_semanales):
                dias = sem.get("dias_entrenados", 0)
                grupos.append(
                    ftc.BarChartGroup(
                        x=idx,
                        rods=[
                            ftc.BarChartRod(
                                from_y=0,
                                to_y=dias,
                                width=22,
                                color=COLOR_CIAN,
                                border_radius=ft.BorderRadius.all(6),
                                bg_to_y=7,
                                bgcolor=COLOR_CELDA_OSCURA,
                                tooltip=f"{dias} / 7 días",
                            )
                        ],
                    )
                )
                etiquetas_x.append(
                    ftc.ChartAxisLabel(
                        value=idx,
                        label=ft.Text(
                            sem.get("etiqueta", f"Sem {idx + 1}"),
                            color=COLOR_TEXTO_SECUNDARIO,
                            size=11,
                            weight=ft.FontWeight.W_500,
                        ),
                    )
                )

            return ftc.BarChart(
                groups=grupos,
                border=ft.Border.all(1, COLOR_BORDE_TENUE),
                left_axis=ftc.ChartAxis(
                    label_size=26,
                    labels=[
                        ftc.ChartAxisLabel(value=0, label=ft.Text("0", color=COLOR_TEXTO_SECUNDARIO, size=10)),
                        ftc.ChartAxisLabel(value=2, label=ft.Text("2", color=COLOR_TEXTO_SECUNDARIO, size=10)),
                        ftc.ChartAxisLabel(value=4, label=ft.Text("4", color=COLOR_TEXTO_SECUNDARIO, size=10)),
                        ftc.ChartAxisLabel(value=6, label=ft.Text("6", color=COLOR_TEXTO_SECUNDARIO, size=10)),
                        ftc.ChartAxisLabel(value=7, label=ft.Text("7", color=COLOR_CIAN, size=10, weight=ft.FontWeight.BOLD)),
                    ],
                ),
                bottom_axis=ftc.ChartAxis(labels=etiquetas_x),
                horizontal_grid_lines=ftc.ChartGridLines(color=COLOR_BORDE_TENUE, width=1),
                max_y=7,
                min_y=0,
                height=175,
                interactive=True,
            )

        # Alternativa visual en caso de que ftc no esté disponible
        barras_fallback = []
        for sem in datos_semanales:
            dias = sem.get("dias_entrenados", 0)
            altura_barra = max(6, int((dias / 7) * 110))
            barras_fallback.append(
                ft.Column(
                    controls=[
                        ft.Text(str(dias), size=11, color=COLOR_CIAN, weight=ft.FontWeight.BOLD),
                        ft.Container(
                            width=24,
                            height=altura_barra,
                            bgcolor=COLOR_CIAN,
                            border_radius=ft.BorderRadius.all(6),
                        ),
                        ft.Text(sem.get("etiqueta", ""), size=11, color=COLOR_TEXTO_SECUNDARIO),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=4,
                )
            )
        return ft.Row(
            controls=barras_fallback,
            alignment=ft.MainAxisAlignment.SPACE_EVENLY,
            vertical_alignment=ft.CrossAxisAlignment.END,
            height=160,
        )

    tarjeta_grafico = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            "FRECUENCIA SEMANAL",
                            size=13,
                            weight=ft.FontWeight.BOLD,
                            color=COLOR_CIAN,
                        ),
                        ft.Text(
                            "Días entrenados / semana",
                            size=11,
                            color=COLOR_TEXTO_SECUNDARIO,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Text(
                    "Frecuencia de sesiones por semana",
                    size=11,
                    color=COLOR_TEXTO_SECUNDARIO,
                ),
                ft.Container(
                    content=construir_grafico_semanal(),
                    padding=ft.Padding(0, 10, 0, 0),
                ),
            ],
            spacing=6,
        ),
        padding=16,
        bgcolor=COLOR_TARJETA,
        border_radius=12,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
    )

    # --- Métricas Rápidas de Disciplina ---
    total_entrenamientos, rpe_promedio = base_datos.obtener_metricas_historial()

    tarjeta_metrica_total = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text("⚡", size=14),
                        ft.Text(
                            "TOTAL ENTRENAMIENTOS",
                            size=10,
                            weight=ft.FontWeight.BOLD,
                            color=COLOR_TEXTO_SECUNDARIO,
                        ),
                    ],
                    spacing=6,
                ),
                ft.Text(
                    str(total_entrenamientos),
                    size=24,
                    weight=ft.FontWeight.BOLD,
                    color=COLOR_CIAN,
                ),
                ft.Text(
                    "Sesiones acumuladas",
                    size=10,
                    color=COLOR_TEXTO_SECUNDARIO,
                ),
            ],
            spacing=4,
        ),
        expand=1,
        padding=12,
        bgcolor=COLOR_TARJETA,
        border_radius=10,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
    )

    texto_rpe = f"{rpe_promedio} / 10" if rpe_promedio > 0 else "--- / 10"
    tarjeta_metrica_rpe = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text("🔥", size=14),
                        ft.Text(
                            "RPE PROMEDIO",
                            size=10,
                            weight=ft.FontWeight.BOLD,
                            color=COLOR_TEXTO_SECUNDARIO,
                        ),
                    ],
                    spacing=6,
                ),
                ft.Text(
                    texto_rpe,
                    size=22,
                    weight=ft.FontWeight.BOLD,
                    color="white",
                ),
                ft.Text(
                    "Calificación media",
                    size=10,
                    color=COLOR_TEXTO_SECUNDARIO,
                ),
            ],
            spacing=4,
        ),
        expand=1,
        padding=12,
        bgcolor=COLOR_TARJETA,
        border_radius=10,
        border=ft.Border.all(1, COLOR_BORDE_MEDIO),
    )

    fila_metricas = ft.Row(
        controls=[tarjeta_metrica_total, tarjeta_metrica_rpe],
        spacing=10,
    )

    # --- Contenedor Principal de la Vista ---
    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Text(
                "HISTORIAL & DISCIPLINA",
                size=18,
                weight=ft.FontWeight.BOLD,
                color=COLOR_CIAN,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "WINTER ARC // PROGRESO Y CONSTANCIA",
                size=11,
                color=COLOR_TEXTO_SECUNDARIO,
                text_align=ft.TextAlign.CENTER,
            ),
            fila_metricas,
            tarjeta_calendario,
            tarjeta_grafico,
            ft.Container(height=16),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    if page.drawer:
        page.drawer.selected_index = 4
    page.add(crear_pantalla(contenido, modalidad=modalidad_activa))
    page.update()


if __name__ == "__main__":
    from main import main
    from utilidades import DIRECTORIO_IMAGENES

    ft.run(main, assets_dir=str(DIRECTORIO_IMAGENES))
