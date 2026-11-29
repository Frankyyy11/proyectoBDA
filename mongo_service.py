import json
import os
from datetime import datetime

from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError


# Configuración y conexión
# --------------------------------------------------------------------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "tienda_cupones")

CAMPOS_OBLIGATORIOS = ("id", "nombre", "departamento", "descuento")

_db = None  

def _get_db():
    global _db
    if _db is None:
        cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
        _db = cliente[MONGO_DB]
        _crear_indices(_db)
    return _db


def _crear_indices(db):
    db.promociones.create_index([("id", ASCENDING)], unique=True, name="uq_promo_id")
    db.cupones.create_index([("codigo", ASCENDING)], unique=True, name="uq_cupon_codigo")
    db.cupones.create_index(
        [("cliente_key", ASCENDING), ("promo_id", ASCENDING)],
        unique=True,
        name="uq_cliente_promo",
    )
    db.cupones.create_index([("departamento", ASCENDING)], name="ix_departamento")


def _normalizar_cliente(nombre):
    return " ".join(str(nombre).split()).casefold()



# Carga inicial del JSON
# --------------------------------------------------------------------------
def _leer_json(datos):
    if isinstance(datos, (bytes, bytearray)):
        datos = datos.decode("utf-8-sig")
    if isinstance(datos, str):
        datos = json.loads(datos)
    return datos


def _validar_promociones(lista):
    errores, limpias, ids_vistos = [], [], set()

    if not isinstance(lista, list) or len(lista) == 0:
        return [], ["El archivo debe contener una lista con al menos una promoción."]

    for i, promo in enumerate(lista, start=1):
        if not isinstance(promo, dict):
            errores.append(f"Elemento {i}: no es un objeto JSON válido.")
            continue
        faltantes = [
            c for c in CAMPOS_OBLIGATORIOS
            if promo.get(c) is None or str(promo.get(c)).strip() == ""
        ]
        if faltantes:
            errores.append(f"Elemento {i}: faltan campos obligatorios ({', '.join(faltantes)}).")
            continue

        promo = dict(promo) 
        for c in CAMPOS_OBLIGATORIOS:
            promo[c] = str(promo[c]).strip()

        if promo["id"] in ids_vistos:
            errores.append(f"Elemento {i}: el id '{promo['id']}' está repetido en el archivo.")
            continue
        ids_vistos.add(promo["id"])
        limpias.append(promo)

    return limpias, errores


def cargar_json(datos, reemplazar=False):
    try:
        lista = _leer_json(datos)
    except (ValueError, UnicodeDecodeError) as e:
        return False, f"El archivo no es un JSON válido: {e}", 0

    promos, errores = _validar_promociones(lista)
    if errores:
        detalle = " ".join(errores[:3])
        extra = f" (y {len(errores) - 3} error(es) más)" if len(errores) > 3 else ""
        return False, f"No se cargó nada. {detalle}{extra}", 0

    try:
        db = _get_db()
        if reemplazar:
            db.promociones.delete_many({})
        nuevas = 0
        for p in promos:
            res = db.promociones.replace_one({"id": p["id"]}, p, upsert=True)
            if res.upserted_id is not None:
                nuevas += 1
    except PyMongoError as e:
        return False, f"Error de MongoDB al cargar el archivo: {e}", 0

    actualizadas = len(promos) - nuevas
    msg = f"Se cargaron {len(promos)} promociones ({nuevas} nuevas, {actualizadas} actualizadas)."
    return True, msg, len(promos)


# Consultas al catálogo
# --------------------------------------------------------------------------
def listar_catalogo():
    cursor = _get_db().promociones.find(
        {}, {"_id": 0, "id": 1, "nombre": 1, "departamento": 1, "descuento": 1}
    ).sort("id", ASCENDING)
    return list(cursor)


def obtener_promocion(promo_id):
    return _get_db().promociones.find_one({"id": str(promo_id)}, {"_id": 0})



# Cupones
# --------------------------------------------------------------------------
def cliente_tiene_cupon(cliente, promo_id):
    return _get_db().cupones.count_documents(
        {"cliente_key": _normalizar_cliente(cliente), "promo_id": str(promo_id)},
        limit=1,
    ) > 0


def _siguiente_codigo(db, promo_id):
    doc = db.contadores.find_one_and_update(
        {"_id": promo_id},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return f"{promo_id}-{doc['seq']:04d}"


def registrar_cupon(cliente, promo_id):
    nombre = " ".join(str(cliente or "").split())
    if not nombre:
        return False, "Debe indicar el nombre del cliente.", None

    promo_id = str(promo_id)
    try:
        db = _get_db()
        promo = db.promociones.find_one({"id": promo_id})
        if promo is None:
            return False, "La promoción no existe en el catálogo.", None

        clave = _normalizar_cliente(nombre)
        if cliente_tiene_cupon(nombre, promo_id):
            return False, "Cliente ya tiene un cupón de esta promoción", None

        codigo = _siguiente_codigo(db, promo_id)
        db.cupones.insert_one({
            "codigo": codigo,
            "cliente": nombre,
            "cliente_key": clave,
            "promo_id": promo_id,
            "promocion": promo["nombre"],
            "departamento": promo["departamento"],
            "fecha_obtenido": datetime.now(),
        })
    except DuplicateKeyError:
        return False, "Cliente ya tiene un cupón de esta promoción", None
    except PyMongoError as e:
        return False, f"Error de MongoDB al registrar el cupón: {e}", None

    return True, f"Cupón obtenido con éxito. Código: {codigo}", codigo


# Consulta por departamento
# --------------------------------------------------------------------------
def cupones_por_departamento():
    db = _get_db()
    agregado = db.cupones.aggregate([
        {"$group": {
            "_id": "$departamento",
            "total_cupones": {"$sum": 1},
            "clientes": {"$addToSet": "$cliente_key"},
        }},
        {"$project": {
            "_id": 0,
            "departamento": "$_id",
            "total_cupones": 1,
            "clientes_distintos": {"$size": "$clientes"},
        }},
    ])
    resultado = {r["departamento"]: r for r in agregado}

    for dep in db.promociones.distinct("departamento"):
        resultado.setdefault(
            dep, {"departamento": dep, "total_cupones": 0, "clientes_distintos": 0}
        )
    return sorted(resultado.values(), key=lambda r: r["departamento"])