import asyncio
import inspect
from pathlib import Path

import flet as ft

import base_datos
from componentes import (
    crear_pantalla,
    crear_vista_ejercicios,
    encabezado,
    obtener_etiquetas_editor,
)
import importador_pdf
from temas import aplicar_tema_pagina, obtener_tema_modalidad
from utilidades import calcular_escala, obtener_nombre_imagen
from vistas.vista_entrenamiento_activo import mostrar_entrenamiento_activo


def _mostrar_snackbar(page, snack: ft.SnackBar) -> None:
    page.snack_bar = snack
    snack.open = True
    if hasattr(page, "show_dialog"):
        try:
            page.show_dialog(snack)
        except Exception:
            pass
    page.update()


def crear_file_picker(page):
    if not isinstance(getattr(page, "data", None), dict):
        page.data = {}
    servicios = page.data.setdefault("_servicios", {})
    picker = servicios.get("file_picker")
    if picker is None:
        picker = ft.FilePicker()
        servicios["file_picker"] = picker
        if hasattr(page, "services") and isinstance(page.services, list):
            if picker not in page.services:
                page.services.append(picker)
    return picker


def abrir_modal_previsualizacion_pdf(
    page,
    rutina_importada: dict | list,
    modalidad_usuario: str,
    nivel_usuario: str,
    usuario_id: int,
    mostrar_rutinas,
):
    if isinstance(rutina_importada, dict):
        dias_lista = rutina_importada.get("dias") or []
        modalidad_inicial = rutina_importada.get("modalidad") or modalidad_usuario
    else:
        dias_lista = list(rutina_importada or [])
        modalidad_inicial = modalidad_usuario

    modalidad_estado = {"valor": modalidad_inicial}
    tema = obtener_tema_modalidad(modalidad_inicial)
    color_primario = str(tema["primario"])
    color_sobre = str(tema["sobre_primario"])
    color_tarjeta = str(tema["tarjeta"])
    color_texto = str(tema["texto"])
    color_texto_sec = str(tema["texto_secundario"])

    dd_modalidad = ft.Dropdown(
        label="Modalidad destino",
        value=modalidad_estado["valor"],
        options=[
            ft.dropdown.Option(key=mod, text=mod)
            for mod in base_datos.MODALIDADES
        ],
        color=color_texto,
        bgcolor="#14FFFFFF",
        border_color="#33FFFFFF",
        focused_border_color=color_primario,
        text_size=13,
        on_select=lambda e: modalidad_estado.__setitem__(
            "valor",
            (
                getattr(e, "data", None)
                or (e.control.value if getattr(e, "control", None) else None)
                or dd_modalidad.value
                or modalidad_usuario
            ),
        ),
    )

    dias_modelo = []
    columna_dias = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO)
    mensaje_error = ft.Text("", color="#ff4d4d", size=12)

    for dia_item in dias_lista:
        dia_nombre = dia_item.get("dia_semana", "Lunes")
        tf_grupo = ft.TextField(
            label=f"Enfoque / Grupo ({dia_nombre})",
            value=dia_item.get("grupo_muscular") or "ENTRENAMIENTO",
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=13,
        )
        filas_dia = []
        columna_ej_dia = ft.Column(spacing=8)

        def agregar_fila_preview(ej_data, lista_destino=filas_dia, col_destino=columna_ej_dia):
            tf_ej = ft.TextField(
                label="Ejercicio",
                value=str(ej_data.get("ejercicio") or ""),
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=12,
                expand=True,
            )
            tf_ser = ft.TextField(
                label="Series",
                value=str(ej_data.get("series") or "3"),
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=12,
                col={"xs": 6, "sm": 3},
            )
            tf_rep = ft.TextField(
                label="Reps / Tiempo / Dist.",
                value=str(ej_data.get("repeticiones") or "10"),
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=12,
                col={"xs": 6, "sm": 3},
            )
            tf_desc = ft.TextField(
                label="Descanso",
                value=str(ej_data.get("descanso") or "90 SEG"),
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=12,
                col={"xs": 6, "sm": 3},
            )
            tf_desc_ej = ft.TextField(
                label="Descanso entre ejercicios",
                value=str(
                    ej_data.get("descanso_ejercicio")
                    or base_datos.DESCANSO_EJERCICIO_DEFECTO
                ),
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=12,
                col={"xs": 6, "sm": 3},
            )
            bloque_inicial = ej_data.get("bloque_id")
            tf_bloque = ft.TextField(
                label="Bloque circuito (vacío = individual)",
                value=str(bloque_inicial) if bloque_inicial is not None else "",
                color=color_texto,
                bgcolor="#14FFFFFF",
                border_color="#33FFFFFF",
                focused_border_color=color_primario,
                text_size=11,
            )
            fila_reg = {
                "ejercicio": tf_ej,
                "series": tf_ser,
                "repeticiones": tf_rep,
                "descanso": tf_desc,
                "descanso_ejercicio": tf_desc_ej,
                "bloque_id": tf_bloque,
                "contenedor": None,
            }

            def eliminar_preview(_e):
                if fila_reg in lista_destino:
                    lista_destino.remove(fila_reg)
                if fila_reg["contenedor"] in col_destino.controls:
                    col_destino.controls.remove(fila_reg["contenedor"])
                page.update()

            tarjeta_ej = ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                tf_ej,
                                ft.Container(
                                    content=ft.Text(
                                        "✕",
                                        color="#ff4d4d",
                                        weight=ft.FontWeight.BOLD,
                                        size=13,
                                    ),
                                    padding=ft.Padding(10, 8, 10, 8),
                                    bgcolor="#1Aff4d4d",
                                    border_radius=6,
                                    tooltip="Quitar ejercicio",
                                    on_click=eliminar_preview,
                                ),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.ResponsiveRow(
                            controls=[tf_ser, tf_rep, tf_desc, tf_desc_ej],
                            run_spacing=6,
                        ),
                        tf_bloque,
                    ],
                    spacing=6,
                ),
                padding=10,
                bgcolor="#0DFFFFFF",
                border_radius=8,
                border=ft.Border.all(0.8, "#33FFFFFF"),
            )
            fila_reg["contenedor"] = tarjeta_ej
            lista_destino.append(fila_reg)
            col_destino.controls.append(tarjeta_ej)

        for ej in dia_item.get("ejercicios") or []:
            agregar_fila_preview(ej)

        tarjeta_dia = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        dia_nombre.upper(),
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=color_primario,
                    ),
                    tf_grupo,
                    columna_ej_dia,
                ],
                spacing=8,
            ),
            padding=12,
            bgcolor="#14FFFFFF",
            border_radius=10,
            border=ft.Border(
                left=ft.BorderSide(2.5, color_primario),
                top=ft.BorderSide(0.5, "#33FFFFFF"),
                right=ft.BorderSide(0.5, "#33FFFFFF"),
                bottom=ft.BorderSide(0.5, "#33FFFFFF"),
            ),
        )
        dias_modelo.append(
            {
                "dia_semana": dia_nombre,
                "grupo_muscular": tf_grupo,
                "filas": filas_dia,
            }
        )
        columna_dias.controls.append(tarjeta_dia)

    cb_reemplazar = ft.Checkbox(
        label="Reemplazar rutinas existentes de los días importados",
        value=True,
        check_color=color_sobre,
        fill_color=color_primario,
        label_style=ft.TextStyle(color=color_texto, size=12),
    )

    def cerrar_modal(_e=None):
        page.overlay.clear()
        page.update()

    def confirmar_guardado(_e):
        mensaje_error.value = ""
        dias_payload = []
        for dia_mod in dias_modelo:
            ejercicios_editados = []
            for idx, fila in enumerate(dia_mod["filas"], start=1):
                nombre = (fila["ejercicio"].value or "").strip()
                if not nombre:
                    continue
                bloque_txt = (fila["bloque_id"].value or "").strip()
                try:
                    bloque_num = int(bloque_txt) if bloque_txt else None
                    if bloque_num is not None and bloque_num <= 0:
                        bloque_num = None
                except ValueError:
                    bloque_num = None
                ejercicios_editados.append(
                    {
                        "ejercicio": nombre,
                        "series": (fila["series"].value or "").strip() or "3",
                        "repeticiones": (fila["repeticiones"].value or "").strip() or "10",
                        "descanso": (fila["descanso"].value or "").strip() or "90 SEG",
                        "descanso_ejercicio": (
                            fila["descanso_ejercicio"].value or ""
                        ).strip()
                        or base_datos.DESCANSO_EJERCICIO_DEFECTO,
                        "bloque_id": bloque_num,
                        "orden": idx,
                    }
                )
            if ejercicios_editados:
                dias_payload.append(
                    {
                        "dia_semana": dia_mod["dia_semana"],
                        "grupo_muscular": (
                            dia_mod["grupo_muscular"].value or ""
                        ).strip()
                        or "ENTRENAMIENTO",
                        "ejercicios": ejercicios_editados,
                    }
                )

        if not dias_payload:
            mensaje_error.value = "Debe quedar al menos un día con un ejercicio válido."
            page.update()
            return

        modalidad_destino = modalidad_estado["valor"] or dd_modalidad.value
        try:
            total_guardados = importador_pdf.guardar_rutina_importada(
                dias_payload,
                usuario_id=usuario_id,
                nivel=nivel_usuario,
                modalidad=modalidad_destino,
                reemplazar_existentes=bool(cb_reemplazar.value),
            )
            if modalidad_destino != modalidad_usuario:
                base_datos.actualizar_modalidad_usuario(modalidad_destino, usuario_id)
        except importador_pdf.ErrorImportacionPDF as error:
            mensaje_error.value = str(error)
            page.update()
            return

        cerrar_modal()
        _mostrar_snackbar(
            page,
            ft.SnackBar(
                content=ft.Text(
                    f"Rutina importada: {len(dias_payload)} días y {total_guardados} ejercicios guardados.",
                    color=color_sobre,
                    weight=ft.FontWeight.BOLD,
                ),
                bgcolor=color_primario,
                duration=3500,
            ),
        )
        mostrar_rutinas()

    modal = ft.Container(
        content=ft.ResponsiveRow(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Text(
                                        "PREVISUALIZACIÓN EDITABLE (PDF)",
                                        size=17,
                                        weight=ft.FontWeight.BOLD,
                                        color=color_primario,
                                        expand=True,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "✕",
                                            color=color_texto,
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
                            dd_modalidad,
                            ft.Container(content=columna_dias, height=320),
                            cb_reemplazar,
                            mensaje_error,
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text(
                                            "CANCELAR",
                                            color=color_texto,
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
                                            "CONFIRMAR Y GUARDAR",
                                            color=color_sobre,
                                            weight=ft.FontWeight.BOLD,
                                            size=13,
                                        ),
                                        padding=ft.Padding(14, 10, 14, 10),
                                        bgcolor=color_primario,
                                        border_radius=8,
                                        on_click=confirmar_guardado,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.END,
                                spacing=10,
                            ),
                        ],
                        spacing=10,
                        tight=True,
                    ),
                    padding=20,
                    bgcolor=color_tarjeta,
                    border_radius=12,
                    border=ft.Border.all(1.5, color_primario),
                    col={"xs": 11, "sm": 10, "md": 9, "lg": 7},
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor="#CC000000",
        alignment=ft.Alignment(0, 0),
        padding=16,
        expand=True,
    )
    page.overlay.clear()
    page.overlay.append(modal)
    page.update()


