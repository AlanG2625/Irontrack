from datetime import date, datetime
import math
from pathlib import Path
import sys

# Permite resolver imports desde la raíz si se ejecuta este archivo directamente
RUTA_RAIZ = Path(__file__).resolve().parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

import flet as ft

import base_datos
from componentes import crear_pantalla, encabezado, tarjeta_responsiva
from temas import aplicar_tema_pagina

COLOR_CIAN = "#0ef8ff"
COLOR_FONDO = "#07111f"
COLOR_TARJETA = "#0a192f"
OBJETIVOS_FISICOS = ("Perder Grasa", "Ganar Masa", "Mantenimiento")


def mostrar_informacion_cliente(
    page, abrir_menu, actualizar_pantalla, cerrar_sesion_actual
):
    actualizar_pantalla("cliente")
    usuario = base_datos.obtener_usuario_activo()
    if not usuario:
        return
    modalidad_activa = usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO
    tema = aplicar_tema_pagina(page, modalidad_activa)
    COLOR_CIAN = str(tema["primario"])
    COLOR_FONDO = str(tema["sobre_primario"])
    COLOR_TARJETA = str(tema["tarjeta"])
    usuario["dias_racha"] = base_datos.sincronizar_racha_usuario(usuario["id"])

    # Función corregida: sin conflicto entre wrap y expand
    def linea_dato(etiqueta, valor, color_valor="white"):
        return ft.Row(
            controls=[
                ft.Text(
                    etiqueta,
                    size=14,
                    weight=ft.FontWeight.BOLD,
                    color=COLOR_CIAN,
                ),
                ft.Text(str(valor), size=14, color=color_valor),
            ],
            spacing=8,
            wrap=True,
        )

    def abrir_modal_edicion(_e=None):
        nombre = ft.TextField(
            label="Nombre",
            value=usuario["nombre"],
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        edad = ft.TextField(
            label="Edad",
            value=str(usuario["edad"]),
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        peso_val_actual = float(usuario.get("peso") or 0.0)
        peso = ft.TextField(
            label="Peso (kg)",
            value=f"{peso_val_actual:.1f}" if peso_val_actual > 0 else "",
            hint_text="ej. 75.5",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        altura_val_actual = float(usuario.get("altura") or 0.0)
        altura = ft.TextField(
            label="Altura (cm)",
            value=f"{altura_val_actual:.1f}" if altura_val_actual > 0 else "",
            hint_text="ej. 175",
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
            col={"xs": 12, "sm": 4},
        )
        proximo_pago = ft.TextField(
            label="Fecha del próximo pago (YYYY-MM-DD)",
            value=usuario["proximo_pago"],
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        campo_gemini_key = ft.TextField(
            label="Gemini API Key (opcional)",
            value=usuario.get("gemini_api_key") or "",
            hint_text="AIza... para importar rutinas PDF",
            password=True,
            can_reveal_password=True,
            color="white",
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=COLOR_CIAN,
            text_size=13,
        )
        mensaje_error = ft.Text("", color="#ff4d4d", size=12)

        nivel_seleccionado = {"valor": usuario["nivel_experiencia"]}
        botones_nivel = {}
        modalidad_seleccionada = {
            "valor": usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO
        }
        botones_modalidad = {}
        objetivo_seleccionado = {
            "valor": usuario.get("objetivo") or "Mantenimiento"
        }
        botones_objetivo = {}

        def seleccionar_nivel(nivel):
            nivel_seleccionado["valor"] = nivel
            for opcion, boton in botones_nivel.items():
                activo = opcion == nivel
                boton.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                boton.border = ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF")
                boton.content.color = COLOR_FONDO if activo else "white"
            page.update()

        def seleccionar_modalidad(modalidad):
            modalidad_seleccionada["valor"] = modalidad
            for opcion, boton in botones_modalidad.items():
                activo = opcion == modalidad
                boton.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                boton.border = ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF")
                boton.content.color = COLOR_FONDO if activo else "white"
            page.update()

        def seleccionar_objetivo(objetivo):
            objetivo_seleccionado["valor"] = objetivo
            for opcion, boton in botones_objetivo.items():
                activo = opcion == objetivo
                boton.bgcolor = COLOR_CIAN if activo else "#14FFFFFF"
                boton.border = ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF")
                boton.content.color = COLOR_FONDO if activo else "white"
            page.update()

        opciones_nivel = []
        for nivel in base_datos.NIVELES_EXPERIENCIA:
            activo = nivel == nivel_seleccionado["valor"]
            boton = ft.Container(
                content=ft.Text(
                    nivel,
                    color=COLOR_FONDO if activo else "white",
                    weight=ft.FontWeight.BOLD,
                    size=12,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=ft.Padding(12, 8, 12, 8),
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF"),
                on_click=lambda _, opcion=nivel: seleccionar_nivel(opcion),
            )
            botones_nivel[nivel] = boton
            opciones_nivel.append(boton)

        opciones_modalidad = []
        for mod in base_datos.MODALIDADES:
            activo = mod == modalidad_seleccionada["valor"]
            boton = ft.Container(
                content=ft.Text(
                    mod,
                    color=COLOR_FONDO if activo else "white",
                    weight=ft.FontWeight.BOLD,
                    size=12,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=ft.Padding(12, 8, 12, 8),
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF"),
                on_click=lambda _, opcion=mod: seleccionar_modalidad(opcion),
            )
            botones_modalidad[mod] = boton
            opciones_modalidad.append(boton)

        opciones_objetivo = []
        for objetivo in OBJETIVOS_FISICOS:
            activo = objetivo == objetivo_seleccionado["valor"]
            boton = ft.Container(
                content=ft.Text(
                    objetivo,
                    color=COLOR_FONDO if activo else "white",
                    weight=ft.FontWeight.BOLD,
                    size=12,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=ft.Padding(12, 8, 12, 8),
                bgcolor=COLOR_CIAN if activo else "#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, COLOR_CIAN if activo else "#66FFFFFF"),
                on_click=lambda _, opcion=objetivo: seleccionar_objetivo(opcion),
            )
            botones_objetivo[objetivo] = boton
            opciones_objetivo.append(boton)

        def cerrar_modal(_e=None):
            page.overlay.clear()
            page.update()

        def guardar_perfil(_e):
            mensaje_error.value = ""
            if not nombre.value or not nombre.value.strip():
                mensaje_error.value = "El nombre es obligatorio."
                page.update()
                return
            if not proximo_pago.value or not proximo_pago.value.strip():
                mensaje_error.value = "La fecha del próximo pago es obligatoria."
                page.update()
                return
            try:
                peso_valor = float(peso.value.strip() or 0.0)
                altura_valor = float(altura.value.strip() or 0.0)
                if not math.isfinite(peso_valor) or not math.isfinite(altura_valor):
                    raise ValueError("El peso y la altura deben ser números válidos.")
                if peso_valor < 0 or altura_valor < 0:
                    raise ValueError("El peso y la altura no pueden ser negativos.")
                date.fromisoformat(proximo_pago.value.strip())
                base_datos.actualizar_perfil_usuario(
                    nombre.value,
                    edad.value,
                    nivel_seleccionado["valor"],
                    proximo_pago.value,
                    peso_valor,
                    altura_valor,
                    objetivo_seleccionado["valor"],
                    modalidad=modalidad_seleccionada["valor"],
                )
                base_datos.actualizar_gemini_api_key(
                    campo_gemini_key.value or "", usuario["id"]
                )
            except ValueError as error:
                mensaje_error.value = str(error)
                page.update()
                return
            cerrar_modal()
            mostrar_informacion_cliente(
                page, abrir_menu, actualizar_pantalla, cerrar_sesion_actual
            )

        modal = ft.Container(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    "EDITAR PERFIL Y NIVEL",
                                    size=18,
                                    weight=ft.FontWeight.BOLD,
                                    color=COLOR_CIAN,
                                ),
                                ft.Container(
                                    content=ft.Text(
                                        "✕", color="white", size=18, weight=ft.FontWeight.BOLD
                                    ),
                                    padding=6,
                                    border_radius=6,
                                    on_click=cerrar_modal,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        nombre,
                        ft.ResponsiveRow(controls=[edad, peso, altura], run_spacing=8),
                        proximo_pago,
                        campo_gemini_key,
                        ft.Text(
                            "OBJETIVO FÍSICO",
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        ft.Row(controls=opciones_objetivo, wrap=True, spacing=8),
                        ft.Text(
                            "MODALIDAD DE ENTRENAMIENTO",
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        ft.Row(controls=opciones_modalidad, wrap=True, spacing=8),
                        ft.Text(
                            "NIVEL DE EXPERIENCIA",
                            color=COLOR_CIAN,
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        ft.Row(controls=opciones_nivel, wrap=True, spacing=8),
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
                                        "GUARDAR",
                                        color=COLOR_FONDO,
                                        weight=ft.FontWeight.BOLD,
                                        size=13,
                                    ),
                                    padding=ft.Padding(14, 10, 14, 10),
                                    bgcolor=COLOR_CIAN,
                                    border_radius=8,
                                    on_click=guardar_perfil,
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
                width=500,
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

    # Cálculo dinámico de IMC
    peso_usuario = float(usuario.get("peso") or 0.0)
    altura_usuario = float(usuario.get("altura") or 0.0)
    if peso_usuario > 0 and altura_usuario > 0:
        imc = peso_usuario / ((altura_usuario / 100) ** 2)
        if imc < 18.5:
            estado_imc = "Bajo peso"
            color_imc = COLOR_CIAN
        elif imc < 25:
            estado_imc = "Normal"
            color_imc = COLOR_CIAN
        elif imc < 30:
            estado_imc = "Sobrepeso"
            color_imc = "#FF9800"
        else:
            estado_imc = "Obesidad"
            color_imc = "#ff4d4d"
        texto_imc = f"{imc:.1f} ({estado_imc})"
    else:
        texto_imc = "Faltan datos"
        color_imc = "#A0AEC0"

    # Estado visual de membresía
    color_membresia = COLOR_CIAN
    try:
        fecha_pago = date.fromisoformat(usuario["proximo_pago"])
        dias_para_pago = (fecha_pago - datetime.now().date()).days
        if dias_para_pago > 5:
            texto_membresia = f"MEMBRESÍA ACTIVA · {dias_para_pago} DÍAS RESTANTES"
        elif dias_para_pago >= 0:
            color_membresia = "#FF9800"
            texto_membresia = f"¡PRONTO A VENCER! · {dias_para_pago} DÍAS"
        else:
            color_membresia = "#ff4d4d"
            texto_membresia = f"MEMBRESÍA VENCIDA ({abs(dias_para_pago)} DÍAS)"
    except (TypeError, ValueError):
        color_membresia = "#ff4d4d"
        texto_membresia = "FECHA DE MEMBRESÍA INVÁLIDA"

    modalidad_actual = usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO

    def cambiar_modalidad_rapido(nueva_modalidad):
        if nueva_modalidad == modalidad_actual:
            return
        base_datos.actualizar_modalidad_usuario(nueva_modalidad, usuario["id"])
        mostrar_informacion_cliente(
            page, abrir_menu, actualizar_pantalla, cerrar_sesion_actual
        )

    chips_modalidad_perfil = [
        ft.Container(
            content=ft.Text(
                mod,
                color=COLOR_FONDO if mod == modalidad_actual else "white",
                weight=ft.FontWeight.BOLD,
                size=11,
            ),
            padding=ft.Padding(10, 5, 10, 5),
            bgcolor=COLOR_CIAN if mod == modalidad_actual else "#14FFFFFF",
            border_radius=12,
            border=ft.Border.all(
                1.2, COLOR_CIAN if mod == modalidad_actual else "#33FFFFFF"
            ),
            on_click=lambda _, opcion=mod: cambiar_modalidad_rapido(opcion),
        )
        for mod in base_datos.MODALIDADES
    ]

    # Construcción de la tarjeta de perfil
    tarjeta_perfil = ft.Column(
        controls=[
            linea_dato("Nombre:", usuario["nombre"]),
            linea_dato("Correo electrónico:", usuario["correo"]),
            linea_dato("Edad:", f"{usuario['edad']} años"),
            ft.Row(
                controls=[
                    ft.Text(
                        "Modalidad:",
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=COLOR_CIAN,
                    ),
                    ft.Row(controls=chips_modalidad_perfil, wrap=True, spacing=6),
                ],
                spacing=8,
                wrap=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                controls=[
                    ft.Text(
                        "Nivel de experiencia:",
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=COLOR_CIAN,
                    ),
                    ft.Container(
                        content=ft.Text(
                            usuario["nivel_experiencia"].upper(),
                            color=COLOR_FONDO,
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        padding=ft.Padding(10, 4, 10, 4),
                        bgcolor=COLOR_CIAN,
                        border_radius=12,
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
            ft.Row(
                controls=[
                    ft.Text(
                        "Objetivo físico:",
                        size=14,
                        weight=ft.FontWeight.BOLD,
                        color=COLOR_CIAN,
                    ),
                    ft.Container(
                        content=ft.Text(
                            (usuario.get("objetivo") or "Mantenimiento").upper(),
                            color="white",
                            weight=ft.FontWeight.BOLD,
                            size=12,
                        ),
                        padding=ft.Padding(10, 4, 10, 4),
                        bgcolor="#24FFFFFF",
                        border_radius=12,
                        border=ft.Border.all(1, "#33FFFFFF"),
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
            ft.Divider(thickness=1, color="#22FFFFFF"),
            # Bloque de métricas de salud (Peso, Altura, IMC)
            ft.ResponsiveRow(
                controls=[
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text("PESO", size=11, color="#A0AEC0", weight=ft.FontWeight.BOLD),
                                ft.Text(f"{peso_usuario:.1f} kg" if peso_usuario > 0 else "---", size=15, color="white", weight=ft.FontWeight.BOLD),
                            ],
                            spacing=2,
                        ),
                        col={"xs": 6, "sm": 4},
                    ),
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text("ALTURA", size=11, color="#A0AEC0", weight=ft.FontWeight.BOLD),
                                ft.Text(f"{altura_usuario:.1f} cm" if altura_usuario > 0 else "---", size=15, color="white", weight=ft.FontWeight.BOLD),
                            ],
                            spacing=2,
                        ),
                        col={"xs": 6, "sm": 4},
                    ),
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text("IMC CALCULADO", size=11, color="#A0AEC0", weight=ft.FontWeight.BOLD),
                                ft.Text(texto_imc, size=13, color=color_imc, weight=ft.FontWeight.BOLD),
                            ],
                            spacing=2,
                        ),
                        col={"xs": 12, "sm": 4},
                    ),
                ],
                run_spacing=8,
            ),
            ft.Divider(thickness=1, color="#22FFFFFF"),
            # Indicador de estado de la membresía con su color correspondiente
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Text("●", color=color_membresia, size=16),
                        ft.Text(
                            texto_membresia,
                            color=color_membresia,
                            size=13,
                            weight=ft.FontWeight.BOLD,
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
                padding=10,
                bgcolor="#14FFFFFF",
                border_radius=8,
                border=ft.Border.all(1.5, color_membresia),
            ),
            linea_dato("Próximo pago:", usuario["proximo_pago"]),
            linea_dato("Días de racha:", f"{usuario['dias_racha']} días"),
        ],
        spacing=12,
    )

    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Text(
                "PERFIL DEL ATLETA",
                size=22,
                weight=ft.FontWeight.BOLD,
                color=COLOR_CIAN,
                text_align=ft.TextAlign.CENTER,
            ),
            tarjeta_responsiva(tarjeta_perfil),
            ft.Container(
                content=ft.Text(
                    "EDITAR PERFIL Y NIVEL",
                    color=COLOR_FONDO,
                    weight=ft.FontWeight.BOLD,
                    size=13,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=12,
                bgcolor=COLOR_CIAN,
                border_radius=8,
                on_click=abrir_modal_edicion,
            ),
            ft.Container(
                content=ft.Text(
                    "CERRAR SESIÓN",
                    color="#ff4d4d",
                    weight=ft.FontWeight.BOLD,
                    size=13,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=12,
                bgcolor="#1Aff4d4d",
                border_radius=8,
                border=ft.Border.all(1, "#ff4d4d"),
                on_click=lambda _: cerrar_sesion_actual(),
            ),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    if page.drawer:
        page.drawer.selected_index = 2
    page.add(crear_pantalla(contenido, modalidad=modalidad_activa))
    page.update()


if __name__ == "__main__":
    from main import main
    from utilidades import DIRECTORIO_IMAGENES

    ft.run(main, assets_dir=str(DIRECTORIO_IMAGENES))