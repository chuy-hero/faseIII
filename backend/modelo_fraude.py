"""Pipeline reproducible de entrenamiento, validación, versionado y registro de modelo."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import pickle
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

try:
    from .config import (
        BASE_DIR,
        DATASET_SIZE,
        DECISION_THRESHOLD,
        MIN_F1_GATE,
        MIN_ROC_AUC_GATE,
        RANDOM_SEED,
        REGISTRY_DIR,
    )
except ImportError:
    from config import (
        BASE_DIR,
        DATASET_SIZE,
        DECISION_THRESHOLD,
        MIN_F1_GATE,
        MIN_ROC_AUC_GATE,
        RANDOM_SEED,
        REGISTRY_DIR,
    )

ACTIVE_MODEL_PATH = BASE_DIR / "model.pkl"
ACTIVE_METADATA_PATH = BASE_DIR / "model_metadata.json"


def ingenieria_caracteristicas(monto: np.ndarray, hora: np.ndarray, pais_riesgoso: np.ndarray) -> np.ndarray:
    """Enriquece las 3 variables base con señales de riesgo horario e interacción."""
    es_madrugada = (hora < 6.0).astype(float)
    ratio_monto_alto = (monto / 800.0).astype(float)
    interaccion_nocturna = es_madrugada * ratio_monto_alto
    return np.column_stack([
        monto,
        hora,
        pais_riesgoso,
        es_madrugada,
        ratio_monto_alto,
        interaccion_nocturna,
    ])


def crear_datos(n: int = DATASET_SIZE, seed: int = RANDOM_SEED):
    """Genera dataset sintético reproducible con ruido controlado (1.5%)."""
    rng = np.random.default_rng(seed)
    monto = rng.uniform(1, 1200, n)
    hora = rng.uniform(0, 24, n)
    pais_riesgoso = rng.binomial(1, 0.22, n)

    fraude = (
        (monto > 800)
        | (pais_riesgoso == 1)
        | ((hora < 6) & (monto > 500))
    ).astype(int)

    ruido = rng.binomial(1, 0.015, n)
    y = np.bitwise_xor(fraude, ruido)

    X = ingenieria_caracteristicas(monto, hora, pais_riesgoso)
    dataset_hash = hashlib.sha256(X.tobytes() + y.tobytes()).hexdigest()[:16]
    return X, y, dataset_hash


def evaluar_umbral(y_true: np.ndarray, y_proba: np.ndarray, threshold: float) -> dict:
    """Calcula métricas de clasificación y costo operativo estimado (FN=$150, FP=$15)."""
    y_pred = (y_proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
    costo_operativo = float(fn * 150.0 + fp * 15.0)
    return {
        "threshold": round(threshold, 3),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_proba)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "estimated_operational_cost_usd": costo_operativo,
    }


def entrenar_y_registrar(version: str = "v2.0.0", threshold: float = DECISION_THRESHOLD) -> dict:
    """Entrena el modelo, ejecuta Quality Gates y registra artefacto inmutable."""
    X, y, dataset_hash = crear_datos()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=RANDOM_SEED, stratify=y
    )

    modelo = RandomForestClassifier(
        n_estimators=200,
        max_depth=10,
        min_samples_leaf=2,
        random_state=RANDOM_SEED,
        class_weight="balanced",
        n_jobs=-1,
    )
    modelo.fit(X_train, y_train)

    y_proba = modelo.predict_proba(X_test)[:, 1]
    metricas_default = evaluar_umbral(y_test, y_proba, 0.50)
    metricas_optimizadas = evaluar_umbral(y_test, y_proba, threshold)

    if metricas_optimizadas["f1_score"] < MIN_F1_GATE:
        raise ValueError(f"Quality Gate fallido: F1={metricas_optimizadas['f1_score']} < {MIN_F1_GATE}")
    if metricas_optimizadas["roc_auc"] < MIN_ROC_AUC_GATE:
        raise ValueError(f"Quality Gate fallido: ROC-AUC={metricas_optimizadas['roc_auc']} < {MIN_ROC_AUC_GATE}")

    baseline_stats = {
        "monto_mean": round(float(np.mean(X_train[:, 0])), 4),
        "monto_std": round(float(np.std(X_train[:, 0])), 4),
        "hora_mean": round(float(np.mean(X_train[:, 1])), 4),
        "pais_riesgoso_rate": round(float(np.mean(X_train[:, 2])), 4),
        "fraud_base_rate": round(float(np.mean(y_train)), 4),
    }

    model_bytes = pickle.dumps(modelo)
    model_sha256 = hashlib.sha256(model_bytes).hexdigest()

    metadata = {
        "model_name": "fraud_random_forest",
        "model_version": version,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_hash": dataset_hash,
        "dataset_rows": int(len(X)),
        "features": [
            "monto",
            "hora",
            "pais_riesgoso",
            "es_madrugada",
            "ratio_monto_alto",
            "interaccion_nocturna",
        ],
        "hyperparameters": {
            "n_estimators": 200,
            "max_depth": 10,
            "min_samples_leaf": 2,
            "class_weight": "balanced",
            "random_state": RANDOM_SEED,
        },
        "decision_threshold": threshold,
        "baseline_comparison_threshold_0_50": metricas_default,
        "production_metrics": metricas_optimizadas,
        "baseline_feature_stats": baseline_stats,
        "artifact_sha256": model_sha256,
        "status": "promoted_to_production",
    }

    ACTIVE_MODEL_PATH.write_bytes(model_bytes)
    ACTIVE_METADATA_PATH.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    (REGISTRY_DIR / f"model_{version}.pkl").write_bytes(model_bytes)
    (REGISTRY_DIR / f"metadata_{version}.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"[MLOps Registry] Modelo {version} entrenado, validado y promovido.")
    print(f"F1-Score: {metricas_optimizadas['f1_score']} | ROC-AUC: {metricas_optimizadas['roc_auc']} | Costo est.: ${metricas_optimizadas['estimated_operational_cost_usd']}")
    return metadata


if __name__ == "__main__":
    entrenar_y_registrar()
