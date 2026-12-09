from datetime import date, timedelta

import flet as ft

import base_datos
from componentes import crear_pantalla
from utilidades import obtener_nombre_imagen


COLOR_CIAN = "#0ef8ff"
COLOR_FONDO = "#07111f"
COLOR_TARJETA = "#0a192f"
COLOR_ERROR = "#ff4d4d"


def mostrar_login(page, al_autenticar, actualizar_pantalla, modo=None):
    def renderizar(vista):
        hay_usuarios = base_datos.hay_usuarios_registrados()
        if not hay_usuarios:
            vista = "registro"
        actualizar_pantalla("login", vista)

        mensaje_error = ft.Text(
            "",
            color=COLOR_ERROR,
            size=13,
            text_align=ft.TextAlign.CENTER,
        )

        def crear_campo(label, password=False, value=None):
            return ft.TextField(
                label=label,
                value=value,
                password=password,
                color="white",
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=COLOR_CIAN,
                label_style=ft.TextStyle(color="#A0AEC0"),
                text_size=14,
                border_radius=8,
            )

        campos = []
        selector_nivel = {"valor": "Principiante"}
        botones_nivel = {}
        selector_modalidad = {"valor": base_datos.MODALIDAD_DEFECTO}
        botones_modalidad = {}

        def seleccionar_nivel(nivel):
            selector_nivel["valor"] = nivel
            for nombre, boton in botones_nivel.items():
                seleccionado = nombre == nivel
                boton.bgcolor = COLOR_CIAN if seleccionado else "#14FFFFFF"
                boton.border = ft.Border(
                    left=ft.BorderSide(1.5, COLOR_CIAN if seleccionado else "#66FFFFFF"),
                    top=ft.BorderSide(1.5, COLOR_CIAN if seleccionado else "#66FFFFFF"),
                    right=ft.BorderSide(1.5, COLOR_CIAN if seleccionado else "#66FFFFFF"),
                    bottom=ft.BorderSide(1.5, COLOR_CIAN if seleccionado else "#66FFFFFF"),
                )
                boton.content.color = COLOR_FONDO if seleccionado else "white"
            page.update()

        def seleccionar_modalidad(modalidad):
            selector_modalidad["valor"] = modalidad
            for nombre, boton in botones_modalidad.items():
                seleccionado = nombre == modalidad
                boton.bgcolor = COLOR_CIAN if seleccionado else "#14FFFFFF"
                boton.border = ft.Border.all(
                    1.5, COLOR_CIAN if seleccionado else "#66FFFFFF"
                )
                boton.content.color = COLOR_FONDO if seleccionado else "white"
            page.update()

        controles_formulario = []
        if vista == "registro":
            campo_nombre = crear_campo("Nombre")
            campo_correo = crear_campo("Correo electrónico")
            campo_password = crear_campo("Contraseña", password=True)
            campo_edad = crear_campo("Edad")
            fecha_sugerida = (date.today() + timedelta(days=30)).isoformat()
            campo_pago = crear_campo("Fecha de próximo pago (YYYY-MM-DD)", value=fecha_sugerida)
            campos = [
                campo_nombre,
                campo_correo,
                campo_password,
                campo_edad,
                campo_pago,
            ]
            controles_formulario.extend(
                [
                    campo_nombre,
                    campo_correo,
                    campo_password,
                    campo_edad,
                    campo_pago,
                    ft.Text(
                        "MODALIDAD DE ENTRENAMIENTO",
                        color=COLOR_CIAN,
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                ]
            )
            botones_mod_fila = []
            for mod in base_datos.MODALIDADES:
                activo_mod = mod == selector_modalidad["valor"]
                boton_mod = ft.Container(
                    content=ft.Text(
                        mod,
                        color=COLOR_FONDO if activo_mod else "white",
                        weight=ft.FontWeight.BOLD,
                        size=12,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    padding=ft.Padding(12, 10, 12, 10),
                    bgcolor=COLOR_CIAN if activo_mod else "#14FFFFFF",
                    border_radius=8,
                    border=ft.Border.all(1.5, COLOR_CIAN if activo_mod else "#66FFFFFF"),
                    expand=1,
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, opcion=mod: seleccionar_modalidad(opcion),
                )
                botones_modalidad[mod] = boton_mod
                botones_mod_fila.append(boton_mod)
            controles_formulario.append(
                ft.Row(controls=botones_mod_fila, spacing=8)
            )
            controles_formulario.append(
                ft.Text(
                    "NIVEL DE EXPERIENCIA",
                    color=COLOR_CIAN,
                    weight=ft.FontWeight.BOLD,
                    size=13,
                )
            )
            for nivel in base_datos.NIVELES_EXPERIENCIA:
                boton = ft.Container(
                    content=ft.Text(
                        nivel,
                        color=COLOR_FONDO if nivel == "Principiante" else "white",
                        weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    padding=12,
                    bgcolor=COLOR_CIAN if nivel == "Principiante" else "#14FFFFFF",
                    border_radius=8,
                    border=ft.Border(
                        left=ft.BorderSide(1.5, COLOR_CIAN if nivel == "Principiante" else "#66FFFFFF"),
                        top=ft.BorderSide(1.5, COLOR_CIAN if nivel == "Principiante" else "#66FFFFFF"),
                        right=ft.BorderSide(1.5, COLOR_CIAN if nivel == "Principiante" else "#66FFFFFF"),
                        bottom=ft.BorderSide(1.5, COLOR_CIAN if nivel == "Principiante" else "#66FFFFFF"),
                    ),
                    on_click=lambda _, opcion=nivel: seleccionar_nivel(opcion),
                )
                botones_nivel[nivel] = boton
                controles_formulario.append(boton)
        else:
            campo_correo = crear_campo("Correo electrónico")
            campo_password = crear_campo("Contraseña", password=True)
            campos = [campo_correo, campo_password]
            controles_formulario.extend(campos)

        def enviar(_e):
            mensaje_error.value = ""
            valores = [campo.value.strip() if campo.value else "" for campo in campos]
            if any(not valor for valor in valores):
                mensaje_error.value = "Completa todos los campos."
                page.update()
                return

            if vista == "registro":
                nombre, correo, password, edad, proximo_pago = valores
                if "@" not in correo or correo.startswith("@") or correo.endswith("@"):
                    mensaje_error.value = "Escribe un correo electrónico válido."
                    page.update()
                    return
                try:
                    date.fromisoformat(proximo_pago)
                    base_datos.registrar_usuario(
                        nombre,
                        correo,
                        password,
                        edad,
                        selector_nivel["valor"],
                        proximo_pago,
                        modalidad=selector_modalidad["valor"],
                    )
                except ValueError as error:
                    mensaje_error.value = str(error)
                    page.update()
                    return
            elif not base_datos.iniciar_sesion(valores[0], valores[1]):
                mensaje_error.value = "Correo o contraseña incorrectos."
                page.update()
                return

            al_autenticar()

        titulo = "REGISTRO DE NUEVO ATLETA" if vista == "registro" else "INICIAR SESIÓN"
        texto_boton = "CREAR CUENTA" if vista == "registro" else "ENTRAR"

        controles = [
            ft.Image(
                src=obtener_nombre_imagen("Logo principal.png"),
                width=190,
                height=95,
                fit=ft.BoxFit.CONTAIN,
            ),
            ft.Text(
                titulo,
                size=21,
                weight=ft.FontWeight.BOLD,
                color=COLOR_CIAN,
                text_align=ft.TextAlign.CENTER,
            ),
            *controles_formulario,
            mensaje_error,
            ft.Container(
                content=ft.Text(
                    texto_boton,
                    color=COLOR_FONDO,
                    weight=ft.FontWeight.BOLD,
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                ),
                padding=14,
                bgcolor=COLOR_CIAN,
                border_radius=8,
                alignment=ft.Alignment(0, 0),
                on_click=enviar,
            ),
        ]

        if hay_usuarios:
            texto_cambio = (
                "¿Ya tienes cuenta? Inicia sesión"
                if vista == "registro"
                else "¿Nuevo en IronTrack? Crea tu cuenta"
            )
            destino = "login" if vista == "registro" else "registro"
            controles.append(
                ft.Container(
                    content=ft.Text(
                        texto_cambio,
                        color=COLOR_CIAN,
                        size=13,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    padding=8,
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, siguiente=destino: renderizar(siguiente),
                )
            )

        formulario = ft.Column(
            controls=controles,
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            tight=True,
        )
        tarjeta = ft.Container(
            content=formulario,
            width=500,
            padding=24,
            bgcolor="#E60a192f",
            border_radius=14,
            border=ft.Border(
                left=ft.BorderSide(1.5, COLOR_CIAN),
                top=ft.BorderSide(1.5, COLOR_CIAN),
                right=ft.BorderSide(1.5, COLOR_CIAN),
                bottom=ft.BorderSide(1.5, COLOR_CIAN),
            ),
        )
        contenido = ft.Container(
            content=ft.Column(
                controls=[tarjeta],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
            expand=True,
            alignment=ft.Alignment(0, 0),
        )
        page.controls.clear()
        page.add(crear_pantalla(contenido))
        page.update()

    renderizar(modo or ("registro" if not base_datos.hay_usuarios_registrados() else "login"))
