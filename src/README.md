# 🧩 Código Fuente Empaquetado (`src/`)

Este directorio aloja la lógica reutilizable del proyecto **SmartRebalance ZGZ**, organizada bajo el estándar ***src-layout*** y empaquetada mediante `pyproject.toml`.

El código de esta carpeta no está pensado para ejecutarse directamente como scripts sueltos, sino para ser importado de forma limpia desde `scripts/`, `notebooks/` o los *entry points* CLI una vez instalado el paquete en modo editable (`pip install -e .`).

## 🗂️ Estructura de Paquetes

```text
src/
├── etl/                    # Pipeline de ingeniería de datos (Bronze -> Silver -> Gold)
│   ├── __init__.py         # Exportaciones públicas del subpaquete etl
│   ├── config.py           # Rutas del proyecto, variables de entorno, endpoints API y red viaria
│   ├── utils.py            # Utilidades de parseo, fechas (Europe/Madrid) y auditorías
│   ├── io.py               # Descarga/caché de API, grafo OSMnx y persistencia en disco
│   ├── cleaning.py         # Saneamiento, validaciones físicas y mapeo viario (Capa Silver)
│   └── models_gold.py      # Modelo en estrella, festivos, matriz OD y df_gold (Capa Gold)
│
├── modeling/               # Pipeline de Machine Learning multi-horizonte (+1h, +2h, +3h)
│   ├── __init__.py         # Exportaciones públicas del subpaquete modeling
│   ├── features.py         # Ingeniería de características compartida y umbrales de ocupación
│   ├── train.py            # Partición con embargo (3h 10m), SHA-256, calibración en Val y métricas
│   └── predict.py          # Inferencia batch desacoplada y alertas binarias calibradas
│
├── agent/                  # Agente LLM autónomo regulador de tau_mode (LangGraph + Gemini)
│   ├── __init__.py         # Exportaciones públicas del subpaquete agent
│   ├── schemas.py          # Contrato Pydantic (DecisionTau), códigos WMO y System Prompt
│   ├── tools.py            # Herramientas @tool (Red Bizi sobre Parquet y Open-Meteo)
│   ├── graph.py            # Grafo LangGraph, fallback determinista y trazabilidad LLMOps
│   └── cli.py              # Punto de entrada CLI (smartrebalance-agent)
│
└── README.md               # Documentación de la arquitectura de código fuente
```

---

## 📦 Detalle de los Subpaquetes

### 1. `etl` (Ingeniería de Datos)
Encargado de transformar las lecturas crudas de DatosBizi, los festivos oficiales y la red viaria de Zaragoza en un modelo dimensional limpio y libre de fuga temporal:
* **`config.py`:** Centraliza la resolución de rutas (`ROOT_DIR`, `RAW_DIR`, `SILVER_DIR`, `GOLD_DIR`), la lectura de `BIZI_API_KEY` desde `.env`, los *endpoints* de la API y los parámetros de red viaria (`ROAD_NETWORK_PLACE`, `URBAN_SPEED_FACTOR = 0.70`).
* **`utils.py`:** Contiene utilidades de soporte para parseo seguro de JSON, conversión estricta de marcas temporales a `Europe/Madrid`, auditoría de cardinalidad en cruces (`auditar_merge`) y cálculo de cobertura del *scheduler* (`evaluar_cobertura_scheduler`).
* **`io.py`:** Gestiona la ingesta desde la API de DatosBizi (con respaldo automático en modo *offline*), la sincronización independiente del histórico Parquet desde GitHub, la descarga/caché del grafo viario de Zaragoza (`get_road_network_raw`, `resolve_routing_matrix_mode`) y la lectura/escritura preservando artefactos estáticos en Silver y Gold.
* **`cleaning.py`:** Construye la Capa Silver aplicando estandarización a `snake_case`, preservación de nulos con `Int64`, validación de rangos físicos, deduplicación por `(station_id, timestamp)` y mapeo de estaciones al componente fuertemente conexo del callejero (`clean_road_network_nodes`).
* **`models_gold.py`:** Construye la Capa Gold (`dim_stations`, `dim_calendar`, `dim_patterns`, `dim_station_distances`, `fact_station_snapshots` y `df_gold`), calcula la matriz origen-destino real con Dijkstra (`build_dim_station_distances`), integra los festivos de Nager.Date (`ES-AR`) y Zaragoza, aplica cruces `merge_asof` hacia atrás (`available_at <= timestamp`) y aísla los registros de *Cold Start*.

