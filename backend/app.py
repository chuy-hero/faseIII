"""API REST con observabilidad MLOps, auditoría de decisiones y detección de drift."""
from collections import deque
from datetime import datetime, timezone
import hashlib
import json
import logging
import pickle
import time
from typing import List, Optional
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import numpy as np
from pydantic import BaseModel, Field

try:
    from .config import (
        APP_NAME,
        APP_VERSION,
        DECISION_THRESHOLD,
        DRIFT_MONTO_MEAN_WARN,
        ENVIRONMENT,
        HIGH_RISK_THRESHOLD,
        LATENCY_SLO_MS,
        MONITORING_DIR,
    )
    from .modelo_fraude import (
        ACTIVE_METADATA_PATH,
        ACTIVE_MODEL_PATH,
        entrenar_y_registrar,
        ingenieria_caracteristicas,
    )
except ImportError:
    from config import (
        APP_NAME,
        APP_VERSION,
        DECISION_THRESHOLD,
        DRIFT_MONTO_MEAN_WARN,
        ENVIRONMENT,
        HIGH_RISK_THRESHOLD,
        LATENCY_SLO_MS,
        MONITORING_DIR,
    )
    from modelo_fraude import (
        ACTIVE_METADATA_PATH,
        ACTIVE_MODEL_PATH,
        entrenar_y_registrar,
        ingenieria_caracteristicas,
    )

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("fraudguard.mlops")

MONITORING_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_LOG_PATH = MONITORING_DIR / "audit_predictions.jsonl"

if not ACTIVE_MODEL_PATH.exists() or not ACTIVE_METADATA_PATH.exists():
    entrenar_y_registrar()

with ACTIVE_MODEL_PATH.open("rb") as f:
    modelo = pickle.load(f)

model_metadata = json.loads(ACTIVE_METADATA_PATH.read_text(encoding="utf-8"))

METRICS_STATE = {
    "started_at_utc": datetime.now(timezone.utc).isoformat(),
    "total_requests": 0,
    "fraud_predictions": 0,
    "legit_predictions": 0,
    "errors": 0,
    "latencies_ms": deque(maxlen=500),
    "recent_montos": deque(maxlen=500),
    "recent_horas": deque(maxlen=500),
    "recent_pais_riesgoso": deque(maxlen=500),
}

app = FastAPI(
    title=APP_NAME,
    description="Servicio MLOps de detección de fraude con versionado, auditoría y detección de drift.",
    version=APP_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class Transaccion(BaseModel):
    transaction_id: Optional[str] = Field(default=None, description="Identificador opcional de negocio")
    monto: float = Field(..., gt=0, le=1000000, description="Importe de la transacción en USD")
    hora: float = Field(..., ge=0, le=24, description="Hora del día (0 a 24)")
    pais_riesgoso: int = Field(..., ge=0, le=1, description="1 si el país se considera riesgoso")


class LoteTransacciones(BaseModel):
    transacciones: List[Transaccion] = Field(..., min_length=1, max_length=200)


def registrar_auditoria(evento: dict):
    """Persiste trazabilidad inmutable de cada inferencia en JSONL."""
    logger.info(json.dumps(evento, ensure_ascii=False))
    try:
        with AUDIT_LOG_PATH.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(evento, ensure_ascii=False) + "\n")
    except OSError:
        pass


def evaluar_una_transaccion(t: Transaccion, request_id: str) -> dict:
    start = time.perf_counter()
    X = ingenieria_caracteristicas(
        np.array([t.monto], dtype=float),
        np.array([t.hora], dtype=float),
        np.array([t.pais_riesgoso], dtype=float),
    )
    prob = float(modelo.predict_proba(X)[0][1])
    umbral = float(model_metadata.get("decision_threshold", DECISION_THRESHOLD))
    pred = int(prob >= umbral)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

    if prob >= HIGH_RISK_THRESHOLD:
        nivel_riesgo = "Alto"
    elif prob >= umbral:
        nivel_riesgo = "Medio-Alto (Revisión/Bloqueo)"
    elif prob >= 0.25:
        nivel_riesgo = "Moderado"
    else:
        nivel_riesgo = "Bajo"

    factores = []
    if t.monto > 800:
        factores.append("monto_superior_800")
    if t.pais_riesgoso == 1:
        factores.append("pais_riesgoso")
    if t.hora < 6 and t.monto > 500:
        factores.append("operacion_madrugada_monto_alto")
    if not factores:
        factores.append("perfil_transaccional_estandar")

    METRICS_STATE["total_requests"] += 1
    if pred == 1:
        METRICS_STATE["fraud_predictions"] += 1
    else:
        METRICS_STATE["legit_predictions"] += 1
    METRICS_STATE["latencies_ms"].append(latency_ms)
    METRICS_STATE["recent_montos"].append(t.monto)
    METRICS_STATE["recent_horas"].append(t.hora)
    METRICS_STATE["recent_pais_riesgoso"].append(t.pais_riesgoso)

    input_fingerprint = hashlib.sha256(
        f"{t.monto}:{t.hora}:{t.pais_riesgoso}".encode("utf-8")
    ).hexdigest()[:12]

    audit_record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "transaction_id": t.transaction_id or f"txn-{request_id[:8]}",
        "environment": ENVIRONMENT,
        "model_version": model_metadata["model_version"],
        "artifact_sha256": model_metadata["artifact_sha256"][:12],
        "input_fingerprint": input_fingerprint,
        "features_summary": {"monto": t.monto, "hora": t.hora, "pais_riesgoso": t.pais_riesgoso},
        "probability": round(prob, 4),
        "threshold_applied": umbral,
        "prediction": pred,
        "decision": "FRAUD_ALERT" if pred == 1 else "APPROVED",
        "risk_factors": factores,
        "latency_ms": latency_ms,
    }
    registrar_auditoria(audit_record)

    return {
        "request_id": request_id,
        "transaction_id": audit_record["transaction_id"],
        "prediccion": pred,
        "resultado": "Fraude" if pred == 1 else "Legítima",
        "probabilidad_fraude": round(prob, 4),
        "nivel_riesgo": nivel_riesgo,
        "umbral_referencia": umbral,
        "factores_clave": factores,
        "modelo_version": model_metadata["model_version"],
        "latencia_ms": latency_ms,
    }


