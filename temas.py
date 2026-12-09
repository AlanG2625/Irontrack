import flet as ft

import base_datos


TEMAS_MODALIDAD: dict[str, dict[str, object]] = {
    "Gimnasio": {
        "modalidad": "Gimnasio",
        "primario": "#0ef8ff",
        "primario_suave": "#1A0ef8ff",
        "primario_borde": "#660ef8ff",
        "primario_fondo": "#1F0ef8ff",
        "fondo": "#07111f",
        "fondo_overlay": "#F207111f",
        "tarjeta": "#0a192f",
        "superficie": "#1AFFFFFF",
        "superficie_suave": "#0DFFFFFF",
        "superficie_campo": "#14FFFFFF",
        "texto": "#FFFFFF",
        "texto_secundario": "#A0AEC0",
        "sobre_primario": "#07111f",
        "borde_neutro": "#33FFFFFF",
        "usar_imagen_fondo": True,
    },
    "Calistenia": {
        "modalidad": "Calistenia",
        "primario": "#0BDE1D",
        "primario_suave": "#1A0BDE1D",
        "primario_borde": "#660BDE1D",
        "primario_fondo": "#1F0BDE1D",
        "fondo": "#000000",
        "fondo_overlay": "#F2000000",
        "tarjeta": "#111111",
        "superficie": "#14FFFFFF",
        "superficie_suave": "#0DFFFFFF",
        "superficie_campo": "#14FFFFFF",
        "texto": "#FFFFFF",
        "texto_secundario": "#D4D4D4",
        "sobre_primario": "#000000",
        "borde_neutro": "#33FFFFFF",
        "usar_imagen_fondo": False,
    },
    "Running": {
        "modalidad": "Running",
        "primario": "#F57E07",
        "primario_suave": "#1AF57E07",
        "primario_borde": "#66F57E07",
        "primario_fondo": "#1FF57E07",
        "fondo": "#000000",
        "fondo_overlay": "#F2000000",
        "tarjeta": "#121212",
        "superficie": "#14FFFFFF",
        "superficie_suave": "#0DFFFFFF",
        "superficie_campo": "#14FFFFFF",
        "texto": "#FFFFFF",
        "texto_secundario": "#E8E8E8",
        "sobre_primario": "#000000",
        "borde_neutro": "#33FFFFFF",
        "usar_imagen_fondo": False,
    },
}


def obtener_tema_modalidad(modalidad: str | None = None) -> dict[str, object]:
    """Devuelve la paleta de colores correspondiente a la modalidad indicada."""
    valor = str(modalidad or "Gimnasio").strip().lower()
    for clave, tema in TEMAS_MODALIDAD.items():
        if clave.lower() == valor:
            return dict(tema)
    return dict(TEMAS_MODALIDAD["Gimnasio"])


def obtener_tema_usuario_activo() -> dict[str, object]:
    """Obtiene el tema de la modalidad del usuario con sesión activa."""
    usuario = base_datos.obtener_usuario_activo()
    modalidad = usuario.get("modalidad") if isinstance(usuario, dict) else None
    return obtener_tema_modalidad(modalidad)


def aplicar_tema_pagina(page, modalidad: str | None = None) -> dict[str, object]:
    """Actualiza el color de fondo de la página y el drawer según la modalidad."""
    tema = (
        obtener_tema_modalidad(modalidad)
        if modalidad is not None
        else obtener_tema_usuario_activo()
    )
    if page is None:
        return tema

    page.bgcolor = str(tema["fondo"])
    drawer = getattr(page, "drawer", None)
    if drawer is not None:
        drawer.bgcolor = str(tema["tarjeta"])
        drawer.indicator_color = str(tema["primario_suave"])
        for ctrl in getattr(drawer, "controls", []) or []:
            if isinstance(ctrl, ft.Text) and "MENÚ" in str(getattr(ctrl, "value", "")).upper():
                ctrl.color = str(tema["primario"])
    return tema