def abrir_modal_importar_pdf(
    page, usuario: dict, modalidad: str, nivel: str, mostrar_rutinas
):
    tema = obtener_tema_modalidad(modalidad)
    color_primario = str(tema["primario"])
    color_sobre = str(tema["sobre_primario"])
    color_tarjeta = str(tema["tarjeta"])
    color_texto = str(tema["texto"])
    color_texto_sec = str(tema["texto_secundario"])

    clave_guardada = base_datos.obtener_gemini_api_key(usuario["id"])
    campo_api_key = ft.TextField(
        label="Gemini API Key",
        value=clave_guardada,
        hint_text="Pega tu clave AIza...",
        password=True,
        can_reveal_password=True,
        color=color_texto,
        bgcolor="#14FFFFFF",
        border_color="#33FFFFFF",
        focused_border_color=color_primario,
        text_size=13,
    )
    cb_guardar_clave = ft.Checkbox(
        label="Guardar API Key en mi perfil",
        value=True,
        check_color=color_sobre,
        fill_color=color_primario,
        label_style=ft.TextStyle(color=color_texto, size=12),
    )
    texto_estado = ft.Text("", color=color_primario, size=12)
    texto_error = ft.Text("", color="#ff4d4d", size=12)

    def cerrar_modal(_e=None):
        page.overlay.clear()
        page.update()

    async def seleccionar_y_analizar_pdf(_e=None):
        texto_error.value = ""
        texto_estado.value = ""
        clave = (campo_api_key.value or "").strip()
        if not clave:
            texto_error.value = "Ingresa tu API Key de Gemini para analizar el PDF."
            page.update()
            return

        if cb_guardar_clave.value:
            base_datos.actualizar_gemini_api_key(clave, usuario["id"])

        picker = crear_file_picker(page)
        archivos = await picker.pick_files(
            dialog_title="Selecciona tu rutina en PDF",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["pdf"],
            with_data=True,
        )
        if not archivos:
            return

        archivo = archivos[0]
        pdf_bytes = getattr(archivo, "bytes", None)
        if pdf_bytes is None:
            ruta_archivo = getattr(archivo, "path", None)
            if ruta_archivo:
                try:
                    pdf_bytes = Path(ruta_archivo).read_bytes()
                except OSError:
                    pdf_bytes = None

        if not pdf_bytes:
            texto_error.value = "No se pudo leer el contenido del PDF seleccionado."
            page.update()
            return

        texto_estado.value = "Analizando rutina PDF con Gemini Flash..."
        page.update()

        try:
            rutina_extraida = await asyncio.to_thread(
                importador_pdf.extraer_rutina_desde_pdf,
                pdf_bytes,
                clave,
                modalidad,
                nivel,
            )
        except importador_pdf.ErrorImportacionPDF as error:
            texto_estado.value = ""
            texto_error.value = str(error)
            page.update()
            return
        except Exception:
            texto_estado.value = ""
            texto_error.value = "Error inesperado al procesar el archivo PDF."
            page.update()
            return

        abrir_modal_previsualizacion_pdf(
            page=page,
            rutina_importada=rutina_extraida,
            modalidad_usuario=modalidad,
            nivel_usuario=nivel,
            usuario_id=usuario["id"],
            mostrar_rutinas=mostrar_rutinas,
        )

    modal = ft.Container(
        content=ft.ResponsiveRow(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Text(
                                        "IMPORTAR RUTINA DESDE PDF (IA)",
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                        color=color_primario,
                                        expand=True,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "✕",
                                            color=color_texto,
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
                                f"Modalidad activa: {modalidad} · Modelo: {importador_pdf.MODELO_GEMINI_DEFECTO}",
                                size=12,
                                color=color_texto_sec,
                            ),
                            campo_api_key,
                            cb_guardar_clave,
                            texto_estado,
                            texto_error,
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text(
                                            "CANCELAR",
                                            color=color_texto,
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
                                            "SELECCIONAR PDF Y ANALIZAR",
                                            color=color_sobre,
                                            weight=ft.FontWeight.BOLD,
                                            size=13,
                                        ),
                                        padding=ft.Padding(14, 10, 14, 10),
                                        bgcolor=color_primario,
                                        border_radius=8,
                                        on_click=seleccionar_y_analizar_pdf,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.END,
                                spacing=10,
                            ),
                        ],
                        spacing=12,
                        tight=True,
                    ),
                    padding=20,
                    bgcolor=color_tarjeta,
                    border_radius=12,
                    border=ft.Border.all(1.5, color_primario),
                    col={"xs": 11, "sm": 10, "md": 8, "lg": 6},
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor="#CC000000",
        alignment=ft.Alignment(0, 0),
        padding=16,
        expand=True,
    )
    page.overlay.clear()
    page.overlay.append(modal)
    page.update()


