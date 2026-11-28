"""
API de la capa de servicio · Taxis amarillos de Nueva York, marzo de 2025
Curso Infraestructura y Arquitectura para Big Data (IABD) · Evidencia 3
Estudiante: Nicolas Flórez Jiménez

Publica las tres colecciones que se cargaron en MongoDB en la evidencia 2:

    aeropuertos  ->  _id: "aeropuerto > distrito", por ejemplo "JFK Airport > Manhattan"  (con la lista por_hora)
    congestion   ->  _id: número de la zona de recogida (PULocationID)                    (índice: distrito + recaudo)
    velocidad    ->  _id: día de la semana, 1 = lunes ... 7 = domingo                       (con la lista por_hora)

Cada colección es un recurso con dos rutas: la lista y un documento buscado por su llave.
    /aeropuertos     /aeropuertos/{trayecto}
    /zonas           /zonas/{id_zona}          (lee la colección congestion)
    /dias            /dias/{dia_semana}        (lee la colección velocidad)

Para correrla:    uvicorn app.main:app --reload
Documentación:    http://localhost:8000/docs
"""

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Path, Query
from pydantic import BaseModel, Field
from pymongo import DESCENDING, MongoClient

# ---------------------------------------------------------------------------
# 1. Conexión a MongoDB
# ---------------------------------------------------------------------------
# La cadena de conexión no se escribe en el código: llega como variable de entorno.
#   - En Codespaces: es el secreto MONGODB_URI que se guardó en GitHub.
#   - En Docker:     docker run -e MONGODB_URI ...
# Si no llega, se intenta un MongoDB local (sirve para las pruebas).
MONGODB_URI = os.environ.get("MONGODB_URI") or "mongodb://localhost:27017"
NOMBRE_BASE = os.environ.get("MONGODB_BASE") or "iabd_ea2_taxi"   # la base de la evidencia 2

# Si MongoDB no responde en 5 segundos, la API avisa del error en vez de quedarse esperando
cliente = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
db = cliente[NOMBRE_BASE]


# ---------------------------------------------------------------------------
# 2. La aplicación y su descripción (es lo que se ve en /docs)
# ---------------------------------------------------------------------------
app = FastAPI(
    title="API de taxis amarillos de Nueva York · marzo de 2025",
    version="1.0.0",
    description=(
        "Publica las respuestas a tres preguntas sobre los taxis amarillos de Nueva York en marzo de 2025: "
        "cuánto cuesta y cuánto dura un viaje desde los aeropuertos JFK y LaGuardia hasta cada distrito, "
        "en qué zonas de recogida se cobra más el cargo de congestión de Manhattan, "
        "y a qué velocidad se mueven los taxis según el día de la semana y la hora. "
        "Fuente: registros de viajes de la Comisión de Taxis y Limusinas de Nueva York (TLC), "
        "procesados con Spark y guardados en MongoDB Atlas."
    ),
)

# ---------------------------------------------------------------------------
# 3. Los modelos: la forma de cada respuesta (el contrato de la API)
# ---------------------------------------------------------------------------
# Cada modelo dice qué campos trae una respuesta y de qué tipo es cada uno.
# Los nombres son las columnas de los agregados de la evidencia 2.
# El _id de MongoDB se muestra con su nombre real: trayecto, id_zona o dia_semana.

# ----- Pregunta 1: viajes desde los aeropuertos -----

class HoraAeropuerto(BaseModel):
    hora: int = Field(description="Hora de recogida, de 0 a 23")
    viajes: int
    total_mediano_usd: float = Field(description="Total pagado por el viaje, mediana en dólares")
    duracion_mediana_min: float = Field(description="Duración del viaje, mediana en minutos")


class TrayectoResumen(BaseModel):
    trayecto: str = Field(examples=["JFK Airport > Manhattan"], description="Aeropuerto de origen > distrito de destino")
    aeropuerto: str
    destino: str = Field(description="Distrito de destino")
    viajes: int
    total_mediano_usd: float = Field(description="Total pagado por el viaje, mediana en dólares")
    duracion_mediana_min: float = Field(description="Duración del viaje, mediana en minutos")


class Trayecto(TrayectoResumen):
    # El detalle es el resumen MÁS la lista embebida por hora (hereda los campos de arriba)
    por_hora: list[HoraAeropuerto] = Field(
        description="Una fila por hora del día; no se publican las horas con menos de 10 viajes"
    )


# ----- Pregunta 2: cargo de congestión por zona -----

class Zona(BaseModel):
    id_zona: int = Field(examples=[161], description="Número de la zona de recogida en la TLC (PULocationID)")
    zona: str
    distrito: str
    viajes: int
    viajes_con_cargo: int = Field(description="Viajes que pagaron el cargo de congestión")
    porcentaje_con_cargo: float
    recaudo_cargo_usd: float = Field(description="Suma del cargo de congestión en el mes, en dólares")


class PaginaZonas(BaseModel):
    total: int = Field(description="Cuántas zonas cumplen el filtro, sin contar la paginación")
    limit: int
    offset: int
    datos: list[Zona]


# ----- Pregunta 3: velocidad por día y hora -----

