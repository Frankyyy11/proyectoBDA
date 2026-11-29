"""Lectura y normalización del archivo de promociones (F1).

La revisión puede usar otros archivos con la misma estructura pero distintos valores,
más o menos datos y atributos propios por departamento. Por eso solo se exigen los
campos mínimos del enunciado (id, nombre, departamento, descuento) y todo atributo
adicional se conserva tal cual.
"""
import json

# nombre estándar -> posibles nombres en el JSON (se compara sin mayúsculas)
_ALIAS = {
    "id": ("id", "_id", "identificador", "codigo", "código", "id_promocion", "idpromocion"),
    "nombre": ("nombre", "nombre_promocion", "nombrepromocion", "promocion", "promoción", "titulo", "título"),
    "departamento": ("departamento", "nombre_departamento", "depto", "depto.", "seccion", "sección"),
    "descuento": ("descuento", "oferta", "beneficio"),
}
_OBLIGATORIOS = ("id", "nombre", "departamento")


def _buscar(promo, estandar):
    minusculas = {str(k).lower(): k for k in promo}
    for alias in _ALIAS[estandar]:
        if alias in minusculas:
            return promo[minusculas[alias]]
    return None


def normalizar_promociones(contenido):
    """Recibe bytes/str con JSON y devuelve (lista_de_promociones, advertencias).

    Lanza ValueError con un mensaje claro para el usuario si el archivo no sirve.
    """
    try:
        if isinstance(contenido, bytes):
            contenido = contenido.decode("utf-8-sig")
        datos = json.loads(contenido)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("El archivo no es un JSON válido")

    if isinstance(datos, dict):  # {"promociones": [...]}
        listas = [v for v in datos.values() if isinstance(v, list)]
        if len(listas) != 1:
            raise ValueError("No se encontró la lista de promociones en el archivo")
        datos = listas[0]
    if not isinstance(datos, list) or not datos:
        raise ValueError("El archivo no contiene promociones")

    resultado, vistos = [], set()
    for i, promo in enumerate(datos, start=1):
        if not isinstance(promo, dict):
            raise ValueError(f"La promoción #{i} no tiene el formato esperado")
        normal = dict(promo)
        for campo in _OBLIGATORIOS + ("descuento",):
            valor = _buscar(promo, campo)
            if valor is not None:
                normal[campo] = valor
        faltan = [c for c in _OBLIGATORIOS if normal.get(c) in (None, "")]
        if faltan:
            raise ValueError(f"La promoción #{i} no tiene: {', '.join(faltan)}")
        normal["id"] = str(normal["id"]).strip()
        normal["nombre"] = str(normal["nombre"]).strip()
        normal["departamento"] = str(normal["departamento"]).strip()
        if normal["id"] in vistos:
            raise ValueError(f"El identificador '{normal['id']}' está repetido en el archivo")
        vistos.add(normal["id"])
        resultado.append(normal)
    return resultado