@app.get("/")
def inicio():
    return {
        "servicio": APP_NAME,
        "version_api": APP_VERSION,
        "ambiente": ENVIRONMENT,
        "modelo_activo": model_metadata["model_version"],
        "documentacion": "/docs",
        "endpoints_operativos": ["/health", "/model/info", "/metrics", "/predict", "/predict/batch", "/audit/recent"],
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "environment": ENVIRONMENT,
        "modelo_cargado": modelo is not None,
        "modelo_version": model_metadata["model_version"],
        "artifact_sha256": model_metadata["artifact_sha256"][:12],
    }


@app.get("/model/info")
def model_info():
    return model_metadata


@app.get("/metrics")
def metrics():
    latencies = list(METRICS_STATE["latencies_ms"])
    montos = list(METRICS_STATE["recent_montos"])
    baseline = model_metadata["baseline_feature_stats"]

    p50 = round(float(np.percentile(latencies, 50)), 3) if latencies else 0.0
    p95 = round(float(np.percentile(latencies, 95)), 3) if latencies else 0.0
    avg_monto = round(float(np.mean(montos)), 2) if montos else baseline["monto_mean"]
    drift_delta = round(abs(avg_monto - baseline["monto_mean"]) / baseline["monto_mean"], 4)
    drift_alert = bool(montos and (avg_monto > DRIFT_MONTO_MEAN_WARN or drift_delta > 0.25))

    total = METRICS_STATE["total_requests"]
    fraud_rate = round(METRICS_STATE["fraud_predictions"] / total, 4) if total > 0 else 0.0

    return {
        "service": APP_NAME,
        "environment": ENVIRONMENT,
        "model_version": model_metadata["model_version"],
        "traffic": {
            "total_predictions": total,
            "fraud_alerts": METRICS_STATE["fraud_predictions"],
            "approved": METRICS_STATE["legit_predictions"],
            "observed_fraud_rate": fraud_rate,
            "baseline_fraud_rate": baseline["fraud_base_rate"],
        },
        "slo_latency": {
            "target_p95_ms": LATENCY_SLO_MS,
            "p50_ms": p50,
            "p95_ms": p95,
            "slo_compliant": p95 <= LATENCY_SLO_MS,
        },
        "data_drift_monitor": {
            "baseline_monto_mean": baseline["monto_mean"],
            "observed_monto_mean": avg_monto,
            "relative_shift": drift_delta,
            "drift_alert": drift_alert,
            "recommendation": "Reentrenar o recalibrar umbral" if drift_alert else "Distribución estable dentro de línea base",
        },
    }


@app.get("/audit/recent")
def audit_recent(limit: int = 10):
    if not AUDIT_LOG_PATH.exists():
        return {"records": []}
    lines = AUDIT_LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
    recent = [json.loads(line) for line in lines[-max(1, min(limit, 100)):]]
    return {"total_logged": len(lines), "returned": len(recent), "records": recent}


@app.post("/predict")
def predecir(transaccion: Transaccion, request: Request):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    try:
        return evaluar_una_transaccion(transaccion, request_id)
    except Exception as exc:
        METRICS_STATE["errors"] += 1
        raise HTTPException(status_code=500, detail=f"Error en inferencia: {exc}")


@app.post("/predict/batch")
def predecir_lote(lote: LoteTransacciones, request: Request):
    batch_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    resultados = [
        evaluar_una_transaccion(t, f"{batch_id}-{idx}")
        for idx, t in enumerate(lote.transacciones)
    ]
    alertas = sum(1 for r in resultados if r["prediccion"] == 1)
    return {
        "batch_id": batch_id,
        "total": len(resultados),
        "alertas_fraude": alertas,
        "tasa_alerta": round(alertas / len(resultados), 4),
        "resultados": resultados,
    }