### 2. `modeling` (Machine Learning en Producción)
Encargado de la preparación de *features*, el entrenamiento trazable, la calibración de alertas y la inferencia *batch* del modelo campeón (**LightGBM**):
* **`features.py`:** Pipeline determinista compartido entre entrenamiento e inferencia para evitar *training-serving skew*. Define los umbrales reales de negocio (`OCCUPANCY_LOW_THRESHOLD = 0.20`, `OCCUPANCY_HIGH_THRESHOLD = 0.80`) y los umbrales de respaldo por horizonte (`SATURATION_ALERT_THRESHOLDS` y `get_saturation_alert_threshold`). Incluye preparación de observaciones reales (`prepare_observed_base`), construcción de *targets* multi-horizonte (`add_multihorizon_targets`), retardos estrictos y *proxy* de furgonetas (`add_lag_and_rolling_features`), perfil basal causal (`add_causal_historical_profile`), calendario cíclico (`add_calendar_and_horizon_features`) y alineación de categorías (`align_tree_features`).
* **`train.py`:** Calcula las huellas **SHA-256** de los datos de entrada (`compute_file_sha256`), aplica partición cronológica con embargo de $3\text{ h } 10\text{ min}$ (`temporal_split_with_embargo`), entrena los tres modelos `LGBMRegressor` con los hiperparámetros optimizados, calibra dinámicamente sobre `df_val` los umbrales de alerta de saturación (`calibrate_saturation_threshold`), evalúa en Validación y Test frente al *baseline* Naive (`evaluate_predictions`) y guarda los artefactos `.joblib`, `metadata.json` y el historial acumulativo `training_history.jsonl` en `models/`.
* **`predict.py`:** Carga los modelos serializados, las categorías y los umbrales calibrados (`occupancy_thresholds`) guardados en `metadata.json`, reconstruye la matriz de características sobre `data/gold/` y exporta las predicciones continuas recortadas a $[0, 1]$ (`pred_lgbm_{h}h`) junto con las banderas binarias de alerta (`pred_empty_{h}h`, `pred_sat_{h}h`) en `data/predictions/predictions_lgbm.parquet`.

### 3. `agent` (Agente LLM Autónomo de Regulación de $\tau_{\text{mode}}$)
Encargado de determinar de forma autónoma el parámetro de temperatura operativa $\tau_{\text{mode}} \in [0, 1]$ y el horizonte prioritario antes de cada ciclo de optimización de rutas de 90 minutos, cubriendo el punto ciego meteorológico de LightGBM y los colapsos repentinos de red:
* **`schemas.py`:** Define el contrato de salida validado con **Pydantic** (`DecisionTau`), el diccionario de códigos meteorológicos `WMO_CODES`, las coordenadas de Zaragoza y el `SYSTEM_PROMPT_TAU` que gobierna los regímenes **Reactivo**, **Híbrido** y **Predictivo**.
* **`tools.py`:** Construye las herramientas `@tool` inyectables (`build_agent_tools`): `consultar_estado_red_bizi` (resumen en tiempo real y alertas previstas sobre el Parquet de predicciones) y `consultar_meteorologia_zaragoza` (consulta a Open-Meteo con selección automática entre API *Archive* y *Forecast*).
* **`graph.py`:** Ensambla el grafo `StateGraph` de LangGraph (`build_tau_agent`) usando `gemini-3.5-flash-lite` con respaldo automático hacia `gemini-3.5-flash`, expone el punto de entrada `decidir_tau()` (con soporte para reutilizar un grafo precompilado vía `agent_app`), integra la red de seguridad determinista (`calcular_fallback_determinista`) y registra cada ejecución en formato JSON Lines (`logs/agent_decisions.jsonl`) para trazabilidad LLMOps.
* **`cli.py`:** Interfaz de línea de comandos registrada como `smartrebalance-agent` en `pyproject.toml` para lanzar decisiones puntuales desde terminal con `--timestamp`, `--predictions-path`, `--contexto` y `--log-path`.

---

## 💻 Uso como Paquete Python

Tras ejecutar `pip install -e .` desde la raíz del proyecto (`TFM/`), cualquier módulo puede importarse directamente sin manipular `sys.path`:

```python
from pathlib import Path
from etl.config import GOLD_DIR
from modeling.features import build_feature_matrix
from modeling.train import train_and_save_models
from modeling.predict import run_batch_inference
from agent import decidir_tau
```