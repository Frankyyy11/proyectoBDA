import io
import json
import re

import pytest
from pymongo.errors import ServerSelectionTimeoutError
from redis.exceptions import ConnectionError as RedisConnectionError

from conftest import cargar_catalogo

CATALOGO = [
    {"id": 1, "nombre": "Zapatos Deportivos", "departamento": "Ropa", "descuento": "20%", "temporada": "verano"},
    {"id": 2, "nombre": "Audifonos", "departamento": "Electronicos", "descuento": "2 x 1", "marca": "X", "garantia_meses": 12},
]


def subir(http, contenido, nombre="promociones.json", reemplazar=False):
    datos = {"archivo": (io.BytesIO(contenido), nombre)}
    if reemplazar:
        datos["reemplazar"] = "1"
    return http.post("/cargar", data=datos, content_type="multipart/form-data", follow_redirects=True)


def mensajes(respuesta):
    return re.findall(r'class="msg (\w+)">(.*?)</div>', respuesta.get_data(as_text=True))


def test_normalizar_acepta_lista_o_dict_y_conserva_atributos():
    import cargar_service as cs
    a = cs.normalizar_promociones(json.dumps(CATALOGO))
    b = cs.normalizar_promociones(json.dumps({"promociones": CATALOGO}))
    assert a == b and a[1]["garantia_meses"] == 12 and a[0]["id"] == "1"


@pytest.mark.parametrize("contenido,msg", [
    (b"no es json", "no es un JSON válido"),
    (b"[]", "no contiene promociones"),
    (b'[{"id": 1, "nombre": "x"}]', "departamento"),
    (b'[{"id": 1, "nombre": "x", "departamento": "d"}, {"id": 1, "nombre": "y", "departamento": "d"}]', "repetido"),
])
def test_normalizar_rechaza_archivos_malos(contenido, msg):
    import cargar_service as cs
    with pytest.raises(ValueError, match=msg):
        cs.normalizar_promociones(contenido)


def test_f1_carga_desde_la_web(cliente_http, mongo):
    r = subir(cliente_http, json.dumps(CATALOGO).encode())
    assert ("ok", "Se cargaron 2 promociones (2 nuevas, 0 actualizadas).") in mensajes(r)
    assert mongo._db.promociones.count_documents({}) == 2
    assert mongo._db.promociones.find_one({"id": "2"})["garantia_meses"] == 12


@pytest.mark.parametrize("archivo", ["promociones.json", "promociones_alterno.json"])
def test_f1_archivos_del_repo(cliente_http, mongo, archivo):
    with open(archivo, "rb") as f:
        contenido = f.read()
    r = subir(cliente_http, contenido, reemplazar=True)
    assert mensajes(r)[0][0] == "ok"
    assert mongo._db.promociones.count_documents({}) == len(json.loads(contenido))


def test_f1_reemplazar_catalogo(cliente_http, mongo):
    subir(cliente_http, json.dumps(CATALOGO).encode())
    otro = [{"id": "Z1", "nombre": "Otra", "departamento": "Hogar", "descuento": "5%"}]
    subir(cliente_http, json.dumps(otro).encode(), reemplazar=True)
    assert [p["id"] for p in mongo.listar_catalogo()] == ["Z1"]


def test_f1_archivo_invalido_muestra_mensaje(cliente_http):
    assert "no es un JSON válido" in subir(cliente_http, b"xx").get_data(as_text=True)


def test_f1_sin_descuento_lo_rechaza_mongo_service(cliente_http, mongo):
    r = subir(cliente_http, b'[{"id": 1, "nombre": "x", "departamento": "d"}]')
    assert mensajes(r)[0][0] == "error" and "descuento" in mensajes(r)[0][1]
    assert mongo._db.promociones.count_documents({}) == 0


@pytest.mark.parametrize("extra", [
    {"enorme": 10**30},                  # BSON solo acepta enteros de 8 bytes
    {"anidado": [{"enorme": -10**30}]},
    {"a\u0000b": 1},                     # clave con byte NUL
    {"$x": 1},                           # clave con $ (pymongo la rechaza en replace_one)
    {"meta": {"$mal": 1}},
])
def test_f1_valor_que_mongo_no_guarda_no_toca_el_catalogo(cliente_http, mongo, extra):
    """Con «reemplazar», mongo_service borra el catálogo antes de insertar: si una promoción
    falla a mitad de camino, el catálogo queda a medias. Se debe rechazar antes de borrar."""
    subir(cliente_http, json.dumps(CATALOGO).encode())
    malo = [{"id": "G1", "nombre": "a", "departamento": "Ropa", "descuento": "5%"},
            {**extra, "id": "G2", "nombre": "b", "departamento": "Ropa", "descuento": "5%"}]
    r = subir(cliente_http, json.dumps(malo).encode(), reemplazar=True)
    assert mensajes(r)[0] == ("error", "La promoción #2 tiene valores que MongoDB no puede guardar")
    assert sorted(p["id"] for p in mongo.listar_catalogo()) == ["1", "2"]