class HoraDia(BaseModel):
    hora: int = Field(description="Hora de recogida, de 0 a 23")
    viajes: int
    velocidad_mediana_kmh: float = Field(description="Velocidad mediana en km/h")


class DiaResumen(BaseModel):
    dia_semana: int = Field(examples=[5], description="Día de la semana: 1 = lunes ... 7 = domingo")
    dia: str = Field(examples=["viernes"])
    viajes: int
    velocidad_mediana_kmh: float = Field(description="Velocidad mediana en km/h")


class Dia(DiaResumen):
    # El detalle es el resumen MÁS la lista embebida de sus 24 horas
    por_hora: list[HoraDia] = Field(description="Una fila por hora del día")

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


# ----- Recurso: aeropuertos (pregunta 1) ------------------------------------

@app.get(
    "/aeropuertos",
    response_model=list[TrayectoResumen],
    tags=["aeropuertos"],
    summary="Trayectos desde JFK y LaGuardia, del más barato al más caro",
)
def listar_aeropuertos(
    # Literal deja escoger solo estos dos valores; si llega otro, FastAPI responde 422
    aeropuerto: Literal["JFK Airport", "LaGuardia Airport"] | None = Query(
        None, description="Solo los viajes que salen de este aeropuerto"
    ),
):
    filtro = {"aeropuerto": aeropuerto} if aeropuerto else {}
    # Son 16 documentos: no hace falta paginar. La lista por_hora se deja por fuera del resumen.
    # 1 = de menor a mayor; _id desempata para que el orden siempre sea el mismo
    cursor = db.aeropuertos.find(filtro, {"por_hora": 0}).sort([("total_mediano_usd", 1), ("_id", 1)])
    return [renombrar_id(d, "trayecto") for d in cursor]


@app.get(
    "/aeropuertos/{trayecto}",
    response_model=Trayecto,
    tags=["aeropuertos"],
    summary="Un trayecto con su costo y duración hora por hora",
    responses={404: {"description": "No existe ese trayecto"}},
)
def obtener_trayecto(
    trayecto: str = Path(description="Aeropuerto > distrito, por ejemplo: JFK Airport > Manhattan"),
):
    # Búsqueda por _id: la más rápida, porque MongoDB siempre tiene índice en el _id
    documento = db.aeropuertos.find_one({"_id": trayecto})
    if documento is None:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el trayecto «{trayecto}». Use el formato: JFK Airport > Manhattan",
        )
    return renombrar_id(documento, "trayecto")


# ----- Recurso: zonas (pregunta 2, colección congestion) ---------------------

@app.get(
    "/zonas",
    response_model=PaginaZonas,
    tags=["zonas"],
    summary="Zonas de recogida de mayor a menor recaudo del cargo de congestión",
)
def listar_zonas(
    distrito: str | None = Query(None, description="Solo las zonas de este distrito, por ejemplo Manhattan o Queens"),
    limit: int = Query(20, ge=1, le=100, description="Cuántas zonas devolver (máximo 100)"),
    offset: int = Query(0, ge=0, description="Cuántas saltar, para pedir la página siguiente"),
):
    filtro = {"distrito": distrito} if distrito else {}
    # Igualdad en distrito y orden por recaudo: es justo la consulta del índice distrito_recaudo
    # que se creó y se midió en la evidencia 2 (sección 8.3)
    cursor = (db.congestion.find(filtro)
              .sort("recaudo_cargo_usd", DESCENDING)
              .skip(offset).limit(limit))
    return {
        "total": db.congestion.count_documents(filtro),
        "limit": limit,
        "offset": offset,
        "datos": [renombrar_id(d, "id_zona") for d in cursor],
    }


@app.get(
    "/zonas/{id_zona}",
    response_model=Zona,
    tags=["zonas"],
    summary="Una zona de recogida, por su número de la TLC",
    responses={404: {"description": "No hay datos de esa zona"}},
)
def obtener_zona(
    id_zona: int = Path(description="Número de la zona en la TLC, por ejemplo 161 (Midtown Center)"),
):
    documento = db.congestion.find_one({"_id": id_zona})
    if documento is None:
        raise HTTPException(status_code=404, detail=f"No hay datos de la zona {id_zona}")
    return renombrar_id(documento, "id_zona")


# ----- Recurso: dias (pregunta 3, colección velocidad) -----------------------

@app.get(
    "/dias",
    response_model=list[DiaResumen],
    tags=["dias"],
    summary="Velocidad mediana de los taxis por día de la semana",
)
def listar_dias():
    # Son 7 documentos, uno por día: no hace falta filtro ni paginación
    cursor = db.velocidad.find({}, {"por_hora": 0}).sort("_id", 1)
    return [renombrar_id(d, "dia_semana") for d in cursor]


@app.get(
    "/dias/{dia_semana}",
    response_model=Dia,
    tags=["dias"],
    summary="Un día de la semana con la velocidad hora por hora",
    responses={404: {"description": "No existe ese día"}},
)
def obtener_dia(
    dia_semana: int = Path(description="Día de la semana: 1 = lunes ... 7 = domingo"),
):
    documento = db.velocidad.find_one({"_id": dia_semana})
    if documento is None:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el día {dia_semana}. Use un número de 1 (lunes) a 7 (domingo)",
        )
    return renombrar_id(documento, "dia_semana")