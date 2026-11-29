"""Suite de pruebas automatizadas: API, calidad de datos, regresión del modelo y observabilidad."""
from fastapi.testclient import TestClient
from backend.app import app

client = TestClient(app)


def test_inicio_y_endpoints():
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["modelo_activo"] == "v2.0.0"
    assert "/metrics" in body["endpoints_operativos"]


def test_health_y_versionado():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["modelo_cargado"] is True
    assert len(data["artifact_sha256"]) == 12


def test_model_metadata_quality_gates():
    res = client.get("/model/info")
    assert res.status_code == 200
    meta = res.json()
    assert meta["production_metrics"]["f1_score"] >= 0.92
    assert meta["production_metrics"]["roc_auc"] >= 0.97
    assert meta["decision_threshold"] == 0.45


def test_prediccion_fraude_alto_riesgo():
    res = client.post("/predict", json={
        "transaction_id": "TXN-TEST-001",
        "monto": 999.0,
        "hora": 1.5,
        "pais_riesgoso": 1
    })
    assert res.status_code == 200
    data = res.json()
    assert data["prediccion"] == 1
    assert data["resultado"] == "Fraude"
    assert data["probabilidad_fraude"] >= 0.75
    assert "monto_superior_800" in data["factores_clave"]
    assert "pais_riesgoso" in data["factores_clave"]


def test_prediccion_legitima_bajo_riesgo():
    res = client.post("/predict", json={
        "transaction_id": "TXN-TEST-002",
        "monto": 85.0,
        "hora": 14.0,
        "pais_riesgoso": 0
    })
    assert res.status_code == 200
    data = res.json()
    assert data["prediccion"] == 0
    assert data["resultado"] == "Legítima"


def test_prediccion_lote():
    res = client.post("/predict/batch", json={
        "transacciones": [
            {"monto": 50.0, "hora": 11.0, "pais_riesgoso": 0},
            {"monto": 620.0, "hora": 3.0, "pais_riesgoso": 0}
        ]
    })
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert data["alertas_fraude"] == 1


def test_validacion_esquema_datos_invalidos():
    res_neg = client.post("/predict", json={"monto": -10, "hora": 12, "pais_riesgoso": 0})
    assert res_neg.status_code == 422

    res_hora = client.post("/predict", json={"monto": 100, "hora": 26, "pais_riesgoso": 0})
    assert res_hora.status_code == 422

    res_pais = client.post("/predict", json={"monto": 100, "hora": 12, "pais_riesgoso": 3})
    assert res_pais.status_code == 422


def test_monitoreo_metricas_y_auditoria():
    res_metrics = client.get("/metrics")
    assert res_metrics.status_code == 200
    m = res_metrics.json()
    assert m["traffic"]["total_predictions"] >= 4
    assert m["slo_latency"]["slo_compliant"] is True

    res_audit = client.get("/audit/recent?limit=5")
    assert res_audit.status_code == 200
    a = res_audit.json()
    assert a["total_logged"] >= 4
    assert "request_id" in a["records"][-1]
