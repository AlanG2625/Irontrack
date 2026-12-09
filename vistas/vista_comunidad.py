import asyncio
from datetime import date
from pathlib import Path
import sys

# Permite resolver imports desde la raíz si se ejecuta este archivo directamente.
RUTA_RAIZ = Path(__file__).resolve().parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

import flet as ft

import base_datos
from componentes import crear_pantalla, encabezado
from temas import aplicar_tema_pagina
from utilidades import obtener_nombre_imagen

COLOR_CIAN = "#0ef8ff"
COLOR_FONDO = "#07111f"
COLOR_TARJETA = "#0a192f"
CATEGORIA_ICONOS = {
    "Fuerza / Peso": "🏆",
    "Repeticiones": "🔥",
    "Habilidad / Calistenia": "⚡",
    "Tiempo / Resistencia": "⏱️",
}


def mostrar_comunidad(page, abrir_menu, actualizar_pantalla):
    actualizar_pantalla("comunidad")
    usuario = base_datos.obtener_usuario_activo()
    modalidad_activa = (
        (usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO)
        if usuario
        else base_datos.MODALIDAD_DEFECTO
    )
    tema = aplicar_tema_pagina(page, modalidad_activa)
    COLOR_CIAN = str(tema["primario"])
    COLOR_FONDO = str(tema["sobre_primario"])
    COLOR_TARJETA = str(tema["tarjeta"])
    logros = base_datos.obtener_logros_usuario()

    def recargar_vista():
        page.overlay.clear()
        mostrar_comunidad(page, abrir_menu, actualizar_pantalla)

    def abrir_modal_nuevo_logro(_e=None):
        ejercicio_tf = ft.TextField(
            label="Ejercicio o Hazaña (ej. Sentadilla, Muscle Up, Plancha)",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        peso_tf = ft.TextField(
            label="Peso (kg) - Opcional",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        reps_tf = ft.TextField(
            label="Reps (mín. 1) - Opcional",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        tiempo_tf = ft.TextField(
            label="Tiempo (ej. 2 min) - Opcional",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        fecha_tf = ft.TextField(
            label="Fecha del logro (YYYY-MM-DD)",
            value=date.today().isoformat(),
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        descripcion_tf = ft.TextField(
            label="Descripción o nota personal (Opcional)",
            multiline=True,
            min_lines=2,
            max_lines=4,
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        mensaje_error = ft.Text("", color="#ff4d4d", size=12)
        categoria_seleccionada = {"valor": base_datos.CATEGORIAS_LOGROS[0]}
        botones_categoria = {}

        def seleccionar_categoria(categoria):
            categoria_seleccionada["valor"] = categoria
            for opcion, boton in botones_categoria.items():
                activo = opcion == categoria
                boton.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                boton.border = ft.Border.all(
                    1.5, COLOR_CIAN if activo else "#66FFFFFF"
                )
                boton.content.color = COLOR_FONDO if activo else "white"
            page.update()

        opciones_categoria = []
        for categoria in base_datos.CATEGORIAS_LOGROS:
            activo = categoria == categoria_seleccionada["valor"]
            boton = ft.Container(
                content=ft.Text(
                    categoria,
                    color=COLOR_FONDO if activo else "white",
                    weight=ft.FontWeight.BOLD,
                    size=12,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=ft.Padding(12, 8, 12, 8),
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF"),
                on_click=lambda _, opcion=categoria: seleccionar_categoria(opcion),
            )
            botones_categoria[categoria] = boton
            opciones_categoria.append(boton)

        def cerrar_modal(_e=None):
            page.overlay.clear()
            page.update()

        async def guardar_record(_e):
            mensaje_error.value = ""
            try:
                base_datos.registrar_logro(
                    ejercicio_tf.value,
                    categoria_seleccionada["valor"],
                    peso_tf.value,
                    reps_tf.value,
                    tiempo_tf.value,
                    fecha_tf.value,
                    descripcion_tf.value,
                )
            except (ValueError, LookupError) as error:
                mensaje_error.value = str(error)
                page.update()
                return

            ejercicio = ejercicio_tf.value.strip().upper()
            trofeo = ft.Container(
                content=ft.Text("🏆", size=64),
                scale=0.5,
                rotate=0.0,
                animate_scale=240,
                animate_rotation=240,
            )
            celebracion = ft.Container(
                content=ft.Container(
                    content=ft.Column(
                        controls=[
                            trofeo,
                            ft.Text(
                                "❄️ ¡NUEVO RÉCORD DESBLOQUEADO! ❄️",
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color=COLOR_CIAN,
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                ejercicio,
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color="white",
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                "Forjando disciplina en el Winter Arc",
                                size=13,
                                color="#A0AEC0",
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12,
                        tight=True,
                    ),
                    bgcolor=COLOR_TARJETA,
                    border=ft.Border.all(2, COLOR_CIAN),
                    border_radius=16,
                    padding=28,
                    width=380,
                ),
                bgcolor="#CC000000",
                alignment=ft.Alignment(0, 0),
                expand=True,
            )
            page.overlay.clear()
            page.overlay.append(celebracion)
            page.update()
            await asyncio.sleep(0.05)
            trofeo.scale = 1.35
            trofeo.rotate = 0.14
            page.update()
            await asyncio.sleep(0.24)
            trofeo.scale = 0.92
            trofeo.rotate = -0.08
            page.update()
            await asyncio.sleep(0.20)
            trofeo.scale = 1.0
            trofeo.rotate = 0.0
            page.update()
            await asyncio.sleep(0.65)
            page.overlay.clear()
            mostrar_comunidad(page, abrir_menu, actualizar_pantalla)

        modal = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    "NUEVO RÉCORD PERSONAL",
                                    size=18,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "✕",
                                        color="white",
                                        size=18,
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                    padding=6,
                                    border_radius=6,
                                    on_click=cerrar_modal,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Text(
                            "CATEGORÍA",
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        ft.Row(controls=opciones_categoria, wrap=True, spacing=8),
                        ejercicio_tf,
                        ft.ResponsiveRow(
                            controls=[peso_tf, reps_tf, tiempo_tf],
                            run_spacing=8,
                        ),
                        fecha_tf,
                        descripcion_tf,
                        mensaje_error,
                        ft.Row(
                            controls=[
                                ft.Container(
                                    content=ft.Text(
                                        "CANCELAR",
                                        color="white",
                                        weight=ft.FontWeight.BOLD,
                                        size=13,
                                    ),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor="#33FFFFFF",
                                    border_radius=8,
                                    on_click=cerrar_modal,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "GUARDAR RÉCORD",
                                        color=COLOR_FONDO,
                                        weight=ft.FontWeight.BOLD,
                                        size=13,
                                    ),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor=COLOR_CIAN,
                                    border_radius=8,
                                    on_click=guardar_record,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.END,
                            spacing=10,
                        ),
                    ],
                    spacing=12,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
                width=min(560, max(280, (page.width or 560) - 32)),
                padding=20,
                bgcolor=COLOR_TARJETA,
                border_radius=12,
                border=ft.Border.all(1.5, COLOR_CIAN),
            ),
            bgcolor="#CC000000",
            alignment=ft.Alignment(0, 0),
            padding=16,
            expand=True,
        )
        page.overlay.clear()
        page.overlay.append(modal)
        page.update()

    def crear_tarjeta_logro(logro):
        categoria = logro["categoria"]

        def eliminar_record(_e=None):
            base_datos.eliminar_logro(logro["id"])
            recargar_vista()

        cabecera = ft.Row(
            controls=[
                ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Text(
                                CATEGORIA_ICONOS.get(categoria, "🏆"), size=20
                            ),
                            width=38,
                            height=38,
                            bgcolor="#1A0ef8ff",
                            border_radius=8,
                            alignment=ft.Alignment(0, 0),
                        ),
                        ft.Text(
                            logro["ejercicio"].upper(),
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                            size=15,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(
                    content=ft.Text("✕", color="#ff4d4d", size=15),
                    padding=6,
                    bgcolor="#1Aff4d4d",
                    border_radius=6,
                    on_click=eliminar_record,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        categoria_fecha = ft.Row(
            controls=[
                ft.Container(
                    content=ft.Text(categoria, size=11, color="white"),
                    bgcolor="#24FFFFFF",
                    padding=ft.Padding(8, 3, 8, 3),
                    border_radius=8,
                ),
                ft.Text(
                    f"📅 {logro['fecha']}",
                    size=12,
                    color="#A0AEC0",
                ),
            ],
            wrap=True,
            spacing=8,
        )

        marca = []
        peso = logro["peso"]
        repeticiones = logro["repeticiones"]
        tiempo = (logro["tiempo"] or "").strip()
        if peso is not None and repeticiones is not None:
            marca.append(f"{peso:g} KG × {repeticiones} REPS")
        elif peso is not None:
            marca.append(f"{peso:g} KG")
        elif repeticiones is not None:
            marca.append(f"{repeticiones} REPS")
        if tiempo:
            marca.append(f"TIEMPO: {tiempo}" if not marca else tiempo)
        texto_marca = " · ".join(marca) if marca else "★ HABILIDAD DESBLOQUEADA ★"

        controles = [
            cabecera,
            categoria_fecha,
            ft.Container(
                content=ft.Text(
                    texto_marca,
                    size=17,
                    weight=ft.FontWeight.BOLD,
                    color="white",
                    text_align=ft.TextAlign.CENTER,
                ),
                bgcolor="#140ef8ff",
                padding=10,
                border_radius=8,
            ),
        ]
        if logro["descripcion"]:
            controles.append(
                ft.Text(
                    logro["descripcion"],
                    size=13,
                    color="#D0D7DE",
                )
            )

        return ft.Container(
            content=ft.Column(controls=controles, spacing=12),
            bgcolor="#1AFFFFFF",
            padding=16,
            border_radius=12,
            border=ft.Border(
                left=ft.BorderSide(3, COLOR_CIAN),
                top=ft.BorderSide(0.5, "#33FFFFFF"),
                right=ft.BorderSide(0.5, "#33FFFFFF"),
                bottom=ft.BorderSide(0.5, "#33FFFFFF"),
            ),
            col={"xs": 12, "sm": 6, "md": 6, "lg": 4},
        )

    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Text(
                "LOGROS Y RÉCORDS PERSONALES",
                size=22,
                weight=ft.FontWeight.BOLD,
                color=COLOR_CIAN,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Registra tus marcas máximas, habilidades desbloqueadas y "
                "tiempos del Winter Arc",
                size=14,
                color="#A0AEC0",
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(
                content=ft.Text(
                    "+ REGISTRAR NUEVO RÉCORD",
                    color=COLOR_FONDO,
                    weight=ft.FontWeight.BOLD,
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=ft.Padding(18, 12, 18, 12),
                bgcolor=COLOR_CIAN,
                border_radius=10,
                on_click=abrir_modal_nuevo_logro,
            ),
            (
                ft.ResponsiveRow(
                    controls=[
                        crear_tarjeta_logro(logro) for logro in logros
                    ],
                    run_spacing=12,
                    spacing=12,
                )
                if logros
                else ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Image(
                                src=obtener_nombre_imagen("Logo comunidad.png"),
                                width=110,
                                height=110,
                                fit=ft.BoxFit.CONTAIN,
                            ),
                            ft.Text(
                                "Aún no has registrado récords",
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color="white",
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                "Registra tu primer logro y empieza a construir "
                                "tu historial personal.",
                                size=14,
                                color="white",
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=16,
                    ),
                    padding=20,
                    bgcolor="#1AFFFFFF",
                    border_radius=10,
                    alignment=ft.Alignment(0, 0),
                )
            ),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=24,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    if page.drawer:
        page.drawer.selected_index = 3
    page.add(crear_pantalla(contenido, modalidad=modalidad_activa))
    page.update()


if __name__ == "__main__":
    from main import main
    from utilidades import DIRECTORIO_IMAGENES

    ft.run(main, assets_dir=str(DIRECTORIO_IMAGENES))