def test_f1_id_alternativo_con_guion_bajo(cliente_http, mongo):
    """«_id» se acepta como nombre del identificador, pero no se envía como _id de MongoDB
    (dos promociones con el mismo _id y distinto id chocarían a mitad de la carga)."""
    subir(cliente_http, json.dumps(CATALOGO).encode())
    datos = [{"_id": 7, "id": "A", "nombre": "x", "departamento": "Hogar", "descuento": "5%"},
             {"_id": 7, "id": "B", "nombre": "y", "departamento": "Hogar", "descuento": "5%"}]
    assert mensajes(subir(cliente_http, json.dumps(datos).encode(), reemplazar=True))[0][0] == "ok"
    assert [p["id"] for p in mongo.listar_catalogo()] == ["A", "B"]


def test_f2_activar_y_rechazar_repetida(cliente_http, mongo, redis_limpio):
    cargar_catalogo(mongo, [{"id": "1", "nombre": "Zapatos", "departamento": "Ropa"}])
    datos = {"promo_id": "1", "cupones": "5", "minutos": "30"}
    assert "activada correctamente" in cliente_http.post("/activar", data=datos, follow_redirects=True).get_data(as_text=True)
    assert 1700 < redis_limpio.r.ttl("promo:1") <= 1800
    assert "ya se encuentra activa" in cliente_http.post("/activar", data=datos, follow_redirects=True).get_data(as_text=True)


@pytest.mark.parametrize("cupones,minutos,texto", [
    ("abc", "5", "números enteros"),
    ("5", "1.5", "números enteros"),
    ("0", "5", "mayor a 0"),
    ("5", "-3", "mayor a 0"),
    ("5", "99999999999999999", "no puede ser mayor a 1440"),
    (str(10**20), "5", "no puede ser mayor a 100000"),
])
def test_f2_entradas_invalidas_no_dejan_clave(cliente_http, mongo, redis_limpio, cupones, minutos, texto):
    cargar_catalogo(mongo, [{"id": "1", "nombre": "Zapatos", "departamento": "Ropa"}])
    r = cliente_http.post("/activar", data={"promo_id": "1", "cupones": cupones, "minutos": minutos}, follow_redirects=True)
    assert r.status_code == 200 and texto in r.get_data(as_text=True)
    assert not redis_limpio.r.exists("promo:1")


def test_f4_y_f5_de_punta_a_punta(cliente_http, mongo, redis_limpio):
    cargar_catalogo(mongo, [
        {"id": "a", "nombre": "Audifonos", "departamento": "Electronicos"},
        {"id": "t", "nombre": "Televisores", "departamento": "Electronicos"},
        {"id": "s", "nombre": "Sabanas", "departamento": "Hogar"},
    ])
    for pid in ("a", "t"):
        cliente_http.post("/activar", data={"promo_id": pid, "cupones": "5", "minutos": "10"})
    for cliente, pid in (("Ana", "a"), ("Ana", "t"), ("Juan", "t")):
        cliente_http.post("/obtener-cupon", data={"cliente": cliente, "promo_id": pid})
    html = cliente_http.get("/consultar").get_data(as_text=True)
    filas = re.findall(r"<td>(.*?)</td>\s*<td>(\d+)</td>\s*<td>(\d+)</td>", html)
    assert ("Electronicos", "3", "2") in filas   # ejemplo del enunciado
    assert ("Hogar", "0", "0") in filas
    r = cliente_http.post("/obtener-cupon", data={"cliente": "ana", "promo_id": "a"})
    assert "Cliente ya tiene un cupón de esta promoción" in r.get_data(as_text=True)


def test_mongo_caido_muestra_mensaje(cliente_http, mongo, monkeypatch):
    def caido(*a, **k): raise ServerSelectionTimeoutError("caído")
    monkeypatch.setattr(mongo, "_get_db", caido)
    for ruta in ("/activar", "/consultar"):
        r = cliente_http.get(ruta)
        assert r.status_code == 503 and "No hay conexión con MongoDB" in r.get_data(as_text=True)


def test_redis_caido_muestra_mensaje(cliente_http, redis_limpio, monkeypatch):
    def caido(*a, **k): raise RedisConnectionError("caído")
    monkeypatch.setattr(redis_limpio, "listar_activas", caido)
    r = cliente_http.get("/activas")
    assert r.status_code == 503 and "No hay conexión con Redis" in r.get_data(as_text=True)
