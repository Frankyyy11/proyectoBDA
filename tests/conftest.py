"""Pruebas del flujo de la API.

- MongoDB: se usa el mongo_service REAL de Denzel, conectado a una base en memoria
  (mongomock) con los mismos índices únicos. No reemplaza una prueba con MongoDB real.
- Redis: servidor REAL en localhost:6379, pero en la base 15 para no borrar
  los datos de la aplicación (que usa la base 0).
"""
import mongomock
import pytest
import redis

import mongo_service
import redis_service

DB_PRUEBAS = 15


@pytest.fixture
def mongo():
    mongo_service._db = mongomock.MongoClient()["tienda_cupones_pruebas"]
    mongo_service._crear_indices(mongo_service._db)
    yield mongo_service
    mongo_service._db = None


@pytest.fixture
def redis_limpio(mongo):
    original = (redis_service.r, redis_service._script_descontar, redis_service._script_devolver)
    r = redis.Redis(host="localhost", port=6379, db=DB_PRUEBAS, decode_responses=True)
    redis_service.r = r
    redis_service._script_descontar = r.register_script(redis_service._DESCONTAR)
    redis_service._script_devolver = r.register_script(redis_service._DEVOLVER)
    r.flushdb()
    yield redis_service
    r.flushdb()
    redis_service.r, redis_service._script_descontar, redis_service._script_devolver = original


@pytest.fixture
def cliente_http(redis_limpio):
    import app as app_modulo
    app_modulo.app.config["TESTING"] = True
    return app_modulo.app.test_client()


def cargar_catalogo(mongo, promos):
    """Carga promociones con la función real de Denzel (exige id, nombre, departamento, descuento)."""
    ok, msg, _ = mongo.cargar_json([{"descuento": "10%", **p} for p in promos])
    assert ok, msg
