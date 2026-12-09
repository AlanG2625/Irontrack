import json
import flet as ft

import base_datos
from temas import obtener_tema_modalidad, obtener_tema_usuario_activo
from utilidades import obtener_nombre_imagen


def encabezado(page, abrir_menu):
    ancho_pantalla = page.width or 400
    tamano_boton = max(56, min(72, ancho_pantalla * 0.22))
    tamano_icono = tamano_boton - 8
    ancho_logo = min(120, max(96, ancho_pantalla * 0.375))

    return ft.Row(
        controls=[
            ft.Container(
                content=ft.Image(
                    src=obtener_nombre_imagen("Boton de menu.png"),
                    width=tamano_icono,
                    height=tamano_icono,
                    fit=ft.BoxFit.CONTAIN,
                ),
                tooltip="Abrir menú",
                width=tamano_boton,
                height=tamano_boton,
                alignment=ft.Alignment(0, 0),
                border_radius=tamano_boton / 2,
                ink=True,
                on_click=abrir_menu,
            ),
            ft.Image(
                src=obtener_nombre_imagen("Logo principal.png"),
                width=ancho_logo,
                height=54,
                fit=ft.BoxFit.CONTAIN,
            ),
            ft.Container(width=tamano_boton, height=tamano_boton),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def crear_pantalla(contenido, modalidad: str | None = None):
    tema = (
        obtener_tema_modalidad(modalidad)
        if modalidad is not None
        else obtener_tema_usuario_activo()
    )
    kwargs: dict = {
        "content": ft.SafeArea(
            content=ft.Container(content=contenido, padding=16, expand=True),
            expand=True,
        ),
        "expand": True,
        "bgcolor": str(tema["fondo"]),
    }
    if tema.get("usar_imagen_fondo", True):
        kwargs["image"] = ft.DecorationImage(
            src=obtener_nombre_imagen("Fondo.png"),
            fit=ft.BoxFit.COVER,
        )
    return ft.Container(**kwargs)


def tarjeta_responsiva(contenido):
    return ft.ResponsiveRow(
        controls=[
            ft.Container(
                content=contenido,
                padding=20,
                bgcolor="#1AFFFFFF",
                border_radius=10,
                col={"xs": 12, "sm": 10, "md": 8, "lg": 6},
            )
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        run_spacing=12,
    )


ETIQUETAS_MODALIDAD = {
    "Gimnasio": {
        "series": "SERIES",
        "repeticiones": "REPS",
        "descanso": "DESCANSO",
        "titulo_ejercicio": "EJERCICIO",
    },
    "Calistenia": {
        "series": "RONDAS",
        "repeticiones": "TIEMPO",
        "descanso": "DESCANSO",
        "titulo_ejercicio": "EJERCICIO",
    },
    "Running": {
        "series": "BLOQUES",
        "repeticiones": "DISTANCIA",
        "descanso": "RECUPERACIÓN",
        "titulo_ejercicio": "BLOQUE / SESIÓN",
    },
}

ETIQUETAS_EDITOR_MODALIDAD = {
    "Gimnasio": {
        "series_campo": "Series",
        "reps_campo": "Reps",
        "descanso_campo": "Descanso",
        "descanso_ejercicio_campo": "Descanso entre ejercicios",
        "grupo_campo": "Enfoque / Grupo muscular del día",
        "ejercicio_campo": "Ejercicio",
    },
    "Calistenia": {
        "series_campo": "Rondas",
        "reps_campo": "Tiempo",
        "descanso_campo": "Descanso",
        "descanso_ejercicio_campo": "Descanso entre ejercicios",
        "grupo_campo": "Enfoque / Habilidad del día",
        "ejercicio_campo": "Ejercicio",
    },
    "Running": {
        "series_campo": "Bloques",
        "reps_campo": "Distancia",
        "descanso_campo": "Recuperación",
        "descanso_ejercicio_campo": "Descanso entre ejercicios",
        "grupo_campo": "Enfoque / Sesión de running",
        "ejercicio_campo": "Ejercicio",
    },
}


def obtener_etiquetas_modalidad(modalidad: str | None = None) -> dict[str, str]:
    valor = str(modalidad or "Gimnasio").strip().lower()
    for clave, etiquetas in ETIQUETAS_MODALIDAD.items():
        if clave.lower() == valor:
            return dict(etiquetas)
    return dict(ETIQUETAS_MODALIDAD["Gimnasio"])


def obtener_etiquetas_editor(modalidad: str | None = None) -> dict[str, str]:
    valor = str(modalidad or "Gimnasio").strip().lower()
    for clave, etiquetas in ETIQUETAS_EDITOR_MODALIDAD.items():
        if clave.lower() == valor:
            return dict(etiquetas)
    return dict(ETIQUETAS_EDITOR_MODALIDAD["Gimnasio"])


def _normalizar_bloque_vista(bloque_id):
    if bloque_id is None:
        return None
    texto = str(bloque_id).strip()
    if not texto or texto.lower() in ("none", "null", "0", "individual"):
        return None
    return texto


def _normalizar_items_ejercicios(ejercicios) -> list[dict]:
    items = []
    for raw in ejercicios or []:
        if isinstance(raw, dict):
            reps_val = (
                raw.get("repeticiones")
                if "repeticiones" in raw
                else raw.get("reps", "")
            )
            bloque_id = _normalizar_bloque_vista(raw.get("bloque_id"))
            tipo_raw = raw.get("tipo_bloque")
            if not tipo_raw and bloque_id is not None:
                tipo_bloque = "circuito"
            else:
                tipo_bloque = base_datos._normalizar_tipo_bloque(tipo_raw)
            config_raw = (
                raw.get("bloque_config_dict")
                if "bloque_config_dict" in raw
                else raw.get("bloque_config")
            )
            config_dict = base_datos.construir_config_bloque(tipo_bloque, config_raw)
            tipo_obj = raw.get("tipo_objetivo")
            if tipo_obj:
                tipo_objetivo = base_datos._normalizar_tipo_objetivo(tipo_obj)
            else:
                tipo_objetivo = base_datos._inferir_tipo_objetivo_texto(str(reps_val or ""))
            items.append(
                {
                    "ejercicio": str(raw.get("ejercicio") or ""),
                    "series": str(raw.get("series") or ""),
                    "repeticiones": str(reps_val or ""),
                    "descanso": str(raw.get("descanso") or ""),
                    "bloque_id": bloque_id,
                    "descanso_ejercicio": str(raw.get("descanso_ejercicio") or "").strip(),
                    "tipo_bloque": tipo_bloque,
                    "bloque_nombre": str(raw.get("bloque_nombre") or "").strip(),
                    "bloque_config": config_dict,
                    "tipo_objetivo": tipo_objetivo,
                }
            )
        else:
            ej, ser, rep, desc = (list(raw) + ["", "", "", ""])[:4]
            items.append(
                {
                    "ejercicio": str(ej or ""),
                    "series": str(ser or ""),
                    "repeticiones": str(rep or ""),
                    "descanso": str(desc or ""),
                    "bloque_id": None,
                    "descanso_ejercicio": "",
                    "tipo_bloque": "estandar",
                    "bloque_nombre": "",
                    "bloque_config": {},
                    "tipo_objetivo": base_datos._inferir_tipo_objetivo_texto(str(rep or "")),
                }
            )
    return items


def _agrupar_bloques_ejercicios(items: list[dict]) -> list[tuple[str, list[dict]]]:
    conteo_bloques: dict[str, int] = {}
    for item in items:
        bid = item.get("bloque_id")
        if bid is not None:
            conteo_bloques[bid] = conteo_bloques.get(bid, 0) + 1

    bloques_agrupados: list[tuple[str, list[dict]]] = []
    bloques_visitados: set[str] = set()
    for item in items:
        bid = item.get("bloque_id")
        tipo_item = base_datos._normalizar_tipo_bloque(item.get("tipo_bloque"))
        es_metodo_unitario = tipo_item in ("emom", "tabata", "piramide")
        if bid is not None and (conteo_bloques.get(bid, 0) >= 2 or es_metodo_unitario):
            if bid in bloques_visitados:
                continue
            bloques_visitados.add(bid)
            miembros = [it for it in items if it.get("bloque_id") == bid]
            tipo_grupo = tipo_item if tipo_item != "estandar" else "circuito"
            bloques_agrupados.append((tipo_grupo, miembros))
        elif es_metodo_unitario:
            bloques_agrupados.append((tipo_item, [item]))
        else:
            bloques_agrupados.append(("individual", [item]))
    return bloques_agrupados


def _nombre_tipo_circuito(cantidad: int) -> str:
    if cantidad == 2:
        return "BISERIE"
    if cantidad == 3:
        return "TRISERIE"
    return "CIRCUITO"


def _etiqueta_tipo_bloque(tipo_bloque: str, miembros: list[dict]) -> str:
    primero = miembros[0]
    cfg = primero.get("bloque_config") or {}
    if tipo_bloque == "emom":
        return "EMOM"
    if tipo_bloque == "tabata":
        return "TABATA CLÁSICO" if cfg.get("es_clasico", True) else "TABATA PERSONALIZADO"
    if tipo_bloque == "piramide":
        mod = str(cfg.get("modalidad_piramide") or "completa").upper()
        return f"PIRÁMIDE {mod}"
    return _nombre_tipo_circuito(len(miembros))


def _resumen_parametros_bloque(
    tipo_bloque: str,
    miembros: list[dict],
    etiquetas: dict[str, str],
) -> list[tuple[str, str]]:
    primero = miembros[0]
    cfg = primero.get("bloque_config") or {}
    if tipo_bloque == "emom":
        dur = cfg.get("duracion_minutos") or primero.get("series") or 10
        rondas = cfg.get("rondas") or dur
        return [
            ("DURACIÓN", f"{dur} MIN"),
            ("RONDAS", f"{rondas} MINUTOS"),
        ]
    if tipo_bloque == "tabata":
        trab = cfg.get("trabajo_seg", 20)
        desc = cfg.get("descanso_seg", 10)
        inter = cfg.get("intervalos", 8)
        total_seg = (trab + desc) * inter
        return [
            ("TRABAJO / DESC", f"{trab}s / {desc}s"),
            ("INTERVALOS", f"{inter} ({total_seg // 60}m {total_seg % 60:02d}s)"),
        ]
    if tipo_bloque == "piramide":
        niveles = cfg.get("niveles") or [2, 4, 6, 8, 10, 8, 6, 4, 2]
        secuencia = "-".join(str(n) for n in niveles)
        desc_niv = cfg.get("descanso_entre_niveles_seg", 45)
        return [
            ("NIVELES", f"{len(niveles)} ({secuencia})"),
            ("DESCANSO", f"{desc_niv} SEG"),
        ]
    rondas = cfg.get("rondas") or primero.get("series") or 3
    desc_ronda = (
        f"{cfg['descanso_entre_rondas_seg']} SEG"
        if "descanso_entre_rondas_seg" in cfg and not primero.get("descanso")
        else str(primero.get("descanso") or "90 SEG")
    )
    pares = [
        (etiquetas["series"], str(rondas)),
        (f"{etiquetas['descanso']} RONDA", desc_ronda),
    ]
    desc_ej = cfg.get("descanso_entre_ejercicios_seg", 0)
    if desc_ej:
        pares.append(("ENTRE EJ.", f"{desc_ej} SEG"))
    return pares


def _crear_tarjeta_bloque(
    tipo_bloque: str,
    miembros: list[dict],
    etiquetas: dict[str, str],
    escala: float,
    tema: dict[str, object] | None = None,
):
    tema_activo = tema or obtener_tema_modalidad("Gimnasio")
    color_primario = str(tema_activo["primario"])
    color_sobre = str(tema_activo["sobre_primario"])
    color_suave = str(tema_activo["primario_suave"])
    color_fondo_bloque = str(tema_activo["primario_fondo"])
    color_texto = str(tema_activo["texto"])

    primero = miembros[0]
    titulo_badge = _etiqueta_tipo_bloque(tipo_bloque, miembros)
    bloque_nombre = str(primero.get("bloque_nombre") or "").strip()
    if bloque_nombre:
        titulo_badge = f"{titulo_badge} · {bloque_nombre.upper()}"

    filas_miembros = []
    for idx, item in enumerate(miembros, start=1):
        tipo_obj = item.get("tipo_objetivo", "reps")
        etiqueta_obj = "TIEMPO" if tipo_obj == "tiempo" else "REPS"
        if tipo_bloque == "piramide":
            etiqueta_obj = "ESTÁTICO (SEG)" if tipo_obj == "tiempo" else "DINÁMICO (REPS)"
            valor_obj = f"{item['repeticiones']}" if item.get("repeticiones") else "Según nivel"
        elif tipo_bloque == "emom":
            etiqueta_obj = "POR MINUTO"
            valor_obj = item["repeticiones"]
        else:
            valor_obj = item["repeticiones"]
            if tipo_obj == "tiempo" and valor_obj.isdigit():
                valor_obj = f"{valor_obj} SEG"

        filas_miembros.append(
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Text(
                            f"{idx}. {item['ejercicio']}",
                            size=max(12, round(13 * escala)),
                            weight=ft.FontWeight.W_600,
                            color=color_texto,
                            expand=True,
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"{etiqueta_obj}: {valor_obj}",
                                size=max(10, round(11 * escala)),
                                weight=ft.FontWeight.BOLD,
                                color=color_primario,
                            ),
                            padding=ft.Padding(8, 4, 8, 4),
                            bgcolor=color_suave,
                            border_radius=6,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                ),
                padding=ft.Padding(10, 8, 10, 8),
                bgcolor=str(tema_activo["superficie_suave"]),
                border_radius=8,
            )
        )

    parametros = _resumen_parametros_bloque(tipo_bloque, miembros, etiquetas)
    resumen_ronda = ft.Row(
        controls=[
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            clave,
                            size=max(10, round(11 * escala)),
                            weight=ft.FontWeight.BOLD,
                            color=color_primario,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Text(
                            valor,
                            size=max(12, round(13 * escala)),
                            color=color_texto,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=2,
                ),
                expand=1,
                padding=8,
                bgcolor=str(tema_activo["superficie_suave"]),
                border_radius=8,
                alignment=ft.Alignment(0, 0),
            )
            for clave, valor in parametros
        ],
        spacing=8,
    )

    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Text(
                                f"⚡ {titulo_badge} · {len(miembros)} EJ.",
                                size=max(11, round(12 * escala)),
                                weight=ft.FontWeight.BOLD,
                                color=color_sobre,
                            ),
                            padding=ft.Padding(10, 4, 10, 4),
                            bgcolor=color_primario,
                            border_radius=12,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                resumen_ronda,
                ft.Column(controls=filas_miembros, spacing=6),
            ],
            spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        padding=12,
        bgcolor=color_fondo_bloque,
        border_radius=10,
        border=ft.Border.all(1.5, color_primario),
    )


