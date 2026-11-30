"""Orquestación de «Obtener cupón» (F4). Diseño aprobado en el issue #2.

Orden de pasos:
  1. validar nombre del cliente        4. descontar 1 cupón en Redis (atómico)
  2. promoción activa en Redis         5. registrar el cupón en MongoDB
  3. cliente sin cupón de esa promo    6. devolver código y cupones restantes
Si el paso 5 falla, se devuelve el cupón a Redis.

Usa la capa de Denzel (mongo_service):
  cliente_tiene_cupon(cliente, promo_id) -> bool
  registrar_cupon(cliente, promo_id) -> (ok, mensaje, codigo)
      Si el índice único cliente+promoción rechaza el insert, devuelve
      (False, "Cliente ya tiene un cupón de esta promoción", None).
"""
import logging

from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

import mongo_service
import redis_service

log = logging.getLogger(__name__)

MSG_NOMBRE_VACIO = "Debe ingresar el nombre del cliente"
MSG_VENCIDA = "La promoción ya venció o no está activa"
MSG_SIN_CUPONES = "La promoción no tiene cupones disponibles"
MSG_REPETIDO = "Cliente ya tiene un cupón de esta promoción"
MSG_FALLO = "No se pudo registrar el cupón. Intente de nuevo"
MSG_NO_EN_CATALOGO = "La promoción no existe en el catálogo."  # mensaje de mongo_service


def normalizar_cliente(nombre):
    """'  ana  perez ' y 'ANA PEREZ' -> 'Ana Perez' (así 'Ana' y 'ana' son el mismo cliente)."""
    return " ".join((nombre or "").split()).title()


def _devolver(promo_id):
    """Compensación: devuelve el cupón a Redis. Si Redis falla, se registra y se sigue."""
    try:
        redis_service.devolver_cupon(promo_id)
    except RedisError:
        log.exception("No se pudo devolver el cupón de %s a Redis", promo_id)


def _quedo_registrado(cliente, promo_id):
    """¿MongoDB guardó el cupón aunque reportó error? Si no se puede consultar, se asume que no."""
    try:
        return mongo_service.cliente_tiene_cupon(cliente, promo_id)
    except PyMongoError:
        return False


def obtener_cupon(cliente, promo_id):
    """Devuelve (ok, mensaje, datos). datos = {"codigo", "restantes", "cliente"} si ok."""
    cliente = normalizar_cliente(cliente)
    if not cliente:
        return False, MSG_NOMBRE_VACIO, None

    promo = redis_service.r.hgetall(redis_service.clave_promo(promo_id))
    if not promo:
        return False, MSG_VENCIDA, None

    if mongo_service.cliente_tiene_cupon(cliente, promo_id):
        return False, MSG_REPETIDO, None

    ok, mensaje, restantes = redis_service.descontar_cupon(promo_id)
    if not ok:
        return False, mensaje, None

    try:
        ok, mensaje, codigo = mongo_service.registrar_cupon(cliente, promo_id)
    except PyMongoError:
        log.exception("Fallo inesperado de MongoDB al registrar el cupón")
        ok, mensaje, codigo = False, None, None

    if ok:
        return True, "Cupón obtenido correctamente", {
            "codigo": codigo, "restantes": restantes, "cliente": cliente,
        }

    if mensaje == MSG_REPETIDO and _quedo_registrado(cliente, promo_id):
        # doble clic: otra petición del mismo cliente ganó la carrera
        _devolver(promo_id)
        return False, MSG_REPETIDO, None
    if mensaje == MSG_NO_EN_CATALOGO:
        _devolver(promo_id)
        return False, mensaje, None
    if _quedo_registrado(cliente, promo_id):
        # MongoDB guardó el cupón pero reportó error: no se devuelve (si no, sobraría un cupón)
        log.error("Escritura ambigua en MongoDB para %s / %s", cliente, promo_id)
        return False, MSG_FALLO, None
    log.error("No se registró el cupón: %s", mensaje)
    _devolver(promo_id)
    return False, MSG_FALLO, None
