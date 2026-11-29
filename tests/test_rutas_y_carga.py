import io
import json

import pytest

CATALOGO = [
    {"id": 1, "nombre": "Zapatos Deportivos", "departamento": "Ropa", "descuento": "20%", "temporada": "verano"},
    {"id": 2, "nombre": "Audifonos", "departamento": "Electronicos", "descuento": "2 x 1", "marca": "X", "garantia_meses": 12},
]


def subir(http, contenido, nombre="promociones.json"):
    return http.post("/cargar", data={"archivo": (io.BytesIO(contenido), nombre)},
                     content_type="multipart/form-data", follow_redirects=True)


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
    assert "Se cargaron 2 promociones" in r.get_data(as_text=True) and len(mongo.catalogo) == 2


def test_f1_archivo_invalido_muestra_mensaje(cliente_http):
    assert "no es un JSON válido" in subir(cliente_http, b"xx").get_data(as_text=True)


def test_f2_activar_y_rechazar_repetida(cliente_http, mongo, redis_limpio):
    mongo.cargar_promociones([{"id": "1", "nombre": "Zapatos", "departamento": "Ropa"}])
    datos = {"promo_id": "1", "cupones": "5", "minutos": "30"}
    assert "activada correctamente" in cliente_http.post("/activar", data=datos, follow_redirects=True).get_data(as_text=True)
    ttl = redis_limpio.r.ttl("promo:1")
    assert 1700 < ttl <= 1800
    assert "ya se encuentra activa" in cliente_http.post("/activar", data=datos, follow_redirects=True).get_data(as_text=True)


def test_f2_entradas_invalidas(cliente_http, mongo):
    mongo.cargar_promociones([{"id": "1", "nombre": "Zapatos", "departamento": "Ropa"}])
    r = cliente_http.post("/activar", data={"promo_id": "1", "cupones": "abc", "minutos": "5"}, follow_redirects=True)
    assert "deben ser números" in r.get_data(as_text=True)
    r = cliente_http.post("/activar", data={"promo_id": "1", "cupones": "0", "minutos": "5"}, follow_redirects=True)
    assert "mayor a 0" in r.get_data(as_text=True)


def test_f4_y_f5_de_punta_a_punta(cliente_http, mongo, redis_limpio):
    mongo.cargar_promociones([
        {"id": "a", "nombre": "Audifonos", "departamento": "Electronicos"},
        {"id": "t", "nombre": "Televisores", "departamento": "Electronicos"},
    ])
    for pid in ("a", "t"):
        cliente_http.post("/activar", data={"promo_id": pid, "cupones": "5", "minutos": "10"})
    for cliente, pid in (("Ana", "a"), ("Ana", "t"), ("Juan", "t")):
        cliente_http.post("/obtener-cupon", data={"cliente": cliente, "promo_id": pid})
    html = cliente_http.get("/consultar").get_data(as_text=True)
    assert "Electronicos" in html and "<td>3</td>" in html and "<td>2</td>" in html  # ejemplo del enunciado
    r = cliente_http.post("/obtener-cupon", data={"cliente": "ana", "promo_id": "a"})
    assert "Cliente ya tiene un cupón de esta promoción" in r.get_data(as_text=True)
