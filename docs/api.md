# API de taxis amarillos de Nueva York · marzo de 2025

Esta API publica las respuestas a las tres preguntas de la evidencia 2. Lee la base `iabd_ea2_taxi` de MongoDB Atlas, que es la capa de servicio que se cargó desde Spark. Con ella, cualquiera puede consultar los resultados sin abrir el notebook ni conocer la contraseña de la base.

Las tres colecciones conservan su nombre de la evidencia 2. Las rutas de `congestion` y `velocidad` se llaman `/zonas` y `/dias` para que cada recurso sea un sustantivo en plural.

## 1. Rutas

| Ruta | Pregunta que responde | Colección | Filtro o llave | Índice que la atiende |
|---|---|---|---|---|
| `GET /aeropuertos` | 1. ¿Cuánto cuesta y cuánto dura un taxi desde JFK y LaGuardia hasta cada distrito? | `aeropuertos` | Filtro `aeropuerto` (`JFK Airport` o `LaGuardia Airport`). Ordena del más barato al más caro | solo `_id` (son 16 documentos) |
| `GET /aeropuertos/{trayecto}` | 1. El mismo trayecto con el costo y la duración hora por hora | `aeropuertos` | Llave `trayecto` (`_id`), por ejemplo `JFK Airport > Manhattan` | solo `_id` |
| `GET /zonas` | 2. ¿En qué zonas de recogida se cobra más el cargo de congestión y cuánto suma? | `congestion` | Filtro `distrito`. Ordena por recaudo, de mayor a menor. Paginada con `limit` (máximo 100) y `offset` | `distrito_recaudo` `{distrito: 1, recaudo_cargo_usd: -1}` |
| `GET /zonas/{id_zona}` | 2. Una zona con sus viajes y su recaudo | `congestion` | Llave `id_zona` (`_id`, el `PULocationID` de la TLC) | solo `_id` |
| `GET /dias` | 3. ¿A qué velocidad se mueven los taxis según el día de la semana? | `velocidad` | Sin filtro (son 7 documentos) | solo `_id` |
| `GET /dias/{dia_semana}` | 3. Un día con la velocidad de sus 24 horas | `velocidad` | Llave `dia_semana` (`_id`, 1 = lunes … 7 = domingo) | solo `_id` |
| `GET /salud` | Revisa si la API llega a MongoDB | — | — | — |

`/zonas` es la única lista paginada porque tiene 249 documentos. Las otras dos tienen 16 y 7. El filtro de `/zonas` usa el índice `distrito_recaudo` de la evidencia 2: primero el campo de igualdad (`distrito`) y después el de orden (`recaudo_cargo_usd`), según la regla ESR. En la medición de la sección 8.3 del notebook, este índice bajó los documentos examinados de 249 a 5.

## 2. Códigos de estado

| Código | Cuándo lo responde | Ejemplo |
|---|---|---|
| 200 | La consulta salió bien | `GET /zonas/161` |
| 404 | La llave no existe en la colección. El mensaje dice cuál se buscó | `GET /zonas/999`, `GET /dias/8` |
| 422 | Un parámetro no cumple las reglas: `limit` mayor que 100 o menor que 1, `offset` negativo, un `aeropuerto` distinto de los dos permitidos, o un `id_zona` o `dia_semana` que no es número. FastAPI responde antes de consultar MongoDB, y `detail` trae la lista de errores | `GET /zonas?limit=1000` |
| 503 | `/salud` no logra conectarse a MongoDB: no llegó `MONGODB_URI` o Atlas no permite la conexión | `GET /salud` sin el secreto |

## 3. Cómo correrla

Antes de empezar:

- El secreto de Codespaces `MONGODB_URI`, con la cadena de conexión de Atlas y este repositorio en *Repository access*.
- En Atlas, *Network Access* debe permitir `0.0.0.0/0`.

La contraseña nunca va en el código: la API la lee de la variable de entorno `MONGODB_URI`.

**Abrir el Codespace.** En el repositorio: *Code* → *Codespaces* → *Create codespace on main*. La carpeta `.devcontainer` instala Python 3.12, Docker y las librerías. Para comprobar que el secreto llegó:

```bash
echo ${MONGODB_URI:0:14}     # debe mostrar mongodb+srv://
```

**Con uvicorn:**

```bash
uvicorn app.main:app --reload
```

Luego se abre el puerto 8000 y se agrega `/docs` a la dirección.

**Con Docker:**

```bash
docker build -t api-taxis .
docker run --rm -p 8000:8000 -e MONGODB_URI api-taxis
```

`-e MONGODB_URI`, sin `=`, le pasa al contenedor la variable que ya tiene el Codespace.

En un equipo con Docker Desktop, sin Codespaces: se copia `.env.example` como `.env`, se pone la cadena real y se corre `docker run --rm -p 8000:8000 --env-file .env api-taxis`. El `.env` está en `.gitignore` y no se sube.

**Volver a generar el contrato** después de cambiar el código, con la API corriendo:

```bash
curl -s http://localhost:8000/openapi.json -o openapi.json
```

## 4. Evidencia de que funciona

**Lista con filtro y paginación:** las zonas de Manhattan, 5 por página, desde la tercera.

![Lista con filtro](img/01_zonas_manhattan.png)

**Ruta por llave que existe:** la zona 161, Midtown Center.

![Llave que existe](img/02_zona_161.png)

**Ruta por llave que no existe:** la zona 999 responde 404.

![Llave que no existe](img/03_zona_999_404.png)

**La API dentro del contenedor:** `docker ps` muestra el contenedor `api-taxis`, y `/salud` y `/zonas/161` responden desde él.

![API en el contenedor](img/04_contenedor.png)