"""
Carga los agregados de ejemplo (datos_ejemplo/*.json) en MongoDB.

Úselo solo si su base todavía no tiene los agregados de la clase 5 o de su evidencia 2.
Carga igual que en la clase 5: primero en una colección de paso y luego la renombra,
para que ninguna consulta vea una carga a medias. Al final crea el índice de la clase 5.

    python cargar_ejemplo.py

Si la base ya tiene esas colecciones con datos, no hace nada (para no borrar los suyos).

Los datos son reales: SECOP II, contratos firmados en 2025, agregados con consultas SoQL
sobre datos.gov.co (conjunto jbjy-vk9h) el 17 de noviembre de 2026, con los mismos filtros
de la clase 4 (sin departamento «No Definido» y sin valores negativos). Pueden diferir un
poco de los que usted obtuvo con Spark, porque el portal se actualiza.
"""

import json
import os
import sys
from pathlib import Path

from pymongo import ASCENDING, DESCENDING, MongoClient

MONGODB_URI = os.environ.get("MONGODB_URI") or "mongodb://localhost:27017"
NOMBRE_BASE = os.environ.get("MONGODB_BASE") or "iabd_secop"
CARPETA = Path(__file__).parent / "datos_ejemplo"


def cargar(db, nombre, documentos):
    paso = db[f"{nombre}__paso"]
    paso.drop()                                     # por si quedó una carga anterior a medias
    paso.insert_many(documentos, ordered=False)
    paso.rename(nombre, dropTarget=True)            # cambio de versión en un solo paso
    return db[nombre].count_documents({})


def main():
    db = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)[NOMBRE_BASE]
    # Protección: si la base ya tiene sus agregados (por ejemplo, los de su evidencia 2), no los pisa
    ocupadas = [n for n in ["departamentos", "meses", "entidades"] if db[n].estimated_document_count() > 0]
    if ocupadas and "--forzar" not in sys.argv:
        print(f"La base «{NOMBRE_BASE}» ya tiene datos en: {', '.join(ocupadas)}. No se cargó nada.")
        print("Si de verdad quiere reemplazarlos por los de ejemplo:  python cargar_ejemplo.py --forzar")
        return
    for nombre in ["departamentos", "meses", "entidades"]:
        documentos = json.loads((CARPETA / f"{nombre}.json").read_text(encoding="utf-8"))
        print(f"{nombre}: {cargar(db, nombre, documentos):,} documentos")
    # El índice de la clase 5: igualdad en departamento, orden por valor_total (regla ESR)
    db.entidades.create_index([("departamento", ASCENDING), ("valor_total", DESCENDING)],
                              name="departamento_valor")
    print(f"Listo: base «{NOMBRE_BASE}» con el índice departamento_valor en entidades")


if __name__ == "__main__":
    main()
