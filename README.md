# Cupones — Tienda por departamentos (TI4601)

Aplicación web (Flask) de una tienda por departamentos que reparte cupones de promociones
por tiempo limitado.

- **MongoDB** guarda el catálogo de promociones y los cupones que obtienen los clientes.
- **Redis** guarda las promociones activas, cada una con su cantidad de cupones y un TTL
  (cuando el TTL vence, la promoción deja de estar activa).

## Integrantes y responsabilidades

| Integrante  | Responsabilidad                                              |
|-------------|--------------------------------------------------------------|
| Juan Andrés | Capa Redis (`redis_service.py`) e interfaz (`templates/`)    |
| Denzel      | Capa MongoDB (`mongo_service.py`)                            |
| Frank       | API: rutas (`rutas.py`) y orquestación de «Obtener cupón» (`cupones_service.py`) |

## Requisitos

- Python 3.11
- MongoDB en `localhost:27017`
- Redis (o Memurai en Windows) en `localhost:6379`

## Instalación y ejecución (PowerShell)

```powershell
pip install -r requirements.txt
python app.py
```

Luego abrir <http://127.0.0.1:5000>.

## Pruebas

```powershell
python -m pytest -q
```

Las pruebas usan el servidor Redis real en la **base 15** (la aplicación usa la base 0, así que
sus datos no se tocan) y una base MongoDB **en memoria** (mongomock). Redis debe estar encendido.

## Variables de entorno

| Variable    | Valor por defecto           | Uso                          |
|-------------|-----------------------------|------------------------------|
| `MONGO_URI` | `mongodb://localhost:27017` | Conexión a MongoDB           |
| `MONGO_DB`  | `tienda_cupones`            | Nombre de la base de MongoDB |
| `REDIS_DB`  | `0`                         | Número de base de Redis      |

Ejemplo: `$env:MONGO_DB = "otra_base"; python app.py`

## Estructura

```
app.py                     Arranque de Flask; «/» redirige a Promociones activas
rutas.py                   Rutas de F1–F5 y mensajes cuando MongoDB o Redis no responden
cupones_service.py         Orquestación de «Obtener cupón» (F4)
cargar_service.py          Lectura y normalización del JSON de promociones (F1)
mongo_service.py           Capa MongoDB: catálogo, cupones, códigos y consulta por departamento
redis_service.py           Capa Redis: promociones activas con TTL y descuento atómico de cupones
promociones.json           Archivo de promociones de ejemplo
promociones_alterno.json   Segundo archivo de ejemplo, con otros datos y atributos
templates/                 Pantallas HTML (base, cargar, activar, activas, obtener_cupon, consultar)
tests/                     Pruebas con pytest (conftest, rutas y carga, obtener cupón)
docs/                      Borrador de la documentación para el PDF
requirements.txt           Dependencias de Python
pytest.ini                 Configuración de pytest
```

## Funcionalidades

- **F1 · Carga inicial:** sube un JSON de promociones al catálogo de MongoDB (acepta nombres de campo alternativos y conserva los atributos propios de cada departamento).
- **F2 · Activar promoción:** pasa una promoción del catálogo a Redis con una cantidad de cupones (máx. 100 000) y una duración en minutos (máx. 1440) como TTL.
- **F3 · Promociones activas:** lista las promociones vigentes en Redis con sus cupones disponibles y el tiempo restante.
- **F4 · Obtener cupón:** descuenta un cupón en Redis de forma atómica y lo registra en MongoDB; cada cliente obtiene como máximo un cupón por promoción.
- **F5 · Consulta por departamento:** muestra, por departamento, el total de cupones obtenidos y la cantidad de clientes distintos.

### Formato del código de cupón

`<id_promoción>-NNNN`, donde `NNNN` es un consecutivo de 4 dígitos **por promoción**
(por ejemplo `P001-0001`, `P001-0002`, …). El contador se guarda en MongoDB.
