"""Pruebas del flujo de la API.

Usan el Redis REAL en localhost:6379 (el de redis_service) y un doble en memoria de
mongo_service que respeta el contrato, incluida la unicidad cliente+promoción.
Cuando exista el mongo_service real de Denzel, estas pruebas siguen sirviendo para el
contrato: basta con quitar el doble de aquí.
"""
import os

os.environ["REDIS_DB"] = "15"

import sys
import types

import pytest
from pymongo.errors import DuplicateKeyError


def _crear_mongo_doble():
    m = types.ModuleType("mongo_service")
    m.catalogo, m.cupones, m.contador = [], [], [0]

    def cargar_promociones(lista):
        m.catalogo[:] = list(lista)
        return len(lista)

    def listar_catalogo():
        return list(m.catalogo)

    def cliente_tiene_cupon(cliente, promo_id):
        return any(c["cliente"] == cliente and c["promo_id"] == promo_id for c in m.cupones)

    def registrar_cupon(cliente, promo_id, promocion, departamento):
        if cliente_tiene_cupon(cliente, promo_id):
            raise DuplicateKeyError("duplicado")
        m.contador[0] += 1
        iniciales = "".join(p[0] for p in promocion.split()).upper()
        cupon = {"codigo": f"{iniciales}-{m.contador[0]:04d}", "cliente": cliente,
                 "promo_id": promo_id, "promocion": promocion, "departamento": departamento}
        m.cupones.append(cupon)
        return cupon

    def consultar_por_departamento():
        filas = {}
        for c in m.cupones:
            f = filas.setdefault(c["departamento"], {"departamento": c["departamento"],
                                                     "total_cupones": 0, "clientes": set()})
            f["total_cupones"] += 1
            f["clientes"].add(c["cliente"])
        return [{"departamento": d, "total_cupones": f["total_cupones"],
                 "clientes_distintos": len(f["clientes"])} for d, f in filas.items()]

    for fn in (cargar_promociones, listar_catalogo, cliente_tiene_cupon, registrar_cupon,
               consultar_por_departamento):
        setattr(m, fn.__name__, fn)
    return m


@pytest.fixture
def mongo():
    doble = _crear_mongo_doble()
    sys.modules["mongo_service"] = doble
    for nombre in ("cupones_service", "rutas", "app"):
        sys.modules.pop(nombre, None)
    return doble


@pytest.fixture
def redis_limpio(mongo):
    import redis_service
    redis_service.r.flushdb()
    yield redis_service
    redis_service.r.flushdb()


@pytest.fixture
def cliente_http(redis_limpio):
    import app as app_modulo
    app_modulo.app.config["TESTING"] = True
    return app_modulo.app.test_client()
