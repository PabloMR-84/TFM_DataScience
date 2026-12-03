# Guía de Contribución — SmartRebalance ZGZ

Gracias por contribuir al desarrollo de **SmartRebalance ZGZ**. Para mantener la integridad de los pipelines (ETL, ML, Agente LLM, optimización de rutas y despacho), la trazabilidad de datos y la reproducibilidad del proyecto, sigue estas pautas antes de enviar cambios.

## 1. Flujo de Trabajo con Git

- **`main`:** Rama estable de producción. Contiene las entregas validadas y el *workflow* automático de captura cada 10 minutos (`data/raw/historical/*.parquet`). No hagas *commits* directos sobre `main`.
- **`develop`:** Rama de integración para nuevas funcionalidades y correcciones.
- Crea siempre una rama específica a partir de `develop` (`feature/nombre-funcion` o `fix/descripcion-breve`) y abre un **Pull Request** hacia `develop` una vez verificada la ejecución completa.
- Utiliza mensajes de *commit* descriptivos siguiendo [Conventional Commits](https://www.conventionalcommits.org/es/) (`feat:`, `fix:`, `docs:`, `refactor:`).
- Registra los cambios relevantes bajo el bloque `## [Unreleased]` de `CHANGELOG.md` siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Semantic Versioning](https://semver.org/lang/es/).

## 2. Arquitectura Modular (`src/`, `scripts/` y `app/`)

El repositorio sigue un estándar *src-layout* instalable en modo editable (`pip install -e ".[app]"`). Mantén los lanzadores de `scripts/` libres de lógica de negocio y ubica cada cambio en su paquete correspondiente:

- **`src/etl/`:** Pipeline Medallón (*Bronze -> Silver -> Gold*), sincronización con GitHub/API (`io.py`), limpieza (`cleaning.py`), modelo estrella y red viaria OSMnx (`models_gold.py`), utilidades horarias (`utils.py`) y CLI (`cli.py` → `smartrebalance-etl`).
- **`src/modeling/`:** Ingeniería de características compartida (`features.py`), entrenamiento multi-horizonte LightGBM con trazabilidad SHA-256, embargo y calibración de umbrales (`train.py` → `smartrebalance-train`) e inferencia *batch* desacoplada (`predict.py` → `smartrebalance-predict`).
- **`src/agent/`:** Agente autónomo en LangGraph + Google Gemini para regular $\tau_{\text{mode}}$ (`graph.py`, `tools.py`, `schemas.py`, `cli.py` → `smartrebalance-agent`), con *fallback* determinista y trazabilidad LLMOps en `logs/agent_decisions.jsonl`.
- **`src/routing/`:** Motor prescriptivo CVRPPD en Google OR-Tools (`solver.py`), demanda en cascada de 3 niveles (`demand.py`), calendario de turnos continuos de 8 horas (`shifts.py`), red viaria desde Cogullada (`network.py`), contratos Pydantic (`schemas.py`), exportación JSON/Folium (`export.py`) y CLI (`cli.py` → `smartrebalance-route`).
- **`src/orchestration/`:** Orquestador *end-to-end* de despacho de flota en bloque (`dispatch.py` → `smartrebalance-dispatch`), continuidad mediante `fleet_state.json` y trazabilidad acumulativa en `fleet_history.jsonl`.
- **`scripts/`:** Envoltorios ejecutables ligeros (`main_BBDD.py`, `train_model.py`, `predict_model.py`, `plan_routes.py`, `run_dispatch.py`).
- **`app/` y `.streamlit/`:** Frontal operativo interactivo en Streamlit (`streamlit_app.py`, `backend.py`, `views/`). Toda comunicación con `src/` debe pasar exclusivamente por `app/backend.py` (sin `subprocess` y siempre con `auto_confirm=True`).

## 3. Reglas Técnicas y Calidad de Datos

1. **Cero fuga temporal (*No Data Leakage*):** Ninguna variable agregada o futura puede cruzarse con capturas pasadas sin verificar `available_at <= timestamp`. En entrenamiento, respeta siempre la partición cronológica con ventana de embargo de `190 min` (`3 h 10 min`).
2. **Conservación de nulos reales:** Usa tipos anulables de Pandas (`Int64`, `float64` con `NaN`) para valores desconocidos o anteriores a la ventana de disponibilidad; nunca imputes `0` de forma silenciosa en métricas observadas.
3. **Estandarización horaria:** Todas las marcas temporales deben procesarse mediante `safe_local_timestamp()` en zona horaria `Europe/Madrid`.
4. **Resiliencia y contratos:** Cualquier cambio en la salida del agente LLM o del motor de rutas debe mantener la validación estricta con **Pydantic** (`DecisionTau`, `RoutePlan`) y garantizar que el *fallback* determinista no bloquee nunca a OR-Tools.
5. **Verificación previa al Pull Request:**
   - Si modificas ETL: ejecuta `python scripts/main_BBDD.py` (o `smartrebalance-etl`) en modo local reutilizando caché de Bronze y comprueba que las auditorías de cardinalidad y cobertura finalizan sin errores.
   - Si modificas rutas, agente u orquestación: lanza una prueba aislada en `data/routes_test/` (`python scripts/run_dispatch.py --output-dir data/routes_test --clean-output --skip-etl --skip-predict`) sin alterar los artefactos de producción.
   - Si modificas el frontal web: valida el arranque limpio con `streamlit run app/streamlit_app.py`.
6. **Seguridad y archivos ignorados:** Nunca subas archivos `.env` (`BIZI_API_KEY`, `GEMINI_API_KEY`), `.streamlit/secrets.toml`, binarios de modelos (`*.joblib`, `*.pkl`), logs (`logs/`) ni artefactos generados en `data/silver/`, `data/gold/`, `data/predictions/`, `data/routes*/` o `data/snapshots_train/`.