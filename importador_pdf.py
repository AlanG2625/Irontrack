import base64
import json
import re
from typing import Any

import httpx

import base_datos
from utilidades import normalizar_texto

MODELO_GEMINI_DEFECTO = "gemini-2.5-flash"
GEMINI_API_URL_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DIAS_VALIDOS = (
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
)
MAX_PDF_BYTES = 20 * 1024 * 1024

GEMINI_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "modalidad_detectada": {
            "type": "STRING",
            "enum": list(base_datos.MODALIDADES),
        },
        "dias": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "dia_semana": {
                        "type": "STRING",
                        "enum": list(DIAS_VALIDOS),
                    },
                    "grupo_muscular": {"type": "STRING"},
                    "ejercicios": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "ejercicio": {"type": "STRING"},
                                "series": {"type": "STRING"},
                                "repeticiones": {"type": "STRING"},
                                "descanso": {"type": "STRING"},
                                "descanso_ejercicio": {"type": "STRING"},
                                "bloque_id": {"type": "INTEGER", "nullable": True},
                                "orden": {"type": "INTEGER"},
                            },
                            "required": [
                                "ejercicio",
                                "series",
                                "repeticiones",
                                "descanso",
                            ],
                        },
                    },
                },
                "required": ["dia_semana", "grupo_muscular", "ejercicios"],
            },
        },
    },
    "required": ["dias"],
}

_MAPA_DIAS = {normalizar_texto(dia): dia for dia in DIAS_VALIDOS}
_MAPA_DIAS.update(
    {
        "lun": "Lunes",
        "mar": "Martes",
        "mie": "Miércoles",
        "jue": "Jueves",
        "vie": "Viernes",
        "sab": "Sábado",
        "dom": "Domingo",
        "monday": "Lunes",
        "tuesday": "Martes",
        "wednesday": "Miércoles",
        "thursday": "Jueves",
        "friday": "Viernes",
        "saturday": "Sábado",
        "sunday": "Domingo",
    }
)


class ErrorImportacionPDF(ValueError):
    """Error controlado durante la lectura, análisis o importación de un PDF."""


def _sanitizar_mensaje_error(mensaje: str, api_key: str = "") -> str:
    texto = str(mensaje or "")
    clave = (api_key or "").strip()
    if clave:
        texto = texto.replace(clave, "***")
    texto = re.sub(r"key=[^&\s]+", "key=***", texto, flags=re.IGNORECASE)
    return texto


def _normalizar_dia(dia_raw: Any) -> str | None:
    clave = normalizar_texto(str(dia_raw or ""))
    if clave in _MAPA_DIAS:
        return _MAPA_DIAS[clave]
    for prefijo, dia_canonico in _MAPA_DIAS.items():
        if clave.startswith(prefijo):
            return dia_canonico
    return None


def _normalizar_modalidad_segura(modalidad: str | None) -> str:
    valor = normalizar_texto(str(modalidad or base_datos.MODALIDAD_DEFECTO))
    for opcion in base_datos.MODALIDADES:
        if normalizar_texto(opcion) == valor:
            return opcion
    return base_datos.MODALIDAD_DEFECTO


def _normalizar_bloque_id(bloque_raw: Any) -> int | None:
    if bloque_raw is None or isinstance(bloque_raw, bool):
        return None
    texto = str(bloque_raw).strip()
    if not texto or texto.lower() in ("none", "null", "0", "individual"):
        return None
    try:
        num = int(texto)
        return num if num > 0 else None
    except ValueError:
        return None


