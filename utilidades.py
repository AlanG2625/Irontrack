from pathlib import Path
import unicodedata


DIRECTORIO_IMAGENES = Path(__file__).resolve().parent / "assets"

DIAS_SEMANA_ESPANOL = {
    0: "Lunes",
    1: "Martes",
    2: "Miércoles",
    3: "Jueves",
    4: "Viernes",
    5: "Sábado",
    6: "Domingo",
}


def normalizar_texto(texto: str) -> str:
    """Elimina acentos y pasa a minúsculas para comparar nombres de archivo."""
    sin_acentos = "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto)
        if unicodedata.category(caracter) != "Mn"
    )
    return sin_acentos.lower().strip()


def obtener_nombre_imagen(nombre_buscado: str) -> str:
    """Busca el archivo real aunque el nombre se escriba con otros acentos."""
    ruta_exacta = DIRECTORIO_IMAGENES / nombre_buscado
    if ruta_exacta.exists():
        return nombre_buscado

    base_buscada = normalizar_texto(Path(nombre_buscado).stem)
    if DIRECTORIO_IMAGENES.exists():
        for archivo in DIRECTORIO_IMAGENES.iterdir():
            if archivo.is_file() and normalizar_texto(archivo.stem) == base_buscada:
                return archivo.name

    return nombre_buscado


def calcular_escala(page) -> float:
    ancho = page.width if page.width else 400
    return max(0.9, min(1.25, ancho / 450))
