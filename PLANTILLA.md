# Plantilla: API de la capa de servicio

API en FastAPI que publica los agregados de MongoDB de la clase 5 (SECOP II 2025) y se empaqueta en un contenedor de Docker. Es el punto de partida de la evidencia 3: usted la copia en el repositorio de su proyecto y la cambia para que sirva **sus** colecciones.

```
MongoDB Atlas  ──>  API (FastAPI, dentro de un contenedor)  ──>  quien consulta: navegador, tablero, otra aplicación
capa de servicio        app/main.py + Dockerfile                    /docs, /departamentos, ...
```

## Qué hay aquí

| Archivo | Para qué sirve |
|---|---|
| `app/main.py` | La API: conexión, modelos y rutas. Está comentada línea por línea. |
| `Dockerfile` | La receta del contenedor. |
| `requirements.txt` | Las librerías que necesita la API. `requirements-dev.txt` agrega las de las pruebas. |
| `.devcontainer/devcontainer.json` | La configuración de Codespaces: Python 3.12 y Docker, ya instalados. |
| `cargar_ejemplo.py` y `datos_ejemplo/` | Agregados reales de SECOP II 2025, por si su base todavía no tiene datos. |
| `tests/test_api.py` | Pruebas automáticas, que corren sin MongoDB. |
| `.env.example` | Modelo del archivo `.env` para Docker. El `.env` real nunca se sube. |

## Paso 0 · Prepárelo una vez (antes de la clase)

1. **Copie la plantilla.** Copie el contenido de `plantilla_api.zip` en la **raíz** del repositorio de su proyecto, junto a sus notebooks, siguiendo los pasos 3 a 6 de la guía de configuración de la clase 7 (`configuracion_clase7.md`). La carpeta `.devcontainer` tiene que quedar en la raíz para que Codespaces la encuentre.
2. **Guarde la cadena de conexión como secreto de Codespaces.** En GitHub, vaya a su foto de perfil → *Settings* → *Codespaces* → *Codespaces secrets* → *New secret*:
   - *Name:* `MONGODB_URI`;
   - *Value:* la cadena de conexión de Atlas de la clase 5 (`mongodb+srv://...`);
   - *Repository access:* el repositorio de su proyecto.
3. **Permita la conexión en Atlas.** En *Network Access*, la lista de IP debe incluir `0.0.0.0/0`, porque la dirección de Codespaces cambia. Si lo hizo para Colab, ya está.

## Paso 1 · Abra el Codespace

En el repositorio de su proyecto: botón verde *Code* → pestaña *Codespaces* → *Create codespace on main*. La primera vez tarda unos minutos, porque instala Python, Docker y las librerías.

Compruebe en la terminal que el secreto llegó. Debe mostrar `mongodb+srv://` y no una línea vacía:

```bash
echo ${MONGODB_URI:0:14}
```

Si aparece vacía, creó el secreto con el Codespace ya abierto. Deténgalo y vuélvalo a abrir.

## Paso 2 · ¿Su base tiene datos?

La API lee la base `iabd_secop` de la clase 5. Si ya cargó allí los agregados, salte este paso. Si no, cargue los de ejemplo:

```bash
python cargar_ejemplo.py
```

Si la base ya tiene esas colecciones, el script no hace nada, para no borrar las suyas.

## Paso 3 · Corra la API

```bash
uvicorn app.main:app --reload
```

Codespaces abre el puerto 8000 en el navegador. Agregue `/docs` al final de la dirección: es la documentación interactiva. Pruebe cada ruta con *Try it out* → *Execute*.

