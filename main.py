import flet as ft

import base_datos
from temas import aplicar_tema_pagina
from utilidades import DIRECTORIO_IMAGENES, obtener_nombre_imagen
from vistas.vista_cliente import mostrar_informacion_cliente
from vistas.vista_comunidad import mostrar_comunidad
from vistas import vista_entrenamiento_activo
from vistas.vista_entrenamiento_activo import (
    limpiar_estado_entrenamiento_activo,
    mostrar_entrenamiento_activo,
)
from vistas.vista_inicio import (
    mostrar_menu_principal,
    reiniciar_estado_entrenamiento,
)
from vistas.vista_login import mostrar_login
from vistas.vista_rutinas import mostrar_detalle_rutina, mostrar_seccion_rutinas
from vistas.vista_historial import mostrar_historial


def main(page: ft.Page):
    base_datos.inicializar_bd()

    page.title = "IronTrack"
    page.padding = 0
    page.spacing = 0
    page.bgcolor = "#07111f"

    pantalla_actual = {"nombre": "login", "parametro": None}

    def actualizar_pantalla(nombre, parametro=None):
        if (
            pantalla_actual["nombre"] == "entrenamiento_activo"
            and nombre != "entrenamiento_activo"
        ):
            limpiar_estado_entrenamiento_activo(page)
        pantalla_actual["nombre"] = nombre
        pantalla_actual["parametro"] = parametro

    async def abrir_menu(_e):
        await page.show_drawer()

    def mostrar_inicio():
        mostrar_menu_principal(page, abrir_menu, actualizar_pantalla)

    def mostrar_login_actual(modo=None):
        mostrar_login(page, mostrar_inicio, actualizar_pantalla, modo)

    def mostrar_rutinas():
        mostrar_seccion_rutinas(
            page,
            abrir_menu,
            actualizar_pantalla,
            mostrar_detalle,
        )

    def mostrar_detalle(dia, grupo):
        mostrar_detalle_rutina(
            page,
            dia,
            grupo,
            abrir_menu,
            actualizar_pantalla,
            mostrar_rutinas,
        )

    def mostrar_cliente():
        mostrar_informacion_cliente(
            page,
            abrir_menu,
            actualizar_pantalla,
            cerrar_sesion_actual,
        )

    def cerrar_sesion_actual():
        limpiar_estado_entrenamiento_activo(page)
        base_datos.cerrar_sesion()
        reiniciar_estado_entrenamiento()
        mostrar_login_actual("login")

    def mostrar_comunidad_actual():
        mostrar_comunidad(page, abrir_menu, actualizar_pantalla)

    def mostrar_historial_actual():
        mostrar_historial(page, abrir_menu, actualizar_pantalla)

    async def al_seleccionar_opcion(e):
        indice = e.control.selected_index
        await page.close_drawer()

        if indice == 0:
            mostrar_inicio()
        elif indice == 1:
            mostrar_rutinas()
        elif indice == 2:
            mostrar_cliente()
        elif indice == 3:
            mostrar_comunidad_actual()
        elif indice == 4:
            mostrar_historial_actual()

    page.drawer = ft.NavigationDrawer(
        bgcolor="#0a192f",
        indicator_color="#1A0ef8ff",
        selected_index=0,
        controls=[
            ft.Container(height=20),
            ft.Text(
                "MENÚ IRONTRACK",
                weight=ft.FontWeight.BOLD,
                color="#0ef8ff",
                size=16,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Divider(thickness=1, color="#1AFFFFFF"),
            ft.NavigationDrawerDestination(
                icon=ft.Image(
                    src=obtener_nombre_imagen("Logo main.png"),
                    width=28,
                    height=28,
                    fit=ft.BoxFit.CONTAIN,
                ),
                label="Inicio",
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Image(
                    src=obtener_nombre_imagen("Logo rutinas.png"),
                    width=28,
                    height=28,
                    fit=ft.BoxFit.CONTAIN,
                ),
                label="Rutinas",
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Image(
                    src=obtener_nombre_imagen("Logo Cliente.png"),
                    width=28,
                    height=28,
                    fit=ft.BoxFit.CONTAIN,
                ),
                label="Información del cliente",
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Image(
                    src=obtener_nombre_imagen("Logo comunidad.png"),
                    width=28,
                    height=28,
                    fit=ft.BoxFit.CONTAIN,
                ),
                label="Logros",
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Image(
                    src=obtener_nombre_imagen("Logo historial.jpg"),
                    width=28,
                    height=28,
                    fit=ft.BoxFit.CONTAIN,
                ),
                label="Historial",
            ),
        ],
        on_change=al_seleccionar_opcion,
    )

    def al_cambiar_dimensiones(_e):
        if pantalla_actual["nombre"] == "login":
            mostrar_login_actual(pantalla_actual["parametro"])
        elif pantalla_actual["nombre"] == "inicio":
            mostrar_inicio()
        elif pantalla_actual["nombre"] == "rutinas":
            mostrar_rutinas()
        elif pantalla_actual["nombre"] == "detalle_rutina" and pantalla_actual["parametro"]:
            dia, grupo = pantalla_actual["parametro"]
            mostrar_detalle(dia, grupo)
        elif pantalla_actual["nombre"] == "cliente":
            mostrar_cliente()
        elif pantalla_actual["nombre"] == "comunidad":
            mostrar_comunidad_actual()
        elif pantalla_actual["nombre"] == "historial":
            mostrar_historial_actual()
        elif pantalla_actual["nombre"] == "entrenamiento_activo":
            estado_activo = (
                page.data.get("entrenamiento_activo")
                if isinstance(page.data, dict)
                else None
            )
            if isinstance(estado_activo, dict) and estado_activo.get("activo"):
                mostrar_entrenamiento_activo(
                    page=page,
                    dia=estado_activo["dia"],
                    grupo=estado_activo["grupo"],
                    ejercicios_datos=estado_activo["ejercicios_datos"],
                    abrir_menu=abrir_menu,
                    actualizar_pantalla=actualizar_pantalla,
                    volver_a_inicio=estado_activo["volver_a_inicio"],
                    restaurar_estado=True,
                    modalidad=estado_activo.get("modalidad"),
                )

    async def al_cambiar_ciclo_vida(e):
        if pantalla_actual["nombre"] == "entrenamiento_activo":
            await vista_entrenamiento_activo.manejar_cambio_ciclo_vida(
                page, getattr(e, "state", None)
            )

    page.on_resize = al_cambiar_dimensiones
    page.on_app_lifecycle_state_change = al_cambiar_ciclo_vida
    aplicar_tema_pagina(page)
    if base_datos.obtener_usuario_activo():
        mostrar_inicio()
    else:
        mostrar_login_actual()


if __name__ == "__main__":
    ft.run(main, assets_dir=str(DIRECTORIO_IMAGENES))