def _crear_tarjeta_circuito(miembros: list[dict], etiquetas: dict[str, str], escala: float):
    return _crear_tarjeta_bloque("circuito", miembros, etiquetas, escala)


def crear_vista_ejercicios(ejercicios, escala, ancho, modalidad="Gimnasio"):
    etiquetas = obtener_etiquetas_modalidad(modalidad)
    tema = obtener_tema_modalidad(modalidad)
    color_primario = str(tema["primario"])
    color_texto = str(tema["texto"])
    color_texto_sec = str(tema["texto_secundario"])

    items = _normalizar_items_ejercicios(ejercicios)
    bloques = _agrupar_bloques_ejercicios(items)

    def _crear_tarjeta_individual(item: dict):
        tipo_obj = item.get("tipo_objetivo", "reps")
        etiqueta_rep = (
            "TIEMPO"
            if (tipo_obj == "tiempo" and etiquetas["repeticiones"] != "DISTANCIA")
            else etiquetas["repeticiones"]
        )
        valor_rep = str(item["repeticiones"])
        if tipo_obj == "tiempo" and valor_rep.isdigit():
            valor_rep = f"{valor_rep} SEG"
        datos = []
        for etiqueta, valor in (
            (etiquetas["series"], item["series"]),
            (etiqueta_rep, valor_rep),
            (etiquetas["descanso"], item["descanso"]),
        ):
            datos.append(
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(
                                etiqueta,
                                size=max(10, round(11 * escala)),
                                weight=ft.FontWeight.BOLD,
                                color=color_primario,
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Text(
                                str(valor),
                                size=max(12, round(14 * escala)),
                                color=color_texto,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=3,
                    ),
                    expand=1,
                    padding=8,
                    bgcolor=str(tema["superficie_suave"]),
                    border_radius=8,
                    alignment=ft.Alignment(0, 0),
                )
            )

        controles_tarjeta = [
            ft.Text(
                item["ejercicio"],
                size=max(14, round(16 * escala)),
                weight=ft.FontWeight.BOLD,
                color=color_texto,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Row(controls=datos, spacing=8),
        ]
        if item.get("descanso_ejercicio"):
            controles_tarjeta.append(
                ft.Text(
                    f"Transición al siguiente: {item['descanso_ejercicio']}",
                    size=max(10, round(11 * escala)),
                    color=color_texto_sec,
                    text_align=ft.TextAlign.CENTER,
                )
            )

        return ft.Container(
            content=ft.Column(
                controls=controles_tarjeta,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=12,
            bgcolor=str(tema["superficie"]),
            border_radius=10,
            border=ft.Border(
                left=ft.BorderSide(2, color_primario),
                top=ft.BorderSide(0.5, "#33FFFFFF"),
                right=ft.BorderSide(0.5, "#33FFFFFF"),
                bottom=ft.BorderSide(0.5, "#33FFFFFF"),
            ),
        )

    if ancho < 640:
        tarjetas = []
        for tipo, miembros in bloques:
            if tipo != "individual":
                tarjetas.append(
                    _crear_tarjeta_bloque(tipo, miembros, etiquetas, escala, tema)
                )
            else:
                tarjetas.append(_crear_tarjeta_individual(miembros[0]))

        return ft.Column(
            controls=tarjetas,
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

    controles_grid = []
    for tipo, miembros in bloques:
        if tipo != "individual":
            tarjeta_bloque = _crear_tarjeta_bloque(
                tipo, miembros, etiquetas, escala, tema
            )
            tarjeta_bloque.col = {"xs": 12, "sm": 12, "md": 12, "lg": 12}
            controles_grid.append(tarjeta_bloque)
        else:
            tarjeta_ind = _crear_tarjeta_individual(miembros[0])
            tarjeta_ind.col = {"xs": 12, "sm": 6, "md": 6, "lg": 4}
            controles_grid.append(tarjeta_ind)

    return ft.ResponsiveRow(
        controls=controles_grid,
        spacing=10,
        run_spacing=10,
    )
