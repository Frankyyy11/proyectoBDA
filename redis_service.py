import redis

r = redis.Redis(host="localhost", port=6379, decode_responses=True)


def clave_promo(promo_id):
    return f"promo:{promo_id}"


def activar_promocion(promo_id, nombre, departamento, cupones, minutos):
    """Devuelve (ok, mensaje). Crea la promoción en Redis con TTL."""
    if cupones <= 0:
        return False, "La cantidad de cupones debe ser mayor a 0"
    if minutos <= 0:
        return False, "La duración debe ser mayor a 0 minutos"

    clave = clave_promo(promo_id)
    if r.exists(clave):
        return False, "La promoción ya se encuentra activa"

    pipe = r.pipeline()
    pipe.hset(clave, mapping={
        "nombre": nombre,
        "departamento": departamento,
        "cupones": cupones,
    })
    pipe.expire(clave, minutos * 60)
    pipe.execute()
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