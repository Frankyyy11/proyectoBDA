"""Pruebas del flujo de la API.

- MongoDB: se usa el mongo_service REAL de Denzel, conectado a una base en memoria
  (mongomock) con los mismos índices únicos. No reemplaza una prueba con MongoDB real.
- Redis: servidor REAL en localhost:6379, pero en la base 15 para no borrar
  los datos de la aplicación (que usa la base 0). redis_service lee REDIS_DB al
  importarse, así que la variable se fija ANTES de importarlo; así también
  _script_activar, _script_descontar y _script_devolver usan la base 15.
"""
import os

DB_PRUEBAS = 15
os.environ["REDIS_DB"] = str(DB_PRUEBAS)

import mongomock  # noqa: E402
import pytest  # noqa: E402

import mongo_service  # noqa: E402
import redis_service  # noqa: E402


@pytest.fixture
def mongo():
    mongo_service._db = mongomock.MongoClient()["tienda_cupones_pruebas"]
    mongo_service._crear_indices(mongo_service._db)
    yield mongo_service
    mongo_service._db = None


@pytest.fixture
def redis_limpio(mongo):
    r = redis_service.r
    # salvaguarda: nunca vaciar la base de la aplicación
    assert r.connection_pool.connection_kwargs["db"] == DB_PRUEBAS, "redis_service no usa la base 15"
    r.flushdb()
    yield redis_service
    r.flushdb()


@pytest.fixture
def cliente_http(redis_limpio):
    import app as app_modulo
    app_modulo.app.config["TESTING"] = True
    return app_modulo.app.test_client()


def cargar_catalogo(mongo, promos):
    """Carga promociones con la función real de Denzel (exige id, nombre, departamento, descuento)."""
    ok, msg, _ = mongo.cargar_json([{"descuento": "10%", **p} for p in promos])
    assert ok, msg
