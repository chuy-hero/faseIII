# Checklist de Evidencias Reales a Capturar en tu Máquina

1. `01_entrenamiento_registry.png`: Salida de `python backend/modelo_fraude.py` mostrando F1=0.9877 y ROC-AUC=0.9845.
2. `02_pytest_passed.png`: Salida de `PYTHONPATH=. pytest tests/ -v` con las 8 pruebas aprobadas.
3. `03_api_docs_y_metrics.png`: Capturas de `http://localhost:8000/docs`, `/metrics` y `/audit/recent`.
4. `04_frontend_inferencia.png`: Captura de la interfaz web mostrando Request ID, umbral 0.45 y factores explicativos.
5. `05_github_actions_pipeline.png`: Captura de la ejecución en verde de los 3 jobs en GitHub Actions.
