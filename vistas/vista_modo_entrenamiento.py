import asyncio

import flet as ft

from temas import obtener_tema_modalidad, obtener_tema_usuario_activo
from utilidades import obtener_nombre_imagen


async def ejecutar_pantalla_carga(
    page: ft.Page,
    mensaje_subtitulo: str = "WINTER ARC ACTIVADO",
    modalidad: str | None = None,
) -> None:
    tema = (
        obtener_tema_modalidad(modalidad)
        if modalidad is not None
        else obtener_tema_usuario_activo()
    )
    color_primario = str(tema["primario"])
    color_tarjeta = str(tema["tarjeta"])
    color_overlay = str(tema["fondo_overlay"])
    color_texto_sec = str(tema["texto_secundario"])

    texto_fase = ft.Text(
        "SINCRONIZANDO EJERCICIOS Y DESCANSOS...",
        size=13,
        color=color_texto_sec,
        text_align=ft.TextAlign.CENTER,
    )
    barra_energia = ft.ProgressBar(
        width=220,
        height=6,
        value=0.0,
        color=color_primario,
        bgcolor=str(tema["primario_suave"]),
        border_radius=3,
    )
    icono = ft.Container(
        content=ft.Image(
            src=obtener_nombre_imagen("Icono de Racha.png"),
            width=88,
            height=88,
            fit=ft.BoxFit.CONTAIN,
        ),
        scale=0.4,
        opacity=0.0,
        animate_scale=ft.Animation(400, ft.AnimationCurve.ELASTIC_OUT),
        animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_IN),
    )
    pantalla_carga = ft.Container(
        content=ft.Container(
            content=ft.Column(
                controls=[
                    icono,
                    ft.Text(
                        "INICIANDO MODO ENTRENAMIENTO",
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=color_primario,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    texto_fase,
                    barra_energia,
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=18,
                tight=True,
            ),
            padding=32,
            bgcolor=color_tarjeta,
            border_radius=18,
            border=ft.Border.all(1, color_primario),
        ),
        expand=True,
        alignment=ft.Alignment(0, 0),
        bgcolor=color_overlay,
    )

    page.overlay.append(pantalla_carga)
    try:
        page.update()

        await asyncio.sleep(0.05)
        icono.scale = 1.15
        icono.opacity = 1.0
        barra_energia.value = 0.3
        page.update()

        await asyncio.sleep(0.35)
        icono.scale = 1.0
        barra_energia.value = 0.6
        texto_fase.value = "PREPARANDO SERIES DEL DÍA..."
        page.update()

        await asyncio.sleep(0.4)
        barra_energia.value = 1.0
        icono.scale = 1.25
        texto_fase.value = f"❄️ {mensaje_subtitulo} ❄️"
        texto_fase.color = color_primario
        page.update()

        await asyncio.sleep(0.3)
    finally:
        if pantalla_carga in page.overlay:
            page.overlay.remove(pantalla_carga)
            page.update()
