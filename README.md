# FraudGuard MLOps · Pipeline Automatizado de Detección de Fraude (Fase III)


Solución de inteligencia artificial lista para producción con prácticas de **MLOps**, **GitOps**, versionado inmutable de artefactos, auditoría JSONL, observabilidad de SLO y monitoreo de *Data Drift*.

## 1. Evolución arquitectónica frente a Fase III

| Dimensión | Fase III (Base) | Fase IV (Producción MLOps / GitOps) |
| :--- | :--- | :--- |
| **Variables (Features)** | 3 variables crudas (`monto`, `hora`, `pais_riesgoso`) | 6 variables con ingeniería de riesgo (`es_madrugada`, `ratio_monto_alto`, `interaccion_nocturna`) |
| **Gobierno del Modelo** | `model.pkl` estático sin trazabilidad | `models/registry/` versionado con SHA-256, fecha UTC, hash de dataset y Quality Gates (`F1 >= 0.92`, `ROC-AUC >= 0.97`) |
| **Optimización de Negocio** | Umbral fijo `0.50` / referencia `0.70` | Umbral optimizado `0.45` basado en matriz de costos ($150 FN vs $15 FP), logrando `Recall = 99.08%` y `F1 = 98.77%` |
| **Observabilidad y Auditoría** | `/health` básico | `/model/info`, `/metrics` (SLO `p95 <= 50ms` y *Data Drift*) y `/audit/recent` con bitácora JSONL |
| **CI/CD & GitOps** | Build simple | Pipeline de 3 etapas (CI + Quality Gates, Smoke Test Docker y actualización declarativa en `gitops/overlays/production/`) |

## 2. Estructura del repositorio

```text
FraudGuard_MLOps_FaseIII/
├── .github/workflows/ci-cd.yml             # Pipeline automatizado MLOps + GitOps
├── backend/
│   ├── config.py                           # Parámetros y umbrales centralizados
│   ├── modelo_fraude.py                    # Entrenamiento reproducible, validación y registro
│   ├── app.py                              # API REST con auditoría JSONL y monitoreo de drift
│   ├── model.pkl                           # Modelo Random Forest v2.0.0 serializado
│   ├── model_metadata.json                 # Metadatos, métricas y baseline de drift
│   └── requirements.txt
├── frontend/                               # Interfaz web con trazabilidad de Request ID y factores
├── gitops/overlays/                        # Manifiestos declarativos Kubernetes (staging y production)
├── models/registry/                        # Registro inmutable de versiones de modelos
├── monitoring/audit_predictions.jsonl      # Registro inmutable de auditoría de inferencias
├── tests/test_api.py                       # Suite automatizada de 8 pruebas (API, datos, regresión, drift)
├── docs/                                   # Guías para documentos PDF de entrega y entrevista
├── evidencias/                             # Bitácoras y guías de captura
├── Dockerfile
└── docker-compose.yml
```

## 3. Ejecución local

```bash
python -m venv .venv
source .venv/bin/activate   # En Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt pytest httpx

# 1. Entrenar, validar Quality Gates y registrar modelo v2.0.0
python backend/modelo_fraude.py

# 2. Ejecutar suite de pruebas automatizadas
set PYTHONPATH=. && python -m pytest tests/ -v

# 3. Levantar API MLOps
python -m uvicorn backend.app:app --reload
```

En otra terminal, sirve el frontend:
```bash
python -m http.server 5500 --directory frontend
```