def construir_payload_gemini(
    pdf_bytes: bytes,
    modalidad: str = base_datos.MODALIDAD_DEFECTO,
    nivel: str = "Intermedio",
) -> dict[str, Any]:
    if not isinstance(pdf_bytes, (bytes, bytearray)) or len(pdf_bytes) == 0:
        raise ErrorImportacionPDF("El archivo PDF está vacío o no se pudo leer.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ErrorImportacionPDF(
            "El archivo PDF supera el límite permitido de 20 MB."
        )

    modalidad_norm = _normalizar_modalidad_segura(modalidad)
    nivel_norm = str(nivel or "Intermedio").strip() or "Intermedio"
    pdf_b64 = base64.b64encode(bytes(pdf_bytes)).decode("ascii")

    instruccion = (
        "Extrae la rutina de entrenamiento contenida en el documento PDF adjunto y "
        "devuelve exclusivamente JSON válido conforme al esquema solicitado.\n"
        f"Modalidad objetivo del usuario: {modalidad_norm}. Nivel: {nivel_norm}.\n"
        "Reglas:\n"
        "- Mapea cada día a uno de: Lunes, Martes, Miércoles, Jueves, Viernes, Sábado, Domingo.\n"
        "- Para cada ejercicio indica: ejercicio, series, repeticiones (o tiempo/distancia), "
        "descanso (entre series/rondas), descanso_ejercicio (transición al siguiente ejercicio, ej. '60 SEG'), "
        "orden (entero consecutivo desde 1) y bloque_id.\n"
        "- Si varios ejercicios forman una biserie, triserie o circuito, asígnales el mismo entero "
        "positivo en bloque_id (ej. 1, 2). Si es un ejercicio individual, usa null en bloque_id."
    )

    return {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": instruccion},
                    {
                        "inlineData": {
                            "mimeType": "application/pdf",
                            "data": pdf_b64,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": GEMINI_RESPONSE_SCHEMA,
        },
    }


def _limpiar_json_crudo(texto: str) -> str:
    limpio = texto.strip()
    if limpio.startswith("```"):
        limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
        limpio = re.sub(r"\s*```$", "", limpio)
    return limpio.strip()


def normalizar_rutina_importada(
    datos_crudos: dict[str, Any] | list[dict[str, Any]] | str,
    modalidad: str = base_datos.MODALIDAD_DEFECTO,
) -> list[dict[str, Any]]:
    _ = _normalizar_modalidad_segura(modalidad)

    if isinstance(datos_crudos, str):
        texto = _limpiar_json_crudo(datos_crudos)
        if not texto:
            raise ErrorImportacionPDF("La respuesta de Gemini llegó vacía.")
        try:
            datos = json.loads(texto)
        except json.JSONDecodeError as error:
            raise ErrorImportacionPDF(
                "No se pudo interpretar la respuesta JSON devuelta por Gemini."
            ) from error
    else:
        datos = datos_crudos

    if isinstance(datos, list):
        lista_dias_cruda = datos
    elif isinstance(datos, dict):
        lista_dias_cruda = datos.get("dias")
        if not isinstance(lista_dias_cruda, list):
            raise ErrorImportacionPDF(
                "El formato de rutina devuelto no contiene la lista de días esperada."
            )
    else:
        raise ErrorImportacionPDF(
            "La respuesta de Gemini no tiene una estructura válida."
        )

    dias_agrupados: dict[str, dict[str, Any]] = {}
    orden_dias: list[str] = []

    for dia_obj in lista_dias_cruda:
        if not isinstance(dia_obj, dict):
            continue
        dia_canon = _normalizar_dia(dia_obj.get("dia_semana") or dia_obj.get("dia"))
        if not dia_canon:
            continue

        grupo = str(
            dia_obj.get("grupo_muscular") or dia_obj.get("grupo") or ""
        ).strip() or "ENTRENAMIENTO"
        ejercicios_raw = dia_obj.get("ejercicios")
        if not isinstance(ejercicios_raw, list):
            continue

        if dia_canon not in dias_agrupados:
            dias_agrupados[dia_canon] = {
                "dia_semana": dia_canon,
                "grupo_muscular": grupo,
                "ejercicios": [],
            }
            orden_dias.append(dia_canon)

        lista_destino = dias_agrupados[dia_canon]["ejercicios"]
        for ej_raw in ejercicios_raw:
            if not isinstance(ej_raw, dict):
                continue
            nombre_ej = str(
                ej_raw.get("ejercicio") or ej_raw.get("nombre") or ""
            ).strip()
            if not nombre_ej:
                continue

            series_val = str(ej_raw.get("series") or "").strip() or "3"
            reps_raw = (
                ej_raw.get("repeticiones")
                if "repeticiones" in ej_raw
                else ej_raw.get("reps")
            )
            reps_val = str(reps_raw or "").strip() or "10"
            desc_val = str(ej_raw.get("descanso") or "").strip() or "90 SEG"
            desc_ej_val = (
                str(ej_raw.get("descanso_ejercicio") or "").strip()
                or base_datos.DESCANSO_EJERCICIO_DEFECTO
            )
            bloque_val = _normalizar_bloque_id(ej_raw.get("bloque_id"))
            orden_raw = ej_raw.get("orden")
            try:
                orden_val = (
                    int(orden_raw)
                    if orden_raw is not None and str(orden_raw).strip() != ""
                    else len(lista_destino) + 1
                )
            except (TypeError, ValueError):
                orden_val = len(lista_destino) + 1

            lista_destino.append(
                {
                    "ejercicio": nombre_ej,
                    "series": series_val,
                    "repeticiones": reps_val,
                    "descanso": desc_val,
                    "descanso_ejercicio": desc_ej_val,
                    "bloque_id": bloque_val,
                    "orden": orden_val,
                }
            )

    dias_validos = [
        dias_agrupados[d]
        for d in orden_dias
        if dias_agrupados[d]["ejercicios"]
    ]
    if not dias_validos:
        raise ErrorImportacionPDF(
            "No se encontraron ejercicios válidos en el PDF analizado."
        )

    for dia_item in dias_validos:
        dia_item["ejercicios"].sort(key=lambda item: int(item.get("orden") or 0))
        for idx, ej_item in enumerate(dia_item["ejercicios"], start=1):
            ej_item["orden"] = idx

    return dias_validos


def _extraer_texto_respuesta_gemini(cuerpo: dict[str, Any]) -> str:
    if not isinstance(cuerpo, dict):
        raise ErrorImportacionPDF("Respuesta inesperada del servidor de Gemini.")

    prompt_feedback = cuerpo.get("promptFeedback")
    if isinstance(prompt_feedback, dict) and prompt_feedback.get("blockReason"):
        raise ErrorImportacionPDF(
            f"Gemini bloqueó el análisis del documento ({prompt_feedback['blockReason']})."
        )

    candidatos = cuerpo.get("candidates")
    if not isinstance(candidatos, list) or not candidatos:
        raise ErrorImportacionPDF(
            "Gemini no devolvió resultados para el PDF proporcionado."
        )

    primer_candidato = candidatos[0] if isinstance(candidatos[0], dict) else {}
    contenido = primer_candidato.get("content") or {}
    partes = contenido.get("parts") or []
    textos = [
        str(parte.get("text"))
        for parte in partes
        if isinstance(parte, dict) and parte.get("text")
    ]
    texto_unido = "\n".join(textos).strip()
    if not texto_unido:
        finish_reason = primer_candidato.get("finishReason")
        if finish_reason:
            raise ErrorImportacionPDF(
                f"Gemini finalizó sin texto utilizable ({finish_reason})."
            )
        raise ErrorImportacionPDF("Gemini devolvió una respuesta vacía.")
    return texto_unido


def extraer_rutina_desde_pdf(
    pdf_bytes: bytes,
    api_key: str,
    modalidad: str = base_datos.MODALIDAD_DEFECTO,
    nivel: str = "Intermedio",
    modelo: str = MODELO_GEMINI_DEFECTO,
    client: httpx.Client | None = None,
    timeout: float = 60.0,
) -> list[dict[str, Any]]:
    clave = str(api_key or "").strip()
    if not clave:
        raise ErrorImportacionPDF(
            "Ingresa una API Key de Gemini válida antes de analizar el PDF."
        )

    payload = construir_payload_gemini(
        pdf_bytes, modalidad=modalidad, nivel=nivel
    )
    modelo_limpio = str(modelo or MODELO_GEMINI_DEFECTO).strip() or MODELO_GEMINI_DEFECTO
    url = f"{GEMINI_API_URL_BASE}/{modelo_limpio}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": clave,
    }

    try:
        if client is not None:
            respuesta = client.post(url, headers=headers, json=payload)
        else:
            with httpx.Client(timeout=timeout) as http_client:
                respuesta = http_client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as error:
        raise ErrorImportacionPDF(
            "Tiempo de espera agotado al conectar con Gemini API. Intenta nuevamente."
        ) from error
    except httpx.RequestError as error:
        detalle = _sanitizar_mensaje_error(str(error), clave)
        raise ErrorImportacionPDF(
            f"Error de red al conectar con Gemini API: {detalle}"
        ) from error
    except Exception as error:
        detalle = _sanitizar_mensaje_error(str(error), clave)
        raise ErrorImportacionPDF(
            f"Fallo inesperado al consultar Gemini API: {detalle}"
        ) from error

    if respuesta.status_code in (401, 403):
        raise ErrorImportacionPDF(
            f"API Key de Gemini inválida o sin permisos (HTTP {respuesta.status_code})."
        )
    if respuesta.status_code == 429:
        raise ErrorImportacionPDF(
            "Límite de cuota de Gemini API alcanzado (HTTP 429). Intenta más tarde."
        )
    if respuesta.status_code >= 400:
        raise ErrorImportacionPDF(
            f"Error de Gemini API al procesar el PDF (HTTP {respuesta.status_code})."
        )

    try:
        cuerpo = respuesta.json()
    except ValueError as error:
        raise ErrorImportacionPDF(
            "La respuesta HTTP de Gemini no contiene JSON válido."
        ) from error

    texto_json = _extraer_texto_respuesta_gemini(cuerpo)
    return normalizar_rutina_importada(texto_json, modalidad=modalidad)


