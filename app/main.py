"""
API de la capa de servicio · SECOP II 2025
Curso Infraestructura y Arquitectura para Big Data (IABD) · Unidad 3

Esta API publica los tres agregados que se cargaron en MongoDB en la clase 5:

    departamentos  ->  _id: nombre del departamento   (con la lista embebida de modalidades)
    meses          ->  _id: "2025-01", "2025-02", ...
    entidades      ->  _id: NIT de la entidad          (índice: departamento + valor_total)

Cada colección es un RECURSO de la API, y cada recurso tiene dos rutas:
    /recurso            -> la lista (con filtros y paginación)
    /recurso/{_id}      -> un solo documento, buscado por su llave natural (404 si no existe)

Para adaptarla a su proyecto: copie el bloque de un recurso, cambie el nombre de la
colección, el modelo (las columnas de su agregado) y los filtros que tengan sentido
para SUS preguntas.

Para correrla:    uvicorn app.main:app --reload
Documentación:    http://localhost:8000/docs
"""

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo import DESCENDING, MongoClient

# ---------------------------------------------------------------------------
# 1. Conexión a MongoDB
# ---------------------------------------------------------------------------
# La cadena de conexión NUNCA se escribe en el código: llega como variable de entorno.
#   - En Codespaces: es un secreto (MONGODB_URI) que se configura una vez en GitHub.
#   - En Docker:     docker run -e MONGODB_URI="..." o docker run --env-file .env
# Si no existe o llega vacía, se usa un MongoDB local (útil para pruebas).
MONGODB_URI = os.environ.get("MONGODB_URI") or "mongodb://localhost:27017"
NOMBRE_BASE = os.environ.get("MONGODB_BASE") or "iabd_secop"   # la misma base de la clase 5

# serverSelectionTimeoutMS: si MongoDB no responde en 5 s, se informa el error en vez de esperar 30 s
cliente = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
db = cliente[NOMBRE_BASE]


# ---------------------------------------------------------------------------
# 2. La aplicación y su descripción (esto es lo que se ve en /docs)
# ---------------------------------------------------------------------------
app = FastAPI(
    title="API de contratación pública · SECOP II 2025",
    version="1.0.0",
    description=(
        "Expone los agregados de la capa de servicio construida con Spark y MongoDB: "
        "contratación por departamento, por mes y por entidad. "
        "Fuente: SECOP II (datos.gov.co, conjunto jbjy-vk9h)."
    ),
)


# ---------------------------------------------------------------------------
# 3. Los modelos: la FORMA de cada respuesta (el contrato de la API)
# ---------------------------------------------------------------------------
# Un modelo de Pydantic dice qué campos tiene una respuesta y de qué tipo es cada uno.
# FastAPI los usa para dos cosas: filtrar lo que se envía y escribir la documentación.
# Los nombres de los campos son las columnas de su agregado.

class Modalidad(BaseModel):
    modalidad: str
    contratos: int
    valor: int = Field(description="Valor total en pesos colombianos")


class DepartamentoResumen(BaseModel):
    departamento: str = Field(examples=["Antioquia"])
    contratos: int
    directos: int = Field(description="Contratos por contratación directa")
    porcentaje_directa: float = Field(description="Porcentaje de contratos por contratación directa")
    valor_total: int = Field(description="Valor total en pesos colombianos")


class Departamento(DepartamentoResumen):
    # El detalle es el resumen MÁS la lista embebida (hereda todos los campos de arriba)
    modalidades: list[Modalidad] = Field(description="De la modalidad con más contratos a la de menos")


class Mes(BaseModel):
    mes: str = Field(examples=["2025-01"])
    contratos: int
    porcentaje_directa: float
    valor_total: int


class Entidad(BaseModel):
    nit: str = Field(examples=["890980040"])
    nombre: str
    departamento: str
    contratos: int
    porcentaje_directa: float
    valor_total: int
    proveedores: int = Field(description="Proveedores distintos a los que contrató")


# Una página de resultados: los datos y lo necesario para pedir la siguiente
class PaginaDepartamentos(BaseModel):
    total: int = Field(description="Cuántos documentos cumplen el filtro, sin contar la paginación")
    limit: int
    offset: int
    datos: list[DepartamentoResumen]


class PaginaEntidades(BaseModel):
    total: int
    limit: int
    offset: int
    datos: list[Entidad]


# ---------------------------------------------------------------------------
# 4. Una ayuda: MongoDB llama _id a la llave; la API le da su nombre de verdad
# ---------------------------------------------------------------------------
def renombrar_id(documento: dict, nombre: str) -> dict:
    documento[nombre] = documento.pop("_id")
    return documento


# ---------------------------------------------------------------------------
# 5. Las rutas
# ---------------------------------------------------------------------------

