import asyncio
from datetime import date, datetime
import inspect
from pathlib import Path
import re
import sys

# Permite encontrar los módulos de la raíz aunque se ejecute este archivo directamente
RUTA_RAIZ = Path(__file__).resolve().parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

import flet as ft

import base_datos
from componentes import crear_pantalla, crear_vista_ejercicios, encabezado
from temas import aplicar_tema_pagina
from utilidades import DIAS_SEMANA_ESPANOL, calcular_escala, obtener_nombre_imagen
from vistas.vista_entrenamiento_activo import mostrar_entrenamiento_activo
from vistas.vista_modo_entrenamiento import ejecutar_pantalla_carga

# Control en memoria para evitar registrar la racha más de una vez por sesión
entrenamiento_completado_hoy = False


def reiniciar_estado_entrenamiento():
    global entrenamiento_completado_hoy
    entrenamiento_completado_hoy = False


def _mostrar_snackbar(page: ft.Page, snack: ft.SnackBar) -> None:
    page.snack_bar = snack
    snack.open = True
    if hasattr(page, "show_dialog"):
        try:
            page.show_dialog(snack)
        except Exception:
            pass
    page.update()


def _extraer_series_entero(val) -> int:
    coincidencias = re.findall(r"\d+", str(val or ""))
    return int(coincidencias[0]) if coincidencias else 0


def registrar_entrenamiento_rapido(
    usuario_id: int,
    dia_hoy: str,
    grupo_hoy: str,
    filas_rutina: list[dict],
    fecha_iso: str | None = None,
    modalidad: str | None = None,
) -> tuple[int, bool]:
    fecha_efectiva = fecha_iso or date.today().isoformat()
    if base_datos.verificar_entrenamiento_hoy(usuario_id, fecha_efectiva):
        return (base_datos.sincronizar_racha_usuario(usuario_id, fecha_efectiva), False)

    ejercicios_completados = len(filas_rutina)
    series_totales = sum(
        _extraer_series_entero(fila.get("series")) for fila in filas_rutina
    )
    grupo_muscular = grupo_hoy if filas_rutina else "DESCANSO"

    nueva_racha = base_datos.incrementar_racha_usuario(usuario_id, fecha_efectiva)
    base_datos.guardar_sesion_entrenamiento(
        usuario_id=usuario_id,
        fecha=fecha_efectiva,
        dia_semana=dia_hoy,
        grupo_muscular=grupo_muscular,
        ejercicios_completados=ejercicios_completados,
        series_totales=series_totales,
        duracion_minutos=0,
        rpe=None,
        notas="Registro rápido",
        modalidad=modalidad,
    )
    return (nueva_racha, True)


