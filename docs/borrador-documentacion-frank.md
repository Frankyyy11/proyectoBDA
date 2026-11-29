# Borrador de documentación — parte de Frank (issues #13 y #16)

> Borrador para pasar al PDF final. Los campos con `____` los completa el equipo: no se inventaron.
> Recordatorio del enunciado: capturas **nítidas y rotuladas**; lo que no esté documentado pierde sus puntos.

## 1. Aspectos generales (issue #13)

### 1.1 Software utilizado
| Componente | Software | Versión |
|---|---|---|
| Aplicación web | Python / Flask | `python --version` → ____ / `pip show flask` → ____ |
| Base de datos principal | MongoDB | ____ (`mongod --version` o imagen Docker) |
| Base de datos de promociones activas | Redis | ____ (`redis-server --version`) |
| Cliente Python de Redis / MongoDB | redis-py / PyMongo | ____ / ____ (`pip show redis pymongo`) |
| Pruebas automáticas | pytest | ____ |
| Control de versiones | Git / GitHub (`Frankyyy11/proyectoBDA`) | — |

### 1.2 Tareas asignadas y porcentaje de cumplimiento
| Integrante | Tareas asignadas | % cumplimiento |
|---|---|---|
| Juan Andrés | Capa Redis: activar promoción con TTL (F2), promociones activas (F3), descuento y devolución atómica de cupones (script Lua); interfaz web; pruebas de F4 | ____ % |
| Denzel | Capa MongoDB: carga inicial (F1), registro de cupón con código único e índice único cliente+promoción, consulta por departamento (F5); portada, tabla de contenidos y armado del PDF; pruebas de F2 y F3 | ____ % |
| Frank | API: rutas y validaciones de F1, F2, F3 y F5; orquestación de «Obtener cupón» (F4) con compensación si falla MongoDB; sección de aspectos generales; pruebas de F1 y F5 | ____ % |

## 2. Pruebas de funcionalidad de Frank (issue #16)

### 2.1 F1 — Carga inicial de los datos
**Qué se prueba:** que desde la web se selecciona `promociones.json` y su contenido queda en MongoDB.

| Paso | Qué hacer | Captura (con título) |
|---|---|---|
| 1 | Mongo **antes**: colección de promociones vacía (`db.<coleccion>.countDocuments()` → 0) | «Colección vacía antes de la carga» |
| 2 | Web → *Cargar datos* → elegir el archivo | «Pantalla de carga con el archivo seleccionado» |
| 3 | Pulsar *Cargar* y ver el mensaje «Se cargaron N promociones…» | «Mensaje de carga exitosa» |
| 4 | Mongo **después**: `countDocuments()` = N y `find()` mostrando atributos propios por departamento | «Colección con los documentos cargados» |

**Caso de rechazo (documentar con su mensaje):** subir un archivo que no es JSON → «El archivo no es un JSON válido»; y enviar sin elegir archivo → «Debe seleccionar un archivo JSON».
**Prueba extra recomendada** (la revisión puede usar otro archivo): cargar un JSON alterno con otros valores, otros atributos y más/menos datos, y ver que funciona sin tocar el código.

### 2.2 F5 — Consulta de cupones por departamento
**Qué se prueba:** total de cupones y clientes distintos por departamento, visto **en la interfaz** (no con consultas a la base).

Preparación, reproduciendo el ejemplo del enunciado (todo desde la web):
1. Activar «audífonos» y «televisores» (departamento Electrónicos) con cupones suficientes.
2. Ana obtiene un cupón de audífonos y otro de televisores; Juan obtiene uno de televisores.
3. Opcional: cupones en otros departamentos para ver varias filas.

| Paso | Qué hacer | Captura (con título) |
|---|---|---|
| 1 | *Consultar cupones* **antes** de obtener cupones (tabla vacía/sin filas) | «Consulta antes de obtener cupones» |
| 2 | Los tres cupones obtenidos (pantalla con el código) | «Cupones obtenidos por Ana y Juan» |
| 3 | *Consultar cupones* **después**: Electrónicos = **3 cupones, 2 clientes distintos** | «Consulta por departamento después de obtener cupones» |

Resultado esperado: un cliente con varios cupones del mismo departamento cuenta **una sola vez** como cliente.

## 3. Nota sobre los nombres de clientes
La aplicación compara el nombre sin distinguir mayúsculas ni espacios sobrantes («Ana», «ana» y « ANA » son el mismo cliente) y lo guarda con formato «Ana». Mencionarlo en el PDF para que la profesora no lo vea como un error.
