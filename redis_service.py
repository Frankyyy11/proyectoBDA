import os

import redis

# La base se puede cambiar con la variable REDIS_DB (las pruebas usan la 15, la app usa la 0)
r = redis.Redis(host="localhost", port=6379,
                db=int(os.environ.get("REDIS_DB", "0")), decode_responses=True)


def clave_promo(promo_id):
    return f"promo:{promo_id}"


_ACTIVAR = """
if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
redis.call('HSET', KEYS[1], 'nombre', ARGV[1], 'departamento', ARGV[2], 'cupones', ARGV[3])
local ok = redis.pcall('EXPIRE', KEYS[1], ARGV[4])
if type(ok) == 'table' then
  redis.call('DEL', KEYS[1])
  return -1
end
return 1
"""

_script_activar = r.register_script(_ACTIVAR)


def activar_promocion(promo_id, nombre, departamento, cupones, minutos):
    """Devuelve (ok, mensaje). Crea la promoción en Redis con TTL, de forma atómica."""
    if cupones <= 0:
        return False, "La cantidad de cupones debe ser mayor a 0"
    if minutos <= 0:
        return False, "La duración debe ser mayor a 0 minutos"

    res = _script_activar(
        keys=[clave_promo(promo_id)],
        args=[nombre, departamento, cupones, minutos * 60],
    )
    if res == 0:
        return False, "La promoción ya se encuentra activa"
    if res == -1:
        return False, "La duración indicada no es válida"
    return True, "Promoción activada correctamente"


def listar_activas():
    """Devuelve las promociones vigentes: con TTL activo y cupones disponibles."""
    activas = []
    for clave in r.scan_iter(match="promo:*"):
        datos = r.hgetall(clave)
        segundos = r.ttl(clave)
        if not datos or segundos < 0:
            continue  # venció justo mientras se leía
        cupones = int(datos["cupones"])
        if cupones <= 0:
            continue  # agotada: ya no está disponible
        activas.append({
            "id": clave.split(":", 1)[1],
            "nombre": datos["nombre"],
            "departamento": datos["departamento"],
            "cupones": cupones,
            "segundos_restantes": segundos,
            "minutos_restantes": max(1, round(segundos / 60)),
        })
    return activas


_DESCONTAR = """
if redis.call('EXISTS', KEYS[1]) == 0 then return -1 end
local c = tonumber(redis.call('HGET', KEYS[1], 'cupones'))
if c <= 0 then return -2 end
return redis.call('HINCRBY', KEYS[1], 'cupones', -1)
"""

_DEVOLVER = """
if redis.call('EXISTS', KEYS[1]) == 0 then return -1 end
return redis.call('HINCRBY', KEYS[1], 'cupones', 1)
"""

_script_descontar = r.register_script(_DESCONTAR)
_script_devolver = r.register_script(_DEVOLVER)


def descontar_cupon(promo_id):
    """Devuelve (ok, mensaje, cupones_restantes)."""
    res = _script_descontar(keys=[clave_promo(promo_id)])
    if res == -1:
        return False, "La promoción ya venció o no está activa", None
    if res == -2:
        return False, "La promoción no tiene cupones disponibles", None
    return True, "Cupón descontado", res


def devolver_cupon(promo_id):
    """Devuelve (ok, mensaje). Solo suma si la promoción sigue activa."""
    res = _script_devolver(keys=[clave_promo(promo_id)])
    if res == -1:
        return False, "La promoción ya venció, no se devolvió el cupón"
    return True, "Cupón devuelto"
