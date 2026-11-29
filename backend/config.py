"""Configuración centralizada y parámetros operativos del sistema MLOps."""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
REGISTRY_DIR = PROJECT_ROOT / "models" / "registry"
MONITORING_DIR = PROJECT_ROOT / "monitoring"

APP_NAME = os.getenv("APP_NAME", "FraudGuard MLOps API")
APP_VERSION = os.getenv("APP_VERSION", "2.0.0")
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Semillas y tamaño de datos reproducibles
RANDOM_SEED = int(os.getenv("RANDOM_SEED", "42"))
DATASET_SIZE = int(os.getenv("DATASET_SIZE", "5000"))

# Umbrales de decisión (optimización costo-beneficio) y Quality Gates
DECISION_THRESHOLD = float(os.getenv("DECISION_THRESHOLD", "0.45"))
HIGH_RISK_THRESHOLD = float(os.getenv("HIGH_RISK_THRESHOLD", "0.75"))
MIN_F1_GATE = float(os.getenv("MIN_F1_GATE", "0.92"))
MIN_ROC_AUC_GATE = float(os.getenv("MIN_ROC_AUC_GATE", "0.97"))

# Umbrales de observabilidad, SLO y Data Drift
DRIFT_MONTO_MEAN_WARN = float(os.getenv("DRIFT_MONTO_MEAN_WARN", "620.0"))
LATENCY_SLO_MS = float(os.getenv("LATENCY_SLO_MS", "50.0"))