def abrir_modal_edicion(page, dia, grupo_actual, mostrar_seccion_rutinas):
    usuario = base_datos.obtener_usuario_activo()
    if not usuario:
        return
    nivel = usuario["nivel_experiencia"]
    modalidad = usuario.get("modalidad") or base_datos.MODALIDAD_DEFECTO
    tema = obtener_tema_modalidad(modalidad)
    color_primario = str(tema["primario"])
    color_sobre = str(tema["sobre_primario"])
    color_suave = str(tema["primario_suave"])
    color_tarjeta = str(tema["tarjeta"])
    color_texto = str(tema["texto"])
    color_texto_sec = str(tema["texto_secundario"])
    etiquetas = obtener_etiquetas_editor(modalidad)
    registros = base_datos.obtener_rutina_dia(
        dia, nivel, usuario["id"], modalidad=modalidad
    )

    campo_grupo = ft.TextField(
        label=etiquetas["grupo_campo"],
        value=grupo_actual if grupo_actual != "Descanso" else "",
        color=color_texto,
        bgcolor="#14FFFFFF",
        border_color="#33FFFFFF",
        focused_border_color=color_primario,
        text_size=14,
    )
    filas_edicion = []
    ids_eliminados = []
    columna_ejercicios = ft.Column(spacing=12, scroll=ft.ScrollMode.AUTO)

    bloques_existentes = [
        int(r["bloque_id"])
        for r in registros
        if r.get("bloque_id") is not None and str(r["bloque_id"]).isdigit()
    ]
    max_bloque_inicial = max([4, *bloques_existentes])
    max_bloque = [max_bloque_inicial]

    def _actualizar_badges_circuito():
        conteo = {}
        for fila in filas_edicion:
            bid = fila["bloque_id"]
            if bid is not None:
                conteo[bid] = conteo.get(bid, 0) + 1
        for fila in filas_edicion:
            bid = fila["bloque_id"]
            tipo_b = fila.get("tipo_bloque", "estandar")
            badge = fila["badge_bloque"]
            tarjeta = fila["contenedor"]
            if tipo_b == "emom":
                dur = fila["tf_emom_duracion"].value or "10"
                badge.value = f"⚡ BLOQUE EMOM · {dur} MIN" + (f" (#{bid})" if bid else "")
                badge.color = color_primario
                tarjeta.bgcolor = color_suave
                tarjeta.border = ft.Border.all(1.5, color_primario)
            elif tipo_b == "tabata":
                es_clasico = fila["dd_tabata_modo"].value == "clasico"
                etq = "CLÁSICO 20s/10s×8" if es_clasico else "PERSONALIZADO"
                badge.value = f"⚡ BLOQUE TABATA {etq}" + (f" (#{bid})" if bid else "")
                badge.color = color_primario
                tarjeta.bgcolor = color_suave
                tarjeta.border = ft.Border.all(1.5, color_primario)
            elif tipo_b == "piramide":
                mod_p = (fila["dd_piramide_modo"].value or "completa").upper()
                badge.value = f"⚡ PIRÁMIDE {mod_p}" + (f" (#{bid})" if bid else "")
                badge.color = color_primario
                tarjeta.bgcolor = color_suave
                tarjeta.border = ft.Border.all(1.5, color_primario)
            elif bid is not None and (conteo.get(bid, 0) >= 2 or tipo_b == "circuito"):
                badge.value = f"⚡ CIRCUITO #{bid} ({conteo.get(bid, 1)} EJERCICIOS)"
                badge.color = color_primario
                tarjeta.bgcolor = color_suave
                tarjeta.border = ft.Border.all(1.5, color_primario)
            elif bid is not None:
                badge.value = f"BLOQUE #{bid} (selecciona otro ejercicio en #{bid} para circuito)"
                badge.color = "#ffb300"
                tarjeta.bgcolor = "#14FFFFFF"
                tarjeta.border = ft.Border(
                    left=ft.BorderSide(2, "#ffb300"),
                    top=ft.BorderSide(0.5, "#33FFFFFF"),
                    right=ft.BorderSide(0.5, "#33FFFFFF"),
                    bottom=ft.BorderSide(0.5, "#33FFFFFF"),
                )
            else:
                badge.value = "EJERCICIO INDIVIDUAL"
                badge.color = color_texto_sec
                tarjeta.bgcolor = "#14FFFFFF"
                tarjeta.border = ft.Border(
                    left=ft.BorderSide(2, color_primario),
                    top=ft.BorderSide(0.5, "#33FFFFFF"),
                    right=ft.BorderSide(0.5, "#33FFFFFF"),
                    bottom=ft.BorderSide(0.5, "#33FFFFFF"),
                )

    def _sincronizar_orden_ui():
        columna_ejercicios.controls = [f["contenedor"] for f in filas_edicion]
        _actualizar_badges_circuito()

    def crear_fila_ui(
        id_registro=None,
        ej="",
        ser="",
        rep="",
        desc="",
        desc_ej=base_datos.DESCANSO_EJERCICIO_DEFECTO,
        bloque_id=None,
        tipo_bloque="estandar",
        bloque_nombre="",
        bloque_config=None,
        tipo_objetivo="reps",
    ):
        bloque_normalizado = None
        if bloque_id is not None and str(bloque_id).strip():
            try:
                val_b = int(str(bloque_id).strip())
                if val_b > 0:
                    bloque_normalizado = val_b
            except ValueError:
                bloque_normalizado = None

        tipo_bloque_norm = base_datos._normalizar_tipo_bloque(tipo_bloque)
        if tipo_bloque_norm == "estandar" and bloque_normalizado is not None:
            tipo_bloque_norm = "circuito"
        cfg_norm = base_datos.construir_config_bloque(tipo_bloque_norm, bloque_config)
        tipo_obj_norm = base_datos._normalizar_tipo_objetivo(
            tipo_objetivo or base_datos._inferir_tipo_objetivo_texto(rep)
        )

        tf_ejercicio = ft.TextField(
            label=etiquetas["ejercicio_campo"],
            value=ej,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=13,
            expand=True,
        )
        tf_series = ft.TextField(
            label=etiquetas["series_campo"],
            value=ser,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 6, "sm": 3},
        )
        tf_reps = ft.TextField(
            label=etiquetas["reps_campo"],
            value=rep,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 6, "sm": 3},
        )
        tf_descanso = ft.TextField(
            label=etiquetas["descanso_campo"],
            value=desc,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 6, "sm": 3},
        )
        tf_descanso_ejercicio = ft.TextField(
            label=etiquetas["descanso_ejercicio_campo"],
            value=desc_ej or base_datos.DESCANSO_EJERCICIO_DEFECTO,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 6, "sm": 3},
        )

        limite_opciones = max(max_bloque[0], bloque_normalizado or 0)
        max_bloque[0] = limite_opciones
        opciones_bloque = [ft.dropdown.Option(key="0", text="Individual")] + [
            ft.dropdown.Option(key=str(num), text=f"Bloque #{num}")
            for num in range(1, limite_opciones + 1)
        ]

        badge_bloque = ft.Text(
            "EJERCICIO INDIVIDUAL",
            size=10,
            weight=ft.FontWeight.BOLD,
            color=color_texto_sec,
        )

        # Controles de configuración específica por método de entrenamiento
        tf_emom_duracion = ft.TextField(
            label="Duración EMOM (min)",
            value=str(cfg_norm.get("duracion_minutos", 10)),
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 12, "sm": 6},
        )
        dd_tabata_modo = ft.Dropdown(
            label="Formato Tabata",
            value="clasico" if cfg_norm.get("es_clasico", True) else "personalizado",
            options=[
                ft.dropdown.Option(key="clasico", text="Clásico (20s / 10s × 8)"),
                ft.dropdown.Option(key="personalizado", text="Personalizado"),
            ],
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 12, "sm": 6},
        )
        tf_tabata_trabajo = ft.TextField(
            label="Trabajo (seg)",
            value=str(cfg_norm.get("trabajo_seg", 20)),
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 4, "sm": 2},
        )
        tf_tabata_descanso = ft.TextField(
            label="Descanso (seg)",
            value=str(cfg_norm.get("descanso_seg", 10)),
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 4, "sm": 2},
        )
        tf_tabata_intervalos = ft.TextField(
            label="Intervalos",
            value=str(cfg_norm.get("intervalos", 8)),
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 4, "sm": 2},
        )
        dd_piramide_modo = ft.Dropdown(
            label="Modalidad Pirámide",
            value=str(cfg_norm.get("modalidad_piramide") or "completa"),
            options=[
                ft.dropdown.Option(key="ascendente", text="Ascendente"),
                ft.dropdown.Option(key="descendente", text="Descendente"),
                ft.dropdown.Option(key="completa", text="Completa (Sube y baja)"),
            ],
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 12, "sm": 4},
        )
        niveles_txt = ",".join(str(n) for n in (cfg_norm.get("niveles") or [2, 4, 6, 8, 10, 8, 6, 4, 2]))
        tf_piramide_niveles = ft.TextField(
            label="Niveles (ej. 2,4,6,8,10)",
            value=niveles_txt,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 12, "sm": 5},
        )
        tf_piramide_descanso = ft.TextField(
            label="Desc. niveles (seg)",
            value=str(cfg_norm.get("descanso_entre_niveles_seg", 45)),
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            col={"xs": 12, "sm": 3},
        )

        panel_config_bloque = ft.Container(visible=False)

        datos_fila = {
            "id": id_registro,
            "ejercicio": tf_ejercicio,
            "series": tf_series,
            "reps": tf_reps,
            "descanso": tf_descanso,
            "descanso_ejercicio": tf_descanso_ejercicio,
            "bloque_id": bloque_normalizado,
            "tipo_bloque": tipo_bloque_norm,
            "bloque_nombre": bloque_nombre,
            "tipo_objetivo": tipo_obj_norm,
            "badge_bloque": badge_bloque,
            "dropdown_bloque": None,
            "dropdown_tipo_bloque": None,
            "dropdown_tipo_objetivo": None,
            "tf_emom_duracion": tf_emom_duracion,
            "dd_tabata_modo": dd_tabata_modo,
            "tf_tabata_trabajo": tf_tabata_trabajo,
            "tf_tabata_descanso": tf_tabata_descanso,
            "tf_tabata_intervalos": tf_tabata_intervalos,
            "dd_piramide_modo": dd_piramide_modo,
            "tf_piramide_niveles": tf_piramide_niveles,
            "tf_piramide_descanso": tf_piramide_descanso,
            "panel_config_bloque": panel_config_bloque,
            "contenedor": None,
        }

        def _refrescar_panel_config():
            tb = datos_fila["tipo_bloque"]
            if tb == "emom":
                panel_config_bloque.content = ft.ResponsiveRow(
                    controls=[tf_emom_duracion], run_spacing=6
                )
                panel_config_bloque.visible = True
            elif tb == "tabata":
                panel_config_bloque.content = ft.ResponsiveRow(
                    controls=[
                        dd_tabata_modo,
                        tf_tabata_trabajo,
                        tf_tabata_descanso,
                        tf_tabata_intervalos,
                    ],
                    run_spacing=6,
                )
                panel_config_bloque.visible = True
            elif tb == "piramide":
                panel_config_bloque.content = ft.ResponsiveRow(
                    controls=[
                        dd_piramide_modo,
                        tf_piramide_niveles,
                        tf_piramide_descanso,
                    ],
                    run_spacing=6,
                )
                panel_config_bloque.visible = True
            else:
                panel_config_bloque.content = None
                panel_config_bloque.visible = False

        def al_cambiar_tabata_modo(e):
            val = getattr(e, "data", None) or dd_tabata_modo.value
            dd_tabata_modo.value = val
            if val == "clasico":
                tf_tabata_trabajo.value = "20"
                tf_tabata_descanso.value = "10"
                tf_tabata_intervalos.value = "8"
            _actualizar_badges_circuito()
            page.update()

        dd_tabata_modo.on_select = al_cambiar_tabata_modo

        def al_cambiar_piramide_modo(e):
            val = getattr(e, "data", None) or dd_piramide_modo.value
            dd_piramide_modo.value = val
            nivs = base_datos.generar_niveles_piramide(val, 2, 10, 2)
            tf_piramide_niveles.value = ",".join(str(n) for n in nivs)
            _actualizar_badges_circuito()
            page.update()

        dd_piramide_modo.on_select = al_cambiar_piramide_modo

        def al_seleccionar_tipo_bloque(e):
            valor_sel = (
                getattr(e, "data", None)
                or (e.control.value if getattr(e, "control", None) else None)
                or dd_tipo_bloque.value
                or "estandar"
            )
            datos_fila["tipo_bloque"] = base_datos._normalizar_tipo_bloque(valor_sel)
            _refrescar_panel_config()
            _actualizar_badges_circuito()
            page.update()

        dd_tipo_bloque = ft.Dropdown(
            label="Método / Bloque",
            value=tipo_bloque_norm,
            options=[
                ft.dropdown.Option(key="estandar", text="Estándar"),
                ft.dropdown.Option(key="emom", text="EMOM"),
                ft.dropdown.Option(key="tabata", text="Tabata"),
                ft.dropdown.Option(key="piramide", text="Pirámide"),
                ft.dropdown.Option(key="circuito", text="Circuito / Biserie"),
            ],
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            on_select=al_seleccionar_tipo_bloque,
            col={"xs": 12, "sm": 4},
        )
        datos_fila["dropdown_tipo_bloque"] = dd_tipo_bloque

        def al_seleccionar_tipo_objetivo(e):
            valor_sel = (
                getattr(e, "data", None)
                or (e.control.value if getattr(e, "control", None) else None)
                or dd_tipo_objetivo.value
                or "reps"
            )
            datos_fila["tipo_objetivo"] = base_datos._normalizar_tipo_objetivo(valor_sel)

        dd_tipo_objetivo = ft.Dropdown(
            label="Unidad objetivo",
            value=tipo_obj_norm,
            options=[
                ft.dropdown.Option(key="reps", text="Dinámico (Reps)"),
                ft.dropdown.Option(key="tiempo", text="Estático (Segundos)"),
            ],
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            on_select=al_seleccionar_tipo_objetivo,
            col={"xs": 12, "sm": 4},
        )
        datos_fila["dropdown_tipo_objetivo"] = dd_tipo_objetivo

        def al_seleccionar_bloque(e):
            valor_sel = None
            if e is not None:
                valor_sel = getattr(e, "data", None)
                if valor_sel is None and getattr(e, "control", None) is not None:
                    valor_sel = e.control.value
            if valor_sel is None:
                valor_sel = datos_fila["dropdown_bloque"].value
            try:
                num_sel = int(str(valor_sel or "0"))
            except ValueError:
                num_sel = 0
            datos_fila["bloque_id"] = num_sel if num_sel > 0 else None
            _actualizar_badges_circuito()
            page.update()

        dd_bloque = ft.Dropdown(
            label="Agrupación (Individual o Bloque)",
            value=str(bloque_normalizado) if bloque_normalizado else "0",
            options=opciones_bloque,
            color=color_texto,
            bgcolor="#14FFFFFF",
            border_color="#33FFFFFF",
            focused_border_color=color_primario,
            text_size=12,
            on_select=al_seleccionar_bloque,
            col={"xs": 12, "sm": 4},
        )
        datos_fila["dropdown_bloque"] = dd_bloque
        _refrescar_panel_config()

        def mover_fila(delta):
            if datos_fila not in filas_edicion:
                return
            idx_actual = filas_edicion.index(datos_fila)
            idx_nuevo = idx_actual + delta
            if 0 <= idx_nuevo < len(filas_edicion):
                filas_edicion[idx_actual], filas_edicion[idx_nuevo] = (
                    filas_edicion[idx_nuevo],
                    filas_edicion[idx_actual],
                )
                _sincronizar_orden_ui()
                page.update()

        def eliminar_fila(_e):
            if datos_fila["id"] is not None:
                ids_eliminados.append(datos_fila["id"])
            if datos_fila in filas_edicion:
                filas_edicion.remove(datos_fila)
            _sincronizar_orden_ui()
            page.update()

        tarjeta_fila = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            badge_bloque,
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text("▲", color=color_texto, size=11, weight=ft.FontWeight.BOLD),
                                        padding=ft.Padding(8, 4, 8, 4),
                                        bgcolor="#14FFFFFF",
                                        border_radius=6,
                                        tooltip="Subir orden",
                                        on_click=lambda _: mover_fila(-1),
                                    ),
                                    ft.Container(
                                        content=ft.Text("▼", color=color_texto, size=11, weight=ft.FontWeight.BOLD),
                                        padding=ft.Padding(8, 4, 8, 4),
                                        bgcolor="#14FFFFFF",
                                        border_radius=6,
                                        tooltip="Bajar orden",
                                        on_click=lambda _: mover_fila(1),
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "ELIMINAR",
                                            color="#ff4d4d",
                                            weight=ft.FontWeight.BOLD,
                                            size=11,
                                        ),
                                        padding=ft.Padding(10, 6, 10, 6),
                                        bgcolor="#1Aff4d4d",
                                        border_radius=6,
                                        tooltip="Eliminar ejercicio",
                                        on_click=eliminar_fila,
                                    ),
                                ],
                                spacing=6,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    tf_ejercicio,
                    ft.ResponsiveRow(
                        controls=[
                            tf_series,
                            tf_reps,
                            tf_descanso,
                            tf_descanso_ejercicio,
                        ],
                        run_spacing=8,
                    ),
                    ft.ResponsiveRow(
                        controls=[
                            dd_tipo_bloque,
                            dd_tipo_objetivo,
                            dd_bloque,
                        ],
                        run_spacing=8,
                    ),
                    panel_config_bloque,
                ],
                spacing=8,
            ),
            padding=12,
            bgcolor="#14FFFFFF",
            border_radius=8,
            border=ft.Border(
                left=ft.BorderSide(2, color_primario),
                top=ft.BorderSide(0.5, "#33FFFFFF"),
                right=ft.BorderSide(0.5, "#33FFFFFF"),
                bottom=ft.BorderSide(0.5, "#33FFFFFF"),
            ),
        )

        datos_fila["contenedor"] = tarjeta_fila
        filas_edicion.append(datos_fila)
        _sincronizar_orden_ui()

    if registros:
        for registro in registros:
            crear_fila_ui(
                registro["id"],
                registro["ejercicio"],
                registro["series"],
                registro["repeticiones"],
                registro["descanso"],
                registro.get("descanso_ejercicio", base_datos.DESCANSO_EJERCICIO_DEFECTO),
                registro.get("bloque_id"),
                registro.get("tipo_bloque", "estandar"),
                registro.get("bloque_nombre", ""),
                registro.get("bloque_config_dict") or registro.get("bloque_config"),
                registro.get("tipo_objetivo", "reps"),
            )
    else:
        crear_fila_ui()

    def _nuevo_bloque_id() -> int:
        bloques_usados = [
            f["bloque_id"] for f in filas_edicion if f["bloque_id"] is not None
        ]
        nuevo_bloque = (max(bloques_usados) + 1) if bloques_usados else 1
        if nuevo_bloque > max_bloque[0]:
            max_bloque[0] = nuevo_bloque
            for fila in filas_edicion:
                dd = fila["dropdown_bloque"]
                if not any(opt.key == str(nuevo_bloque) for opt in dd.options):
                    dd.options.append(
                        ft.dropdown.Option(
                            key=str(nuevo_bloque),
                            text=f"Bloque #{nuevo_bloque}",
                        )
                    )
        return nuevo_bloque

    def agregar_nuevo_ejercicio(_e):
        crear_fila_ui()
        page.update()

    def agregar_circuito_biserie(_e):
        nuevo_bloque = _nuevo_bloque_id()
        crear_fila_ui(
            ser="3",
            rep="10",
            desc="90 SEG",
            desc_ej="15 SEG",
            bloque_id=nuevo_bloque,
            tipo_bloque="circuito",
            bloque_config={"rondas": 3, "descanso_entre_ejercicios_seg": 15, "descanso_entre_rondas_seg": 90},
        )
        crear_fila_ui(
            ser="3",
            rep="10",
            desc="90 SEG",
            desc_ej="60 SEG",
            bloque_id=nuevo_bloque,
            tipo_bloque="circuito",
            bloque_config={"rondas": 3, "descanso_entre_ejercicios_seg": 15, "descanso_entre_rondas_seg": 90},
        )
        page.update()

    def agregar_bloque_emom(_e):
        nuevo_bloque = _nuevo_bloque_id()
        crear_fila_ui(
            ser="10",
            rep="5",
            desc="60 SEG",
            desc_ej="0 SEG",
            bloque_id=nuevo_bloque,
            tipo_bloque="emom",
            bloque_config={"duracion_minutos": 10, "rondas": 10},
            tipo_objetivo="reps",
        )
        page.update()

    def agregar_bloque_tabata(_e):
        nuevo_bloque = _nuevo_bloque_id()
        crear_fila_ui(
            ser="8",
            rep="20 SEG",
            desc="10 SEG",
            desc_ej="0 SEG",
            bloque_id=nuevo_bloque,
            tipo_bloque="tabata",
            bloque_config={"trabajo_seg": 20, "descanso_seg": 10, "intervalos": 8, "es_clasico": True},
            tipo_objetivo="tiempo",
        )
        page.update()

    def agregar_bloque_piramide(_e):
        nuevo_bloque = _nuevo_bloque_id()
        niveles = base_datos.generar_niveles_piramide("completa", 2, 10, 2)
        crear_fila_ui(
            ser=str(len(niveles)),
            rep="2-4-6-8-10-8-6-4-2",
            desc="45 SEG",
            desc_ej="45 SEG",
            bloque_id=nuevo_bloque,
            tipo_bloque="piramide",
            bloque_config={
                "modalidad_piramide": "completa",
                "niveles": niveles,
                "descanso_entre_niveles_seg": 45,
            },
            tipo_objetivo="reps",
        )
        page.update()

    def _construir_config_desde_fila(fila: dict) -> dict:
        tb = fila.get("tipo_bloque", "estandar")
        if tb == "emom":
            return base_datos.construir_config_bloque(
                "emom",
                {
                    "duracion_minutos": fila["tf_emom_duracion"].value,
                    "rondas": fila["tf_emom_duracion"].value,
                },
            )
        if tb == "tabata":
            return base_datos.construir_config_bloque(
                "tabata",
                {
                    "trabajo_seg": fila["tf_tabata_trabajo"].value,
                    "descanso_seg": fila["tf_tabata_descanso"].value,
                    "intervalos": fila["tf_tabata_intervalos"].value,
                },
            )
        if tb == "piramide":
            return base_datos.construir_config_bloque(
                "piramide",
                {
                    "modalidad_piramide": fila["dd_piramide_modo"].value,
                    "niveles": fila["tf_piramide_niveles"].value,
                    "descanso_entre_niveles_seg": fila["tf_piramide_descanso"].value,
                },
            )
        if tb == "circuito":
            return base_datos.construir_config_bloque(
                "circuito",
                {
                    "rondas": fila["series"].value,
                    "descanso_entre_ejercicios_seg": fila["descanso_ejercicio"].value,
                    "descanso_entre_rondas_seg": fila["descanso"].value,
                },
            )
        return {}

    def cerrar_modal(_e=None):
        page.overlay.clear()
        page.update()

    def guardar_cambios(_e):
        ejercicios_payload = [
            {
                "id": fila["id"],
                "ejercicio": fila["ejercicio"].value,
                "series": fila["series"].value,
                "repeticiones": fila["reps"].value,
                "descanso": fila["descanso"].value,
                "descanso_ejercicio": fila["descanso_ejercicio"].value,
                "bloque_id": fila["bloque_id"],
                "tipo_bloque": fila["tipo_bloque"],
                "bloque_nombre": fila.get("bloque_nombre", ""),
                "bloque_config": _construir_config_desde_fila(fila),
                "tipo_objetivo": fila["tipo_objetivo"],
                "orden": idx,
            }
            for idx, fila in enumerate(filas_edicion, start=1)
        ]
        base_datos.guardar_rutina_dia(
            dia_semana=dia,
            grupo_muscular=campo_grupo.value or "",
            ejercicios=ejercicios_payload,
            ids_eliminados=ids_eliminados,
            nivel=nivel,
            usuario_id=usuario["id"],
            modalidad=modalidad,
        )

        cerrar_modal()
        mostrar_seccion_rutinas()

    ventana_emergente = ft.Container(
        content=ft.ResponsiveRow(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Column(
                                        controls=[
                                            ft.Text(
                                                f"EDITAR RUTINA: {dia.upper()}",
                                                size=17,
                                                weight=ft.FontWeight.BOLD,
                                                color=color_primario,
                                            ),
                                            ft.Text(
                                                f"Modalidad: {modalidad} · Nivel: {nivel}",
                                                size=11,
                                                color=color_texto_sec,
                                            ),
                                        ],
                                        spacing=2,
                                        expand=True,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "✕",
                                            color=color_texto,
                                            size=18,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        padding=8,
                                        border_radius=8,
                                        tooltip="Cerrar",
                                        on_click=cerrar_modal,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            campo_grupo,
                            ft.Divider(thickness=1, color="#33FFFFFF"),
                            ft.Container(content=columna_ejercicios, height=320),
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text(
                                            "+ AGREGAR EJERCICIO",
                                            color=color_primario,
                                            weight=ft.FontWeight.BOLD,
                                            size=12,
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        padding=10,
                                        border_radius=8,
                                        bgcolor=color_suave,
                                        alignment=ft.Alignment(0, 0),
                                        expand=1,
                                        on_click=agregar_nuevo_ejercicio,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "+ AGREGAR CIRCUITO / BISERIE",
                                            color=color_sobre,
                                            weight=ft.FontWeight.BOLD,
                                            size=12,
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        padding=10,
                                        border_radius=8,
                                        bgcolor=color_primario,
                                        alignment=ft.Alignment(0, 0),
                                        expand=1,
                                        on_click=agregar_circuito_biserie,
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text(
                                            "+ EMOM",
                                            color=color_primario,
                                            weight=ft.FontWeight.BOLD,
                                            size=11,
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        padding=8,
                                        border_radius=8,
                                        bgcolor=color_suave,
                                        border=ft.Border.all(1, color_primario),
                                        alignment=ft.Alignment(0, 0),
                                        expand=1,
                                        on_click=agregar_bloque_emom,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "+ TABATA",
                                            color=color_primario,
                                            weight=ft.FontWeight.BOLD,
                                            size=11,
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        padding=8,
                                        border_radius=8,
                                        bgcolor=color_suave,
                                        border=ft.Border.all(1, color_primario),
                                        alignment=ft.Alignment(0, 0),
                                        expand=1,
                                        on_click=agregar_bloque_tabata,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "+ PIRÁMIDE",
                                            color=color_primario,
                                            weight=ft.FontWeight.BOLD,
                                            size=11,
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        padding=8,
                                        border_radius=8,
                                        bgcolor=color_suave,
                                        border=ft.Border.all(1, color_primario),
                                        alignment=ft.Alignment(0, 0),
                                        expand=1,
                                        on_click=agregar_bloque_piramide,
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Row(
                                controls=[
                                    ft.Container(
                                        content=ft.Text(
                                            "CANCELAR",
                                            color=color_texto,
                                            weight=ft.FontWeight.BOLD,
                                            size=13,
                                        ),
                                        padding=ft.Padding(16, 10, 16, 10),
                                        border_radius=8,
                                        bgcolor="#33FFFFFF",
                                        on_click=cerrar_modal,
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            "GUARDAR CAMBIOS",
                                            color=color_sobre,
                                            weight=ft.FontWeight.BOLD,
                                            size=13,
                                        ),
                                        padding=ft.Padding(16, 10, 16, 10),
                                        border_radius=8,
                                        bgcolor=color_primario,
                                        on_click=guardar_cambios,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.END,
                                spacing=10,
                            ),
                        ],
                        spacing=12,
                        tight=True,
                    ),
                    padding=20,
                    bgcolor=color_tarjeta,
                    border_radius=12,
                    border=ft.Border(
                        left=ft.BorderSide(1.5, color_primario),
                        top=ft.BorderSide(1.5, color_primario),
                        right=ft.BorderSide(1.5, color_primario),
                        bottom=ft.BorderSide(1.5, color_primario),
                    ),
                    col={"xs": 11, "sm": 10, "md": 8, "lg": 6},
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor="#CC000000",
        alignment=ft.Alignment(0, 0),
        padding=16,
        expand=True,
    )

    page.overlay.clear()
    page.overlay.append(ventana_emergente)
    page.update()


def mostrar_seccion_rutinas(
    page, abrir_menu, actualizar_pantalla, mostrar_detalle_rutina
):
    actualizar_pantalla("rutinas")
    escala = calcular_escala(page)
    dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    usuario = base_datos.obtener_usuario_activo()
    nivel = usuario["nivel_experiencia"] if usuario else ""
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
    color_texto_sec = str(tema["texto_secundario"])
    tarjetas_dias = (
        base_datos.obtener_resumen_rutinas_semana(
            dias_orden, nivel, usuario["id"], modalidad=modalidad
        )
        if usuario
        else [(dia, "Descanso", 0) for dia in dias_orden]
    )

    def mostrar_rutinas():
        mostrar_seccion_rutinas(
            page, abrir_menu, actualizar_pantalla, mostrar_detalle_rutina
        )

    def cambiar_modalidad_rutinas(nueva_modalidad):
        if not usuario or nueva_modalidad == modalidad:
            return
        base_datos.actualizar_modalidad_usuario(nueva_modalidad, usuario["id"])
        mostrar_rutinas()

    chips_modalidad = [
        ft.Container(
            content=ft.Text(
                mod.upper(),
                color=color_sobre if mod == modalidad else color_texto,
                weight=ft.FontWeight.BOLD,
                size=round(11 * escala),
            ),
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=color_primario if mod == modalidad else "#14FFFFFF",
            border_radius=14,
            border=ft.Border.all(
                1.2, color_primario if mod == modalidad else "#33FFFFFF"
            ),
            on_click=lambda _, opcion=mod: cambiar_modalidad_rutinas(opcion),
        )
        for mod in base_datos.MODALIDADES
    ]

    def crear_tarjeta_dia(dia, grupo, cant_ejercicios):
        return ft.Container(
            content=ft.Row(
                controls=[
                    ft.Column(
                        controls=[
                            ft.Text(
                                dia.upper(),
                                size=round(16 * escala),
                                weight=ft.FontWeight.BOLD,
                                color=color_primario,
                            ),
                            ft.Text(
                                grupo,
                                size=round(14 * escala),
                                weight=ft.FontWeight.W_600,
                                color=color_texto,
                            ),
                            ft.Text(
                                f"{cant_ejercicios} ejercicios",
                                size=round(11 * escala),
                                color=color_texto_sec,
                            ),
                        ],
                        spacing=3,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        controls=[
                            ft.Container(
                                content=ft.Image(
                                    src=obtener_nombre_imagen("Logo edicion.jpg"),
                                    width=34,
                                    height=34,
                                    fit=ft.BoxFit.CONTAIN,
                                ),
                                tooltip=f"Editar rutina de {dia}",
                                padding=6,
                                border_radius=8,
                                on_click=lambda _, d=dia, g=grupo: abrir_modal_edicion(
                                    page, d, g, mostrar_rutinas
                                ),
                            ),
                            ft.Container(
                                content=ft.Text(
                                    "VER",
                                    color=color_primario,
                                    weight=ft.FontWeight.BOLD,
                                    size=12,
                                ),
                                tooltip=f"Ver rutina de {dia}",
                                padding=ft.Padding(12, 8, 12, 8),
                                bgcolor=color_suave,
                                border_radius=8,
                                border=ft.Border(
                                    left=ft.BorderSide(1, color_primario),
                                    top=ft.BorderSide(1, color_primario),
                                    right=ft.BorderSide(1, color_primario),
                                    bottom=ft.BorderSide(1, color_primario),
                                ),
                                on_click=lambda _, d=dia, g=grupo: mostrar_detalle_rutina(
                                    d, g
                                ),
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=14,
            bgcolor=str(tema["superficie"]),
            border_radius=10,
            border=ft.Border(
                left=ft.BorderSide(3, color_primario),
                top=ft.BorderSide(0.5, "#33FFFFFF"),
                right=ft.BorderSide(0.5, "#33FFFFFF"),
                bottom=ft.BorderSide(0.5, "#33FFFFFF"),
            ),
            col={"xs": 12, "sm": 12, "md": 6, "lg": 6},
        )

    def al_clickear_importar_pdf(_e):
        if not usuario:
            return
        abrir_modal_importar_pdf(
            page, usuario, modalidad, nivel, mostrar_rutinas
        )

    boton_importar_pdf = ft.Container(
        content=ft.Text(
            "📄 IMPORTAR DESDE PDF (IA)",
            color=color_sobre,
            weight=ft.FontWeight.BOLD,
            size=round(12 * escala),
            text_align=ft.TextAlign.CENTER,
        ),
        padding=ft.Padding(16, 10, 16, 10),
        bgcolor=color_primario,
        border_radius=10,
        alignment=ft.Alignment(0, 0),
        ink=True,
        on_click=al_clickear_importar_pdf,
    )

    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Text(
                "PLANIFICADOR DE RUTINAS",
                size=round(22 * escala),
                weight=ft.FontWeight.BOLD,
                color=color_primario,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                f"MODALIDAD: {modalidad.upper()}" + (f" · {nivel.upper()}" if nivel else ""),
                size=round(12 * escala),
                weight=ft.FontWeight.BOLD,
                color=color_primario,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Row(
                controls=chips_modalidad,
                alignment=ft.MainAxisAlignment.CENTER,
                wrap=True,
                spacing=8,
            ),
            ft.Row(
                controls=[boton_importar_pdf],
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            ft.Text(
                "Selecciona el ícono del lápiz para editar o VER para consultar:",
                size=round(13 * escala),
                color=color_texto,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.ResponsiveRow(
                controls=[
                    crear_tarjeta_dia(dia, grupo, cantidad)
                    for dia, grupo, cantidad in tarjetas_dias
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                run_spacing=10,
            ),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    if page.drawer:
        page.drawer.selected_index = 1
    page.add(crear_pantalla(contenido, modalidad=modalidad))
    page.update()


def mostrar_detalle_rutina(
    page, dia, grupo, abrir_menu, actualizar_pantalla, mostrar_seccion_rutinas
):
    actualizar_pantalla("detalle_rutina", (dia, grupo))
    escala = calcular_escala(page)
    usuario = base_datos.obtener_usuario_activo()
    nivel = usuario["nivel_experiencia"] if usuario else ""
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
    color_texto_sec = str(tema["texto_secundario"])
    filas = (
        base_datos.obtener_rutina_dia(
            dia, nivel, usuario["id"], modalidad=modalidad
        )
        if usuario
        else []
    )
    ejercicios = [
        (f["ejercicio"], f["series"], f["repeticiones"], f["descanso"]) for f in filas
    ]

    vista_ejercicios = crear_vista_ejercicios(
        filas if filas else [("DESCANSO TOTAL", "0", "0", "---")],
        escala,
        page.width or 400,
        modalidad=modalidad,
    )

    def al_iniciar_entrenamiento(_e):
        if not filas or grupo.upper() == "DESCANSO":
            _mostrar_snackbar(
                page,
                ft.SnackBar(
                    content=ft.Text(
                        "Esta rutina no contiene ejercicios activos para entrenar.",
                        color=color_sobre,
                        weight=ft.FontWeight.BOLD,
                    ),
                    bgcolor=color_primario,
                    duration=3000,
                ),
            )
            return

        sig = inspect.signature(mostrar_entrenamiento_activo)
        acepta_modalidad = "modalidad" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        volver_callback = lambda: mostrar_detalle_rutina(
            page,
            dia,
            grupo,
            abrir_menu,
            actualizar_pantalla,
            mostrar_seccion_rutinas,
        )
        if acepta_modalidad:
            mostrar_entrenamiento_activo(
                page=page,
                dia=dia,
                grupo=grupo,
                ejercicios_datos=filas,
                abrir_menu=abrir_menu,
                actualizar_pantalla=actualizar_pantalla,
                volver_a_inicio=volver_callback,
                modalidad=modalidad,
            )
        else:
            mostrar_entrenamiento_activo(
                page=page,
                dia=dia,
                grupo=grupo,
                ejercicios_datos=ejercicios,
                abrir_menu=abrir_menu,
                actualizar_pantalla=actualizar_pantalla,
                volver_a_inicio=volver_callback,
            )

    boton_iniciar_entrenamiento = ft.Container(
        content=ft.Row(
            controls=[
                ft.Text(
                    "🔥 INICIAR MODO ENTRENAMIENTO ACTIVO",
                    color=color_sobre,
                    weight=ft.FontWeight.BOLD,
                    size=round(13 * escala),
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        padding=ft.Padding(16, 12, 16, 12),
        bgcolor=color_primario,
        border_radius=10,
        alignment=ft.Alignment(0, 0),
        ink=True,
        on_click=al_iniciar_entrenamiento,
    )

    contenido = ft.Column(
        controls=[
            encabezado(page, abrir_menu),
            ft.Row(
                controls=[
                    ft.Container(
                        content=ft.Text(
                            "← VOLVER",
                            color=color_primario,
                            weight=ft.FontWeight.BOLD,
                            size=13,
                        ),
                        padding=ft.Padding(12, 8, 12, 8),
                        bgcolor=color_suave,
                        border_radius=8,
                        on_click=lambda _: mostrar_seccion_rutinas(),
                        tooltip="Volver a rutinas",
                    ),
                    ft.Column(
                        controls=[
                            ft.Text(
                                f"{dia.upper()}",
                                size=round(20 * escala),
                                weight=ft.FontWeight.BOLD,
                                color=color_texto,
                            ),
                            ft.Text(
                                f"{grupo.upper()}",
                                size=round(15 * escala),
                                weight=ft.FontWeight.BOLD,
                                color=color_primario,
                            ),
                            ft.Text(
                                f"MODALIDAD: {modalidad.upper()}",
                                size=round(11 * escala),
                                weight=ft.FontWeight.BOLD,
                                color=color_texto_sec,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=2,
                    ),
                ],
                alignment=ft.MainAxisAlignment.START,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                wrap=True,
            ),
            boton_iniciar_entrenamiento,
            vista_ejercicios,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.controls.clear()
    page.add(crear_pantalla(contenido, modalidad=modalidad))
    page.update()