| Pruebe | Qué debe pasar |
|---|---|
| `GET /salud` | `{"estado": "ok"}`. Si responde 503, la API no llega a MongoDB: revise el paso 0. |
| `GET /departamentos?orden=contratos&limit=5` | Los 5 departamentos con más contratos, sin la lista de modalidades. |
| `GET /departamentos/Antioquia` | Un departamento con su lista embebida. |
| `GET /departamentos/antioquia` | **404**, porque el `_id` distingue mayúsculas. |
| `GET /departamentos?limit=1000` | **422**, porque el máximo es 100. FastAPI lo valida solo. |
| `GET /entidades?departamento=Amazonas` | Las entidades de Amazonas, de mayor a menor valor. Usa el índice de la clase 5. |

`--reload` reinicia la API cada vez que guarda `main.py`. Para detenerla, use `Ctrl+C`.

## Paso 4 · Guarde el contrato

El contrato OpenAPI se genera solo a partir del código. Con la API corriendo, abra **otra** terminal y guárdelo en el repositorio:

```bash
curl -s http://localhost:8000/openapi.json -o openapi.json
```

## Paso 5 · Empaquete en un contenedor

Detenga `uvicorn` con `Ctrl+C`, porque el contenedor usará el mismo puerto. Luego:

```bash
docker build -t api-proyecto .
docker run --rm -p 8000:8000 -e MONGODB_URI -e MONGODB_BASE=iabd_secop api-proyecto
```

- `docker build` lee el `Dockerfile` y crea la imagen. La primera vez tarda un poco; después reutiliza lo que no cambió.
- `-e MONGODB_URI`, sin valor, pasa al contenedor el secreto del Codespace. Así la contraseña nunca queda escrita en un archivo ni en el historial.
- `-p 8000:8000` conecta el puerto del contenedor con el del Codespace.

Abra otra vez `/docs`: ahora la API corre **dentro del contenedor**. Para detenerla, use `Ctrl+C`.

## Paso 6 · Corra las pruebas (opcional)

```bash
python -m pytest -q
```

## Adapte la plantilla a su proyecto

Haga esto una vez por cada colección de su evidencia 2:

1. **El nombre de la base.** Cambie el valor por defecto de `NOMBRE_BASE` en `app/main.py`, o pase `MONGODB_BASE` al correr.
2. **El modelo.** Copie un modelo, por ejemplo `Mes`, y cambie los campos por las columnas de su agregado. Dele al `_id` su nombre real (`departamento`, `mes`, `nit`...). Una lista embebida se declara como en `Departamento.modalidades`.
3. **La ruta del detalle.** Copie `obtener_mes`. Cambie la colección (`db.meses`), el modelo y el nombre del `_id`, y deje el 404.
4. **La ruta de la lista.** Copie `listar_entidades`. Ofrezca un filtro que tenga sentido para su pregunta, ojalá el campo de su índice, y deje `limit` y `offset`.
5. **La descripción.** Cambie `title` y `description` de `FastAPI(...)` y los `summary` y `description` de cada ruta: eso es lo que se lee en `/docs`.
6. **Las pruebas.** Si las usa, cambie `datos_ejemplo/` por unos documentos de sus colecciones, o borre las pruebas de SECOP.

Al final, borre las rutas de SECOP que no use, vuelva a guardar `openapi.json` y vuelva a construir la imagen.

## Si algo falla

| Síntoma | Causa probable |
|---|---|
| `/salud` responde 503 o la API tarda 5 s en responder | El secreto no llegó (paso 1) o Atlas no permite la IP (paso 0, punto 3). |
| `ServerSelectionTimeoutError` en la terminal | Lo mismo: la API no alcanza a MongoDB. |
| Todas las listas vienen vacías | El nombre de la base o de la colección no coincide con el de Atlas. Revíselo en Compass. |
| `ValidationError` o error 500 en una ruta | El modelo pide un campo que su documento no tiene, o con otro tipo. Compare el modelo con un documento en Compass. |
| `address already in use` al correr Docker | `uvicorn` sigue corriendo en otra terminal: deténgalo con `Ctrl+C`. |
| `docker: command not found` | El Codespace no se creó con la configuración de `.devcontainer` en la raíz. Revise el paso 0, punto 1, y cree uno nuevo. |
