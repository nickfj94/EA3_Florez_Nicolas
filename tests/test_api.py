"""
Pruebas de la API sin servidor de MongoDB: mongomock simula la base en memoria.

    pip install -r requirements-dev.txt
    python -m pytest -q
"""

import json
from pathlib import Path

import mongomock
import pytest
from fastapi.testclient import TestClient

from app import main

DATOS = Path(__file__).parent.parent / "datos_ejemplo"


@pytest.fixture(scope="module")
def cliente():
    # Una base falsa con los mismos datos de ejemplo, que reemplaza a la real durante las pruebas
    falso = mongomock.MongoClient()
    db = falso["iabd_secop"]
    for nombre in ["departamentos", "meses", "entidades"]:
        db[nombre].insert_many(json.loads((DATOS / f"{nombre}.json").read_text(encoding="utf-8")))
    original_db, original_cliente = main.db, main.cliente
    main.db, main.cliente = db, falso
    yield TestClient(main.app)
    main.db, main.cliente = original_db, original_cliente


def test_salud(cliente):
    r = cliente.get("/salud")
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_lista_de_departamentos_paginada_y_ordenada(cliente):
    r = cliente.get("/departamentos", params={"orden": "contratos", "limit": 5})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == 33 and len(cuerpo["datos"]) == 5
    contratos = [d["contratos"] for d in cuerpo["datos"]]
    assert contratos == sorted(contratos, reverse=True)
    assert "modalidades" not in cuerpo["datos"][0]          # el resumen no trae la lista embebida


def test_paginas_sin_repetidos(cliente):
    p1 = cliente.get("/departamentos", params={"limit": 10, "offset": 0}).json()["datos"]
    p2 = cliente.get("/departamentos", params={"limit": 10, "offset": 10}).json()["datos"]
    assert not {d["departamento"] for d in p1} & {d["departamento"] for d in p2}


def test_departamento_por_id_con_lista_embebida(cliente):
    r = cliente.get("/departamentos/Antioquia")
    assert r.status_code == 200
    d = r.json()
    assert d["departamento"] == "Antioquia" and len(d["modalidades"]) > 0
    assert sum(m["contratos"] for m in d["modalidades"]) == d["contratos"]


def test_departamento_con_espacios_y_tildes(cliente):
    assert cliente.get("/departamentos/Distrito Capital de Bogotá").status_code == 200


def test_departamento_inexistente_404(cliente):
    r = cliente.get("/departamentos/Atlantida")
    assert r.status_code == 404 and "Atlantida" in r.json()["detail"]


def test_parametro_invalido_422(cliente):
    assert cliente.get("/departamentos", params={"orden": "nombre"}).status_code == 422
    assert cliente.get("/departamentos", params={"limit": 1000}).status_code == 422
    assert cliente.get("/meses", params={"desde": "enero"}).status_code == 422


def test_meses_con_rango(cliente):
    r = cliente.get("/meses", params={"desde": "2025-03", "hasta": "2025-05"})
    assert [m["mes"] for m in r.json()] == ["2025-03", "2025-04", "2025-05"]
    assert cliente.get("/meses/2025-07").status_code == 200
    assert cliente.get("/meses/2019-01").status_code == 404


def test_entidades_filtradas_por_departamento(cliente):
    r = cliente.get("/entidades", params={"departamento": "Amazonas", "limit": 100})
    cuerpo = r.json()
    assert cuerpo["total"] > 0
    assert all(e["departamento"] == "Amazonas" for e in cuerpo["datos"])
    valores = [e["valor_total"] for e in cuerpo["datos"]]
    assert valores == sorted(valores, reverse=True)


def test_entidad_por_nit(cliente):
    nit = cliente.get("/entidades", params={"limit": 1}).json()["datos"][0]["nit"]
    assert cliente.get(f"/entidades/{nit}").json()["nit"] == nit
    assert cliente.get("/entidades/000").status_code == 404


def test_carga_de_ejemplo_no_pisa_ni_duplica(monkeypatch, capsys):
    import cargar_ejemplo
    falso = mongomock.MongoClient()
    monkeypatch.setattr(cargar_ejemplo, "MongoClient", lambda *a, **k: falso)
    db = falso[cargar_ejemplo.NOMBRE_BASE]

    monkeypatch.setattr("sys.argv", ["cargar_ejemplo.py"])
    cargar_ejemplo.main()                                   # base vacía: carga
    assert db.entidades.count_documents({}) == 3070
    assert "departamento_valor" in db.entidades.index_information()

    cargar_ejemplo.main()                                   # ya hay datos: se niega
    assert "No se cargó nada" in capsys.readouterr().out

    monkeypatch.setattr("sys.argv", ["cargar_ejemplo.py", "--forzar"])
    cargar_ejemplo.main()                                   # forzado: reemplaza sin duplicar
    assert db.entidades.count_documents({}) == 3070
    assert "entidades__paso" not in db.list_collection_names()


def test_contrato_openapi(cliente):
    contrato = cliente.get("/openapi.json").json()
    assert contrato["info"]["title"].startswith("API de contratación")
    for ruta in ["/departamentos", "/departamentos/{departamento}", "/meses", "/entidades/{nit}"]:
        assert ruta in contrato["paths"]