def mostrar_menu_principal(page: ft.Page, abrir_menu, actualizar_pantalla):
    global entrenamiento_completado_hoy

    actualizar_pantalla("inicio")
    escala = calcular_escala(page)
    ancho_pantalla = page.width or 400
    dia_hoy = DIAS_SEMANA_ESPANOL.get(datetime.now().weekday(), "Lunes")

    # 1. Consultar usuario, racha y rutina de hoy
    usuario = base_datos.obtener_usuario_activo()
    modalidad = (
        (usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO)
        if usuario
        else base_datos.MODALIDAD_DEFECTO
    )
    tema = aplicar_tema_pagina(page, modalidad)
    color_primario = str(tema["primario"])
    color_sobre = str(tema["sobre_primario"])
    color_suave = str(tema["primario_suave"])
    color_texto = str(tema["texto"])
    if usuario:
        racha = base_datos.sincronizar_racha_usuario(usuario["id"])
        entrenamiento_completado_hoy = base_datos.verificar_entrenamiento_hoy(
            usuario["id"]
        )
        filas_rutina = base_datos.obtener_rutina_dia(
            dia_hoy, usuario["nivel_experiencia"], usuario["id"], modalidad=modalidad
        )
    else:
        racha = 0
        entrenamiento_completado_hoy = False
        filas_rutina = []

    nombre_usuario = usuario["nombre"] if usuario else "Atleta"

    if filas_rutina:
        grupo_hoy = filas_rutina[0]["grupo_muscular"]
        ejercicios_hoy = [
            (fila["ejercicio"], fila["series"], fila["repeticiones"], fila["descanso"])
            for fila in filas_rutina
        ]
        datos_vista = filas_rutina
    else:
        grupo_hoy = "DESCANSO"
        ejercicios_hoy = [("DESCANSO TOTAL", "0", "0", "---")]
        datos_vista = ejercicios_hoy

    # 2. Generar tabla/tarjetas de ejercicios responsivas
    vista_ejercicios = crear_vista_ejercicios(
        datos_vista, escala, ancho_pantalla, modalidad=modalidad
    )

    # 3. Componentes de Racha (Centrados con animación Pop & Tilt)
    contenedor_icono_racha = ft.Container(
        content=ft.Image(
            src=obtener_nombre_imagen("Icono de Racha.png"),
            width=round(54 * escala),
            height=round(54 * escala),
            fit=ft.BoxFit.CONTAIN,
        ),
        scale=1.0,
        rotate=0.0,
        animate_scale=220,
        animate_rotation=220,
    )

    texto_racha = ft.Text(
        f"DÍAS DE RACHA: {racha}",
        size=round(15 * escala),
        color="white",
        weight=ft.FontWeight.BOLD,
    )

    fila_racha_centrada = ft.Row(
        controls=[
            contenedor_icono_racha,
            texto_racha,
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=10,
    )

    # 4. Botones de Acción (Modo Activo y Marcado Rápido)
    ancho_disponible = max(240, ancho_pantalla - 32)
    ancho_boton = min(round(350 * escala), ancho_disponible)

    def iniciar_modo_entrenamiento(page, volver_a_inicio):
        sig = inspect.signature(mostrar_entrenamiento_activo)
        acepta_modalidad = "modalidad" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        if acepta_modalidad:
            mostrar_entrenamiento_activo(
                page=page,
                dia=dia_hoy,
                grupo=grupo_hoy,
                ejercicios_datos=filas_rutina,
                abrir_menu=abrir_menu,
                actualizar_pantalla=actualizar_pantalla,
                volver_a_inicio=volver_a_inicio,
                modalidad=modalidad,
            )
        else:
            mostrar_entrenamiento_activo(
                page=page,
                dia=dia_hoy,
                grupo=grupo_hoy,
                ejercicios_datos=ejercicios_hoy,
                abrir_menu=abrir_menu,
                actualizar_pantalla=actualizar_pantalla,
                volver_a_inicio=volver_a_inicio,
            )

    async def al_clickear_iniciar(_e):
        if grupo_hoy == "DESCANSO" or not filas_rutina:
            _mostrar_snackbar(
                page,
                ft.SnackBar(
                    content=ft.Text(
                        "Hoy es día de descanso programado. Puedes explorar rutinas en la sección Rutinas.",
                        color=color_sobre,
                        weight=ft.FontWeight.BOLD,
                    ),
                    bgcolor=color_primario,
                    duration=3500,
                ),
            )
            return

        volver_a_inicio = lambda: mostrar_menu_principal(
            page, abrir_menu, actualizar_pantalla
        )
        await ejecutar_pantalla_carga(page, "FORJANDO DISCIPLINA", modalidad=modalidad)
        iniciar_modo_entrenamiento(page, volver_a_inicio)

    boton_modo_activo = ft.Container(
        content=ft.Row(
            controls=[
                ft.Text(
                    "⚡ INICIAR ENTRENAMIENTO GUIADO",
                    color=color_sobre,
                    weight=ft.FontWeight.BOLD,
                    size=round(13 * escala),
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        width=ancho_boton,
        height=round(48 * escala),
        bgcolor=color_primario,
        border_radius=12,
        alignment=ft.Alignment(0, 0),
        ink=True,
        on_click=al_clickear_iniciar,
    )

    texto_boton = ft.Text(
        "✓ ENTRENAMIENTO COMPLETADO HOY"
        if entrenamiento_completado_hoy
        else "REGISTRO RÁPIDO (SIN GUIAR)",
        color=color_primario if entrenamiento_completado_hoy else color_texto,
        weight=ft.FontWeight.BOLD,
        size=round(12 * escala),
        text_align=ft.TextAlign.CENTER,
    )

    async def completar_entrenamiento(e):
        global entrenamiento_completado_hoy
        if not usuario:
            return
        if entrenamiento_completado_hoy:
            return

        nueva_racha, registrado = registrar_entrenamiento_rapido(
            usuario["id"], dia_hoy, grupo_hoy, filas_rutina, modalidad=modalidad
        )
        entrenamiento_completado_hoy = True

        # Cambiar apariencia a completado
        texto_boton.value = "✓ ENTRENAMIENTO COMPLETADO HOY"
        texto_boton.color = color_primario
        boton_racha.bgcolor = color_suave
        boton_racha.border = ft.Border.all(1.5, color_primario)
        boton_racha.on_click = None

        texto_racha.value = f"DÍAS DE RACHA: {nueva_racha}"
        if not registrado:
            page.update()
            return

        texto_racha.color = color_primario
        page.update()

        # Secuencia de animación en el icono
        contenedor_icono_racha.scale = 1.35
        contenedor_icono_racha.rotate = 0.12
        page.update()
        await asyncio.sleep(0.22)

        contenedor_icono_racha.scale = 0.92
        contenedor_icono_racha.rotate = -0.06
        page.update()
        await asyncio.sleep(0.18)

        contenedor_icono_racha.scale = 1.0
        contenedor_icono_racha.rotate = 0.0
        texto_racha.color = color_texto
        page.update()

        # Mensaje de confirmación
        _mostrar_snackbar(
            page,
            ft.SnackBar(
                content=ft.Text(
                    f"¡Entrenamiento registrado! Racha: {nueva_racha} días.",
                    color=color_sobre,
                    weight=ft.FontWeight.BOLD,
                ),
                bgcolor=color_primario,
                duration=3000,
            ),
        )

    boton_racha = ft.Container(
        content=texto_boton,
        width=ancho_boton,
        height=round(42 * escala),
        bgcolor=color_suave if entrenamiento_completado_hoy else "#14FFFFFF",
        border_radius=10,
        alignment=ft.Alignment(0, 0),
        border=ft.Border.all(1, color_primario if entrenamiento_completado_hoy else "#33FFFFFF"),
        on_click=None if entrenamiento_completado_hoy else completar_entrenamiento,
    )

    # 5. Ensamble de la pantalla principal
    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            f"BIENVENIDO {nombre_usuario.upper()}",
                            size=round(22 * escala),
                            weight=ft.FontWeight.BOLD,
                            color=color_texto,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Text(
                            f"RUTINA DE HOY ({dia_hoy.upper()}): {grupo_hoy.upper()}",
                            size=round(16 * escala),
                            weight=ft.FontWeight.BOLD,
                            color=color_primario,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"MODALIDAD: {modalidad.upper()}",
                                size=round(11 * escala),
                                weight=ft.FontWeight.BOLD,
                                color=color_primario,
                            ),
                            padding=ft.Padding(10, 3, 10, 3),
                            bgcolor=color_suave,
                            border_radius=10,
                            border=ft.Border.all(1, color_primario),
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=5,
                ),
                alignment=ft.Alignment(0, 0),
                margin=ft.Margin(0, 10, 0, 10),
            ),
            vista_ejercicios,
            # Sección inferior centrada: Botones + Racha
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[boton_modo_activo],
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        ft.Row(
                            controls=[boton_racha],
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        fila_racha_centrada,
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                margin=ft.Margin(0, 12, 0, 16),
            ),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    if page.drawer:
        page.drawer.selected_index = 0
    page.add(crear_pantalla(contenido, modalidad=modalidad))
    page.update()


if __name__ == "__main__":
    from main import main
    from utilidades import DIRECTORIO_IMAGENES

    ft.run(main, assets_dir=str(DIRECTORIO_IMAGENES))