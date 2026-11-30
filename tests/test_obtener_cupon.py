import threading
import time

from pymongo.errors import ServerSelectionTimeoutError
from redis.exceptions import ConnectionError as RedisConnectionError

from conftest import cargar_catalogo

PROMO = ("p1", "Zapatos Deportivos", "Ropa")


def activar(redis_service, mongo, cupones=3, minutos=1):
    cargar_catalogo(mongo, [{"id": PROMO[0], "nombre": PROMO[1], "departamento": PROMO[2]}])
    assert redis_service.activar_promocion(*PROMO, cupones, minutos)[0]


def cupones_redis(redis_service):
    return redis_service.r.hget("promo:p1", "cupones")


def test_flujo_exitoso(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    ok, msg, datos = cs.obtener_cupon("Ana", "p1")
    assert ok and datos["codigo"] == "p1-0001" and datos["restantes"] == 2
    assert cupones_redis(redis_limpio) == "2"
    doc = mongo._db.cupones.find_one({"codigo": "p1-0001"})
    assert doc["cliente"] == "Ana" and doc["departamento"] == "Ropa" and doc["promocion"] == "Zapatos Deportivos"
    assert doc["fecha_obtenido"] is not None


def test_nombre_vacio(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo)
    assert cs.obtener_cupon("   ", "p1")[:2] == (False, cs.MSG_NOMBRE_VACIO)


def test_promocion_vencida_o_inexistente(redis_limpio):
    import cupones_service as cs
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_VENCIDA)


def test_ttl_hace_vencer(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo)
    redis_limpio.r.pexpire("promo:p1", 1)
    time.sleep(0.05)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_VENCIDA)


def test_sin_cupones(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=1)
    assert cs.obtener_cupon("Ana", "p1")[0]
    assert cs.obtener_cupon("Juan", "p1")[:2] == (False, cs.MSG_SIN_CUPONES)


def test_cliente_repetido_no_gasta_cupon(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    cs.obtener_cupon("Ana", "p1")
    assert cs.obtener_cupon("  ANA ", "p1")[:2] == (False, cs.MSG_REPETIDO)
    assert cupones_redis(redis_limpio) == "2"


def test_doble_clic_dispara_indice_unico_y_devuelve_cupon(redis_limpio, mongo, monkeypatch):
    """Las dos comprobaciones previas no ven el cupón (la otra petición aún no lo guardaba):
    el índice único de Denzel rechaza el insert y el cupón vuelve a Redis."""
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    assert cs.obtener_cupon("Ana", "p1")[0]          # la "otra" petición ya lo guardó
    real, llamadas = mongo.cliente_tiene_cupon, [0]
    def ciego_dos_veces(*a):
        llamadas[0] += 1
        return False if llamadas[0] <= 2 else real(*a)
    monkeypatch.setattr(mongo, "cliente_tiene_cupon", ciego_dos_veces)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_REPETIDO)
    assert cupones_redis(redis_limpio) == "2"
    assert mongo._db.cupones.count_documents({}) == 1


def test_duplicado_de_codigo_no_dice_cliente_repetido(redis_limpio, mongo):
    """Si choca el índice del código (no el de cliente+promoción) es un fallo, no 'cliente repetido'."""
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    mongo._db.cupones.insert_one({"codigo": "p1-0001", "cliente_key": "otro", "promo_id": "zz"})
    assert cs.obtener_cupon("Beto", "p1")[:2] == (False, cs.MSG_FALLO)
    assert cupones_redis(redis_limpio) == "3"


def test_si_falla_mongo_se_devuelve_el_cupon(redis_limpio, mongo, monkeypatch):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    monkeypatch.setattr(mongo, "registrar_cupon",
                        lambda *a: (False, "Error de MongoDB al registrar el cupón: caído", None))
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_FALLO)
    assert cupones_redis(redis_limpio) == "3"


def test_escritura_ambigua_no_devuelve_cupon(redis_limpio, mongo, monkeypatch):
    """MongoDB guardó el cupón pero reportó error: no se devuelve, o sobraría un cupón."""
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    real = mongo.registrar_cupon
    def guarda_y_reporta_error(*a):
        real(*a)
        return False, "Error de MongoDB al registrar el cupón: timeout", None
    monkeypatch.setattr(mongo, "registrar_cupon", guarda_y_reporta_error)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_FALLO)
    assert cupones_redis(redis_limpio) == "2"
    assert mongo._db.cupones.count_documents({}) == 1


def test_devolver_falla_no_da_error_tecnico(redis_limpio, mongo, monkeypatch):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    monkeypatch.setattr(mongo, "registrar_cupon", lambda *a: (False, "Error de MongoDB", None))
    def redis_cae(pid): raise RedisConnectionError("caído")
    monkeypatch.setattr(redis_limpio, "devolver_cupon", redis_cae)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_FALLO)


def test_promocion_borrada_del_catalogo(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    mongo._db.promociones.delete_many({})
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_NO_EN_CATALOGO)
    assert cupones_redis(redis_limpio) == "3"


def test_nunca_se_entregan_mas_cupones_que_los_activados(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=3)
    resultados = [cs.obtener_cupon(f"Cliente{i}", "p1")[0] for i in range(10)]
    assert resultados.count(True) == 3
    assert mongo._db.cupones.count_documents({}) == 3


def test_concurrencia_por_el_ultimo_cupon(redis_limpio, mongo):
    """20 clientes a la vez por 5 cupones: Redis (script atómico) entrega exactamente 5."""
    import cupones_service as cs
    activar(redis_limpio, mongo, cupones=5)
    ganadores, lock = [], threading.Lock()
    def pedir(i):
        if cs.obtener_cupon(f"Cliente {i}", "p1")[0]:
            with lock:
                ganadores.append(i)
    hilos = [threading.Thread(target=pedir, args=(i,)) for i in range(20)]
    [h.start() for h in hilos]; [h.join() for h in hilos]
    assert len(ganadores) == 5
    assert cupones_redis(redis_limpio) == "0"
    assert mongo._db.cupones.count_documents({}) == 5
