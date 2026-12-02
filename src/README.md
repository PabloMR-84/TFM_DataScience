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
│   ├── models_gold.py      # Modelo en estrella, festivos, matriz OD y df_gold (Capa Gold)
│   └── cli.py              # Orquestador programático (run_etl_pipeline) y CLI (smartrebalance-etl)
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
├── routing/                # Motor prescriptivo de optimización de rutas CVRPPD (Google OR-Tools)
│   ├── __init__.py         # Exportaciones públicas del subpaquete routing
│   ├── config.py           # Parámetros de flota (6 vans, 22 plazas, 90 min) y base de Cogullada
│   ├── schemas.py          # Contratos Pydantic (VehicleState, RouteStop, VehicleRoute, RoutePlan)
│   ├── network.py          # Matriz OD (276x276) y conexión viaria Dijkstra con el garaje (OSMnx)
│   ├── demand.py           # Umbrales dinámicos (metadata.json), demanda neta por tau_mode y drop_penalty
│   ├── solver.py           # Solver CVRPPD con orígenes reales y aproximación desacoplada de 90 min
│   ├── export.py           # Persistencia JSON (route_plan, fleet_state) y mapa interactivo Folium
│   └── cli.py              # Orquestación de ciclo único y punto de entrada CLI (smartrebalance-route)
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
* **`cli.py`:** Expone `run_etl_pipeline()` para invocación programática desde otros scripts u orquestadores y la interfaz de línea de comandos registrada como `smartrebalance-etl` en `pyproject.toml`, soportando tanto ejecución interactiva como 100 % desatendida mediante *flags* (`--auto-confirm`, `--sync-github`, `--no-force-download`, `--no-rebuild-routing-matrix`).

### 2. `modeling` (Machine Learning en Producción)
Encargado de la preparación de *features*, el entrenamiento trazable, la calibración de alertas y la inferencia *batch* del modelo campeón (**LightGBM**):
* **`features.py`:** Pipeline determinista compartido entre entrenamiento e inferencia para evitar *training-serving skew*. Define los umbrales reales de negocio (`OCCUPANCY_LOW_THRESHOLD = 0.20`, `OCCUPANCY_HIGH_THRESHOLD = 0.80`) y los umbrales de respaldo por horizonte (`SATURATION_ALERT_THRESHOLDS` y `get_saturation_alert_threshold`). Incluye preparación de observaciones reales (`prepare_observed_base`), construcción de *targets* multi-horizonte (`add_multihorizon_targets`), retardos estrictos y *proxy* de furgonetas (`add_lag_and_rolling_features`), perfil basal causal (`add_causal_historical_profile`), calendario cíclico (`add_calendar_and_horizon_features`) y alineación de categorías (`align_tree_features`).
* **`train.py`:** Calcula las huellas **SHA-256** de los datos de entrada (`compute_file_sha256`), aplica partición cronológica con embargo de $3\text{ h } 10\text{ min}$ (`temporal_split_with_embargo`), entrena los tres modelos `LGBMRegressor` con los hiperparámetros optimizados, calibra dinámicamente sobre `df_val` los umbrales de alerta de saturación (`calibrate_saturation_threshold`), evalúa en Validación y Test frente al *baseline* Naive (`evaluate_predictions`) y guarda los artefactos `.joblib`, `metadata.json` y el historial acumulativo `training_history.jsonl` en `models/` registrando rutas relativas portables (`data/gold`, `data/snapshots_train/<run_id>`).
* **`predict.py`:** Carga los modelos serializados, las categorías y los umbrales calibrados (`occupancy_thresholds`) guardados en `metadata.json`, reconstruye la matriz de características sobre `data/gold/` y exporta las predicciones continuas recortadas a $[0, 1]$ (`pred_lgbm_{h}h`) junto con las banderas binarias de alerta (`pred_empty_{h}h`, `pred_sat_{h}h`) en `data/predictions/predictions_lgbm.parquet`.