@app.get("/salud", tags=["sistema"], summary="¿La API llega a MongoDB?")
def salud():
    try:
        cliente.admin.command("ping")
    except Exception:
        # 503: el servicio existe, pero no puede atender porque le falta la base de datos
        raise HTTPException(status_code=503, detail="No hay conexión con MongoDB")
    return {"estado": "ok", "base": NOMBRE_BASE}


# ----- Recurso: departamentos ----------------------------------------------

@app.get(
    "/departamentos",
    response_model=PaginaDepartamentos,
    tags=["departamentos"],
    summary="Departamentos ordenados por un indicador",
)
def listar_departamentos(
    # Query(...) declara un parámetro de la URL: /departamentos?orden=contratos&limit=5
    # Literal limita los valores posibles: si llega otro, FastAPI responde 422 sin que usted escriba nada
    orden: Literal["porcentaje_directa", "contratos", "valor_total"] = Query(
        "porcentaje_directa", description="Indicador por el que se ordena, de mayor a menor"
    ),
    limit: int = Query(10, ge=1, le=100, description="Cuántos departamentos devolver (máximo 100)"),
    offset: int = Query(0, ge=0, description="Cuántos saltar, para pedir la página siguiente"),
):
    # La proyección {"modalidades": 0} deja la lista embebida por fuera: el resumen no la necesita
    cursor = (db.departamentos.find({}, {"modalidades": 0})
              .sort([(orden, DESCENDING), ("_id", DESCENDING)])   # _id desempata: el orden es estable
              .skip(offset).limit(limit))
    return {
        "total": db.departamentos.count_documents({}),
        "limit": limit,
        "offset": offset,
        "datos": [renombrar_id(d, "departamento") for d in cursor],
    }


@app.get(
    "/departamentos/{departamento}",
    response_model=Departamento,
    tags=["departamentos"],
    summary="Un departamento con sus modalidades de contratación",
    responses={404: {"description": "No existe ese departamento"}},
)
def obtener_departamento(departamento: str):
    # Búsqueda por _id: la más rápida posible, porque MongoDB siempre indexa el _id
    documento = db.departamentos.find_one({"_id": departamento})
    if documento is None:
        raise HTTPException(status_code=404, detail=f"No existe el departamento «{departamento}»")
    return renombrar_id(documento, "departamento")


# ----- Recurso: meses -------------------------------------------------------

@app.get("/meses", response_model=list[Mes], tags=["meses"], summary="Serie mensual de contratación")
def listar_meses(
    # pattern exige el formato año-mes; "2025-1" o "enero" responden 422
    desde: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="Primer mes, formato AAAA-MM"),
    hasta: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="Último mes, formato AAAA-MM"),
):
    # Son 12 documentos: no hace falta paginar. El filtro se arma solo con lo que llegó.
    filtro = {}
    if desde:
        filtro.setdefault("_id", {})["$gte"] = desde
    if hasta:
        filtro.setdefault("_id", {})["$lte"] = hasta
    return [renombrar_id(d, "mes") for d in db.meses.find(filtro).sort("_id")]


@app.get(
    "/meses/{mes}",
    response_model=Mes,
    tags=["meses"],
    summary="Un mes",
    responses={404: {"description": "No hay datos de ese mes"}},
)
def obtener_mes(mes: str):
    documento = db.meses.find_one({"_id": mes})
    if documento is None:
        raise HTTPException(status_code=404, detail=f"No hay datos del mes «{mes}»")
    return renombrar_id(documento, "mes")


# ----- Recurso: entidades ---------------------------------------------------

@app.get(
    "/entidades",
    response_model=PaginaEntidades,
    tags=["entidades"],
    summary="Entidades de mayor a menor valor contratado",
)
def listar_entidades(
    departamento: str | None = Query(None, description="Solo las entidades de este departamento"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    filtro = {"departamento": departamento} if departamento else {}
    # Igualdad en departamento y orden por valor_total: es justo la consulta que justificó
    # el índice ESR "departamento_valor" de la clase 5. Compruébelo con .explain() en Compass.
    # Aquí no se desempata por _id, como en departamentos: el índice no incluye _id, y desempatar
    # obligaría a MongoDB a ordenar en memoria en lugar de leer el orden directamente del índice.
    cursor = (db.entidades.find(filtro)
              .sort("valor_total", DESCENDING)
              .skip(offset).limit(limit))
    return {
        "total": db.entidades.count_documents(filtro),
        "limit": limit,
        "offset": offset,
        "datos": [renombrar_id(d, "nit") for d in cursor],
    }


@app.get(
    "/entidades/{nit}",
    response_model=Entidad,
    tags=["entidades"],
    summary="Una entidad, por su NIT",
    responses={404: {"description": "No existe una entidad con ese NIT"}},
)
def obtener_entidad(nit: str):
    documento = db.entidades.find_one({"_id": nit})
    if documento is None:
        raise HTTPException(status_code=404, detail=f"No existe una entidad con NIT «{nit}»")
    return renombrar_id(documento, "nit")
