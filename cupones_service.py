"""Orquestación de «Obtener cupón» (F4). Diseño aprobado en el issue #2.

Orden de pasos:
  1. validar nombre del cliente        4. descontar 1 cupón en Redis (atómico)
  2. promoción activa en Redis         5. registrar el cupón en MongoDB
  3. cliente sin cupón de esa promo    6. devolver código y cupones restantes
Si el paso 5 falla, se devuelve el cupón a Redis.

Contrato que debe cumplir mongo_service (capa de Denzel):
  cliente_tiene_cupon(cliente, promo_id) -> bool
  registrar_cupon(cliente, promo_id, promocion, departamento) -> dict con "codigo"
      (lanza pymongo.errors.DuplicateKeyError si el índice único cliente+promoción lo rechaza)
"""
from pymongo.errors import DuplicateKeyError

import mongo_service
import redis_service

MSG_NOMBRE_VACIO = "Debe ingresar el nombre del cliente"
MSG_VENCIDA = "La promoción ya venció o no está activa"
MSG_SIN_CUPONES = "La promoción no tiene cupones disponibles"
MSG_REPETIDO = "Cliente ya tiene un cupón de esta promoción"
MSG_FALLO = "No se pudo registrar el cupón. Intente de nuevo"


def normalizar_cliente(nombre):
    """'  ana  perez ' y 'ANA PEREZ' -> 'Ana Perez' (así 'Ana' y 'ana' son el mismo cliente)."""
    return " ".join((nombre or "").split()).title()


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
        cupon = mongo_service.registrar_cupon(
            cliente, promo_id, promo["nombre"], promo["departamento"]
        )
    except DuplicateKeyError:  # doble clic: dos peticiones pasaron el paso 3
        redis_service.devolver_cupon(promo_id)
        return False, MSG_REPETIDO, None
    except Exception:
        redis_service.devolver_cupon(promo_id)
        return False, MSG_FALLO, None

    return True, "Cupón obtenido correctamente", {
        "codigo": cupon["codigo"], "restantes": restantes, "cliente": cliente,
    }