### 3. `agent` (Agente LLM Autónomo de Regulación de $\tau_{\text{mode}}$)
Encargado de determinar de forma autónoma el parámetro de temperatura operativa $\tau_{\text{mode}} \in [0, 1]$ y el horizonte prioritario antes de cada ciclo de optimización de rutas de 90 minutos, cubriendo el punto ciego meteorológico de LightGBM y los colapsos repentinos de red:
* **`schemas.py`:** Define el contrato de salida validado con **Pydantic** (`DecisionTau`), el diccionario de códigos meteorológicos `WMO_CODES`, las coordenadas de Zaragoza y el `SYSTEM_PROMPT_TAU` que gobierna los regímenes **Reactivo**, **Híbrido** y **Predictivo**.
* **`tools.py`:** Construye las herramientas `@tool` inyectables (`build_agent_tools`): `consultar_estado_red_bizi` (resumen en tiempo real y alertas previstas sobre el Parquet de predicciones) y `consultar_meteorologia_zaragoza` (consulta a Open-Meteo con selección automática entre API *Archive* y *Forecast*).
* **`graph.py`:** Ensambla el grafo `StateGraph` de LangGraph (`build_tau_agent`) usando `gemini-3.5-flash-lite` con respaldo automático hacia `gemini-3.5-flash`, expone el punto de entrada `decidir_tau()` (con soporte para reutilizar un grafo precompilado vía `agent_app`), integra la red de seguridad determinista (`calcular_fallback_determinista`) y registra cada ejecución en formato JSON Lines (`logs/agent_decisions.jsonl`) para trazabilidad LLMOps.
* **`cli.py`:** Interfaz de línea de comandos registrada como `smartrebalance-agent` en `pyproject.toml` para lanzar decisiones puntuales desde terminal con `--timestamp`, `--predictions-path`, `--contexto` y `--log-path`.

### 4. `routing` (Motor Prescriptivo de Optimización de Rutas CVRPPD)
Encargado de traducir el estado actual de la red, las predicciones multi-horizonte y la regulación de $\tau_{\text{mode}}$ en hojas de ruta óptimas para la flota real de Zaragoza (**6 furgonetas**, **22 plazas**, techo operativo de **90 minutos** entre paradas y `6 min` de maniobra por parada):
* **`config.py`:** Centraliza las rutas por defecto (`data/predictions/`, `data/gold/`, `data/routes/`), los parámetros físicos de la flota (`NUM_VEHICLES = 6`, `VEHICLE_CAPACITY = 22`, `INITIAL_LOAD = 11`, `MAX_ROUTE_DURATION_MIN = 90`, `SERVICE_TIME_MIN = 6`), las coordenadas de la base logística (**Carretera de Cogullada, 20, naves 5-6**) y los umbrales de respaldo.
* **`schemas.py`:** Define los contratos estrictos en **Pydantic** (`VehicleState`, `RouteStop`, `VehicleRoute`, `RoutePlanKPIs` y `RoutePlan`) para garantizar tipado y trazabilidad entre el optimizador, la exportación y el futuro orquestador operativo.
* **`network.py`:** Carga la matriz viaria origen-destino `dim_station_distances.parquet` (`276 × 276`) y conecta mediante Dijkstra sobre `zaragoza_drive.graphml` (OSMnx, con respaldo automático Haversine) los tiempos y distancias reales desde y hacia el garaje de Cogullada (`load_road_network`, `RoadNetwork`).
* **`demand.py`:** Lee dinámicamente los umbrales de saturación calibrados desde `models/lgbm_v1/metadata.json` (`load_saturation_thresholds`), excluye estaciones *offline*, calcula la ocupación efectiva ponderada por $\tau_{\text{mode}}$ y horizonte, obtiene la criticidad histórica estrictamente causal y asigna la demanda neta (`PICKUP`/`DROPOFF`) y el `drop_penalty` (`build_station_demands`).
* **`solver.py`:** Implementa el modelo **CVRPPD** en **Google OR-Tools** (`solve_cvrppd`) con orígenes heterogéneos reales (`depot`, `fleet_state` o `virtual`), regreso a base opcional (`return_to_base`) y doble *callback* para optimizar el trayecto inicial de aproximación dentro de la función objetivo pero mantener el techo estricto de `90 min` reservado a la ruta operativa entre paradas.
* **`export.py`:** Persiste el plan completo en JSON (`save_route_plan_json`), el estado final de las 6 furgonetas (`save_fleet_state_json`, `load_fleet_state_json`) para encadenar futuros ciclos y genera el mapa interactivo en **Folium** (`export_routes_map_html`) con línea discontinua para aproximación/regreso y línea continua calle a calle para la ruta.
* **`cli.py`:** Expone `run_single_cycle()` y la interfaz de línea de comandos registrada como `smartrebalance-route` en `pyproject.toml`, conectando el agente LLM (u *override* manual vía `--tau-mode`) con la resolución de rutas y la exportación de artefactos.

---

## 💻 Uso como Paquete Python

Tras ejecutar `pip install -e .` desde la raíz del proyecto (`TFM/`), cualquier módulo puede importarse directamente sin manipular `sys.path`:

```python
from pathlib import Path
from etl.cli import run_etl_pipeline
from etl.config import GOLD_DIR
from modeling.features import build_feature_matrix
from modeling.train import train_and_save_models
from modeling.predict import run_batch_inference
from agent import decidir_tau
from routing import run_single_cycle
```