def guardar_rutina_importada(
    rutina_normalizada: dict[str, Any] | list[dict[str, Any]],
    usuario_id: int | None = None,
    nivel: str | None = None,
    modalidad: str | None = None,
    reemplazar_existentes: bool = True,
) -> int:
    usuario_activo = (
        base_datos.obtener_usuario_activo()
        if (usuario_id is None or nivel is None or modalidad is None)
        else None
    )
    uid = usuario_id if usuario_id is not None else (
        usuario_activo["id"] if usuario_activo else None
    )
    niv = nivel if nivel is not None else (
        usuario_activo["nivel_experiencia"] if usuario_activo else None
    )
    if not uid or not niv:
        raise ErrorImportacionPDF("No hay un usuario con sesión activa para guardar.")

    if isinstance(rutina_normalizada, dict):
        dias_lista = rutina_normalizada.get("dias") or []
        modalidad_origen = rutina_normalizada.get("modalidad")
    elif isinstance(rutina_normalizada, list):
        dias_lista = rutina_normalizada
        modalidad_origen = None
    else:
        raise ErrorImportacionPDF("La rutina a guardar no tiene un formato válido.")

    mod_destino = _normalizar_modalidad_segura(
        modalidad
        or modalidad_origen
        or (usuario_activo.get("modalidad") if usuario_activo else None)
    )

    dias_guardados = 0
    ejercicios_guardados = 0

    for dia_entry in dias_lista:
        if not isinstance(dia_entry, dict):
            continue
        dia_canon = _normalizar_dia(dia_entry.get("dia_semana"))
        if not dia_canon:
            continue
        ejercicios_nuevos = [
            ej
            for ej in (dia_entry.get("ejercicios") or [])
            if isinstance(ej, dict) and str(ej.get("ejercicio") or "").strip()
        ]
        if not ejercicios_nuevos:
            continue

        grupo_nuevo = (
            str(dia_entry.get("grupo_muscular") or "").strip() or "ENTRENAMIENTO"
        )
        existentes = base_datos.obtener_rutina_dia(
            dia_canon, nivel=niv, usuario_id=uid, modalidad=mod_destino
        )

        if reemplazar_existentes:
            ids_eliminados = [reg["id"] for reg in existentes]
            payload_ejercicios = [
                {
                    "id": None,
                    "ejercicio": str(ej["ejercicio"]).strip(),
                    "series": str(ej.get("series") or "3").strip() or "3",
                    "repeticiones": str(ej.get("repeticiones") or "10").strip() or "10",
                    "descanso": str(ej.get("descanso") or "90 SEG").strip() or "90 SEG",
                    "descanso_ejercicio": (
                        str(ej.get("descanso_ejercicio") or "").strip()
                        or base_datos.DESCANSO_EJERCICIO_DEFECTO
                    ),
                    "bloque_id": _normalizar_bloque_id(ej.get("bloque_id")),
                    "orden": int(ej["orden"]) if ej.get("orden") is not None else idx,
                }
                for idx, ej in enumerate(ejercicios_nuevos, start=1)
            ]
            grupo_final = grupo_nuevo
        else:
            ids_eliminados = []
            max_orden = max(
                [int(reg.get("orden") or 0) for reg in existentes], default=0
            )
            bloques_existentes = [
                int(reg["bloque_id"])
                for reg in existentes
                if reg.get("bloque_id") is not None
                and str(reg["bloque_id"]).isdigit()
            ]
            max_bloque = max(bloques_existentes, default=0)

            payload_ejercicios = [
                {
                    "id": reg["id"],
                    "ejercicio": reg["ejercicio"],
                    "series": reg["series"],
                    "repeticiones": reg["repeticiones"],
                    "descanso": reg["descanso"],
                    "descanso_ejercicio": reg.get(
                        "descanso_ejercicio", base_datos.DESCANSO_EJERCICIO_DEFECTO
                    ),
                    "bloque_id": reg.get("bloque_id"),
                    "orden": int(reg["orden"]) if reg.get("orden") is not None else idx,
                }
                for idx, reg in enumerate(existentes, start=1)
            ]

            for offset, ej in enumerate(ejercicios_nuevos, start=1):
                bloque_ej = _normalizar_bloque_id(ej.get("bloque_id"))
                bloque_final = (
                    (max_bloque + bloque_ej) if bloque_ej is not None else None
                )
                payload_ejercicios.append(
                    {
                        "id": None,
                        "ejercicio": str(ej["ejercicio"]).strip(),
                        "series": str(ej.get("series") or "3").strip() or "3",
                        "repeticiones": str(ej.get("repeticiones") or "10").strip() or "10",
                        "descanso": str(ej.get("descanso") or "90 SEG").strip() or "90 SEG",
                        "descanso_ejercicio": (
                            str(ej.get("descanso_ejercicio") or "").strip()
                            or base_datos.DESCANSO_EJERCICIO_DEFECTO
                        ),
                        "bloque_id": bloque_final,
                        "orden": max_orden + offset,
                    }
                )

            grupo_final = (
                existentes[0]["grupo_muscular"] if existentes else grupo_nuevo
            )

        base_datos.guardar_rutina_dia(
            dia_semana=dia_canon,
            grupo_muscular=grupo_final,
            ejercicios=payload_ejercicios,
            ids_eliminados=ids_eliminados,
            nivel=niv,
            usuario_id=uid,
            modalidad=mod_destino,
        )
        dias_guardados += 1
        ejercicios_guardados += len(ejercicios_nuevos)

    if dias_guardados == 0:
        raise ErrorImportacionPDF(
            "No hubo días válidos con ejercicios para guardar."
        )

    return ejercicios_guardados
