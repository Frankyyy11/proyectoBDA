import pytest
from pymongo.errors import PyMongoError

PROMO = ("p1", "Zapatos Deportivos", "Ropa")


def activar(redis_service, cupones=3, minutos=1):
    assert redis_service.activar_promocion(*PROMO, cupones, minutos)[0]


def test_flujo_exitoso(redis_limpio, mongo):
    import cupones_service as cs
    activar(redis_limpio, cupones=3)
    ok, msg, datos = cs.obtener_cupon("Ana", "p1")
    assert ok and datos["codigo"] == "ZD-0001" and datos["restantes"] == 2
    assert redis_limpio.r.hget("promo:p1", "cupones") == "2"
    assert mongo.cupones[0]["departamento"] == "Ropa"


def test_nombre_vacio(redis_limpio):
    import cupones_service as cs
    activar(redis_limpio)
    assert cs.obtener_cupon("   ", "p1")[:2] == (False, cs.MSG_NOMBRE_VACIO)


def test_promocion_vencida_o_inexistente(redis_limpio):
    import cupones_service as cs
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_VENCIDA)


def test_ttl_hace_vencer(redis_limpio):
    import cupones_service as cs
    activar(redis_limpio)
    redis_limpio.r.pexpire("promo:p1", 1)
    import time; time.sleep(0.05)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_VENCIDA)


def test_sin_cupones(redis_limpio):
    import cupones_service as cs
    activar(redis_limpio, cupones=1)
    assert cs.obtener_cupon("Ana", "p1")[0]
    assert cs.obtener_cupon("Juan", "p1")[:2] == (False, cs.MSG_SIN_CUPONES)


def test_cliente_repetido_no_gasta_cupon(redis_limpio):
    import cupones_service as cs
    activar(redis_limpio, cupones=3)
    cs.obtener_cupon("Ana", "p1")
    assert cs.obtener_cupon("  ANA ", "p1")[:2] == (False, cs.MSG_REPETIDO)
    assert redis_limpio.r.hget("promo:p1", "cupones") == "2"


def test_doble_clic_dispara_indice_unico_y_devuelve_cupon(redis_limpio, mongo, monkeypatch):
    import cupones_service as cs
    activar(redis_limpio, cupones=3)
    mongo.registrar_cupon("Ana", "p1", "Zapatos Deportivos", "Ropa")
    monkeypatch.setattr(mongo, "cliente_tiene_cupon", lambda *a: False)  # la otra petición pasó el paso 3
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_REPETIDO)
    assert redis_limpio.r.hget("promo:p1", "cupones") == "3"


def test_si_falla_mongo_se_devuelve_el_cupon(redis_limpio, mongo, monkeypatch):
    import cupones_service as cs
    activar(redis_limpio, cupones=3)
    def falla(*a): raise PyMongoError("caído")
    monkeypatch.setattr(mongo, "registrar_cupon", falla)
    assert cs.obtener_cupon("Ana", "p1")[:2] == (False, cs.MSG_FALLO)
    assert redis_limpio.r.hget("promo:p1", "cupones") == "3"


def test_nunca_se_entregan_mas_cupones_que_los_activados(redis_limpio):
    import cupones_service as cs
    activar(redis_limpio, cupones=3)
    resultados = [cs.obtener_cupon(f"Cliente{i}", "p1")[0] for i in range(10)]
    assert resultados.count(True) == 3


def test_concurrencia_por_el_ultimo_cupon(redis_limpio):
    """20 clientes a la vez por 5 cupones: Redis (script atómico) entrega exactamente 5."""
    import threading
    import cupones_service as cs
    activar(redis_limpio, cupones=5)
    ganadores = []
    def pedir(i):
        if cs.obtener_cupon(f"Cliente {i}", "p1")[0]:
            ganadores.append(i)
    hilos = [threading.Thread(target=pedir, args=(i,)) for i in range(20)]
    [h.start() for h in hilos]; [h.join() for h in hilos]
    assert len(ganadores) == 5
    assert redis_limpio.r.hget("promo:p1", "cupones") == "0"
