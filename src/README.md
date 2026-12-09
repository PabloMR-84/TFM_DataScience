# 🧩 Código Fuente Empaquetado (`src/`)

Este directorio aloja la lógica reutilizable del proyecto **SmartRebalance ZGZ**, organizada bajo el estándar ***src-layout*** y empaquetada mediante `pyproject.toml`.

El código de esta carpeta no está pensado para ejecutarse directamente como scripts sueltos, sino para ser importado de forma limpia desde `scripts/`, `notebooks/`, el frontal en Streamlit (`app/`) o los *entry points* CLI una vez instalado el paquete en modo editable (`pip install -e .`).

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
│   ├── retrain.py          # Reentrenamiento E2E (ETL -> Staging) y promoción Champion vs. Challenger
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
│   ├── config.py           # Parámetros de flota, base de Cogullada y umbrales de la cascada
│   ├── schemas.py          # Contratos Pydantic (VehicleState, RouteStop, VehicleRoute, RoutePlan)
│   ├── shifts.py           # Calendario de turnos continuos de 8h (sin turnos partidos)
│   ├── network.py          # Matriz OD (276x276) y conexión viaria Dijkstra con el garaje (OSMnx)
│   ├── demand.py           # Umbrales calibrados, política adaptativa en 3 niveles y drop_penalty
│   ├── solver.py           # Solver CVRPPD con orígenes reales y traslado inicial desacoplado de 90 min
│   ├── export.py           # Persistencia JSON (route_plan, fleet_state) y mapa Folium (Esri/IGN)
│   └── cli.py              # Orquestación de ciclo único, archivo diario YYYY-MM-DD/ y CLI
│
├── orchestration/          # Orquestación operativa end-to-end (coordina etl, modeling, agent y routing)
│   ├── __init__.py         # Exportaciones públicas del subpaquete orchestration
│   └── dispatch.py         # Despacho operativo en bloque (v1), trazabilidad JSONL y CLI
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
* **`cli.py`:** Expone `run_etl_pipeline()` para invocación programática y la interfaz CLI registrada como `smartrebalance-etl` en `pyproject.toml`, soportando ejecución interactiva o 100 % desatendida.

### 2. `modeling` (Machine Learning en Producción)
Encargado de la preparación de *features*, el entrenamiento trazable, el reentrenamiento con gobierno *Champion vs. Challenger*, la calibración de alertas y la inferencia *batch* del modelo campeón (**LightGBM**):
* **`features.py`:** Pipeline determinista compartido entre entrenamiento e inferencia para evitar *training-serving skew*. Filtra exclusivamente lecturas físicas observadas y válidas (`is_estimated == 0` y `occupancy_pct.notna()`), define los umbrales de negocio (`OCCUPANCY_LOW_THRESHOLD = 0.20`, `OCCUPANCY_HIGH_THRESHOLD = 0.80`) y los umbrales de respaldo por horizonte (`SATURATION_ALERT_THRESHOLDS`), junto con la generación de *targets*, retardos estrictos, perfil basal causal y calendario cíclico.
* **`train.py`:** Calcula las huellas **SHA-256** de los datos de entrada (`compute_file_sha256`), aplica partición cronológica con embargo de $3\text{ h } 10\text{ min}$ (`temporal_split_with_embargo`), entrena los tres modelos `LGBMRegressor`, calibra dinámicamente sobre `df_val` los umbrales de alerta de saturación (`calibrate_saturation_threshold`), evalúa frente al *baseline* Naive y persiste artefactos `.joblib`, `metadata.json`, *snapshot* local y `training_history.jsonl`.
* **`retrain.py`:** Orquestador *end-to-end* de reentrenamiento y promoción condicional (`run_retrain_and_promote()`, CLI `smartrebalance-retrain`):
  1. Invoca `run_etl_pipeline()` en modo desatendido para sincronizar `data/raw/historical/` desde GitHub y reconstruir la capa Gold (reutilizando por defecto la caché de APIs y `dim_station_distances.parquet`).
  2. Entrena un modelo **Challenger** aislado en `models/lgbm_candidate/`.
  3. Evalúa el **Champion** actual (`models/lgbm_v1/`) y el **Challenger** exactamente sobre el mismo `df_test` reciente.
  4. Promueve el *Challenger* solo si mejora el **MAE ponderado** (`+1h`: 50 %, `+2h`: 35 %, `+3h`: 15 %) por encima de `--min-improvement` (por defecto `0.0005`), archivando el *Champion* previo en `models/archive/` y registrando siempre el veredicto (`PROMOTED` / `REJECTED` / `INITIAL_CHAMPION`) en `models/lgbm_v1/training_history.jsonl`.
* **`predict.py`:** Carga los modelos serializados, las categorías y los umbrales calibrados desde `metadata.json`, reconstruye la matriz de características sobre `data/gold/` y exporta las predicciones continuas (`pred_lgbm_{h}h`) y banderas binarias (`pred_empty_{h}h`, `pred_sat_{h}h`) en `data/predictions/predictions_lgbm.parquet`.

### 3. `agent` (Agente LLM Autónomo de Regulación de $\tau_{\text{mode}}$)
Encargado de determinar de forma autónoma el parámetro de temperatura operativa $\tau_{\text{mode}} \in [0, 1]$ y el horizonte prioritario antes de cada ciclo de optimización de rutas, cubriendo el punto ciego meteorológico de LightGBM y los colapsos repentinos de red:
* **`schemas.py`:** Define el contrato Pydantic (`DecisionTau`), los códigos meteorológicos `WMO_CODES`, las coordenadas de Zaragoza y el `SYSTEM_PROMPT_TAU` que gobierna los regímenes **Reactivo**, **Híbrido** y **Predictivo**.
* **`tools.py`:** Construye las herramientas `@tool` inyectables (`consultar_estado_red_bizi` sobre el Parquet de predicciones y `consultar_meteorologia_zaragoza` sobre Open-Meteo Archive/Forecast).
* **`graph.py`:** Ensambla el grafo `StateGraph` de LangGraph (`build_tau_agent`) usando `gemini-3.5-flash-lite` con respaldo automático hacia `gemini-3.5-flash`, expone `decidir_tau()`, integra la red de seguridad determinista (`calcular_fallback_determinista`) y registra trazabilidad LLMOps en `logs/agent_decisions.jsonl`.
* **`cli.py`:** Interfaz CLI registrada como `smartrebalance-agent` en `pyproject.toml`.

### 4. `routing` (Motor Prescriptivo CVRPPD, Política en Cascada y Turnos de 8h)
Encargado de traducir el estado de la red, las predicciones multi-horizonte y $\tau_{\text{mode}}$ en hojas de ruta óptimas para la flota real de Zaragoza (hasta **6 furgonetas**, **22 plazas**, techo operativo de **90 minutos** entre paradas y `6 min` de maniobra):
* **`config.py`:** Centraliza parámetros físicos de flota (`NUM_VEHICLES = 6`, `VEHICLE_CAPACITY = 22`, `INITIAL_LOAD = 11`, `MAX_ROUTE_DURATION_MIN = 90`, `SERVICE_TIME_MIN = 6`), coordenadas de la base logística (**Carretera de Cogullada, 20, naves 5-6**) y constantes de la política adaptativa en cascada.
* **`schemas.py`:** Contratos Pydantic (`VehicleState`, `RouteStop`, `VehicleRoute`, `RoutePlanKPIs` y `RoutePlan`).
* **`shifts.py`:** Implementa el **calendario de turnos continuos de 8 horas (sin turnos partidos)** calibrado sobre 33 días reales de Zaragoza (`resolve_shift_fleet_plan`, `split_fleet_by_shift`). En lugar de mantener 6 furgonetas fijas las 24 h (18 turnos/día), escalona los horarios de entrada para concentrar flota en horas punta y liberar unidades a reserva/taller en franjas valle:
  * **Días Laborables (`WEEKDAY`) — 13 turnos continuos (`104 h-furgoneta`, -27,8 % vs. flota fija):**

    | Turno (8 h continuas) | Horario | Furgonetas | Cobertura resultante por franja |
    | :--- | :---: | :---: | :--- |
    | **Noche** | `22:00 – 06:00` | 3 | `22:00–06:00`: **3 vans** (pre-posicionamiento nocturno) |
    | **Mañana Base** | `06:00 – 14:00` | 4 | `06:00–07:00`: **4 vans** (arranque previo a punta) |
    | **Refuerzo Mañana** | `07:00 – 15:00` | 2 | `07:00–15:00`: **6 vans** (pico semanal `08:00–12:00` y `14:00`) |
    | **Tarde** | `14:00 – 22:00` | 4 | `15:00–22:00`: **4 vans** (evita sobredimensionar tardes con sequía de donantes) |

  * **Fines de Semana y Festivos (`WEEKEND`) — 10 turnos continuos (`80 h-furgoneta`, -44,4 % vs. flota fija):**

    | Turno (8 h continuas) | Horario | Furgonetas | Cobertura resultante por franja |
    | :--- | :---: | :---: | :--- |
    | **Noche** | `00:00 – 08:00` | 2 | `00:00–08:00`: **2 vans** (reposición basal y retirada de averiadas) |
    | **Mañana** | `08:00 – 16:00` | 3 | `08:00–13:00`: **3 vans** (valle matinal y arranque de mediodía) |
    | **Refuerzo Ocio** | `13:00 – 21:00` | 2 | `13:00–21:00`: **5 vans** (pico de ocio de tarde-noche `18:00–21:00`) |
    | **Tarde-Noche** | `16:00 – 00:00` | 3 | `21:00–00:00`: **3 vans** (cierre nocturno y 1 unidad en reserva) |

* **`network.py`:** Carga la matriz OD `dim_station_distances.parquet` (`276 × 276`) y conecta el garaje de Cogullada mediante Dijkstra sobre `zaragoza_drive.graphml` (con respaldo Haversine).
* **`demand.py`:** Lee los umbrales calibrados desde `models/lgbm_v1/metadata.json`, excluye estaciones *offline*, calcula la criticidad histórica estrictamente causal y aplica la **política adaptativa en cascada de 3 niveles** ordenada por jerarquía estricta de `drop_penalty`:
  1. **Nivel 1 (`TIER_1_CRITICO`):** Estaciones por debajo del `20 %` o por encima del umbral calibrado de saturación (`drop_penalty` alto: `22.000–60.000 s`).
  2. **Nivel 2 (`TIER_2_DONANTE_SUAVE`):** Se activa automáticamente cuando existe escasez de donantes críticos frente a la demanda de reposición (ej. tardes laborables `13:00–20:00`). Habilita estaciones holgadas (`>= 55 %` de ocupación real/efectiva y sin riesgo de vaciado previsto) con `drop_penalty` secundario (`4.500–11.000 s`) para que las furgonetas vacías puedan recargar y rescatar estaciones críticas al `0 %`.
  3. **Nivel 3 (`TIER_3_VALLE`):** Salvaguarda de ajuste fino si hay menos de `30` estaciones críticas globales, activando pre-posicionamiento a `+2h/+3h` y estrechando la banda neutra a `[0.35, 0.65]`.
* **`solver.py`:** Modelo **CVRPPD** en **Google OR-Tools** (`solve_cvrppd`) con orígenes heterogéneos (`depot`, `fleet_state`, `virtual`), regreso a base opcional (`return_to_base`) y doble *callback* para optimizar el traslado inicial manteniéndolo fuera del techo de `90 min`.
* **`export.py`:** Persiste `route_*.json`, conserva siempre las 6 furgonetas (activas + reserva) en `fleet_state.json` y genera mapas interactivos **Folium** (`export_routes_map_html`) con capas gratuitas sin API key (**Mapa Claro Esri** y **Callejero IGN España**), respetando `day_type_effective` (festivos) al resolver los operarios en la leyenda (`Traslado` + `Ruta`).
* **`cli.py`:** Expone `run_single_cycle()` y el *entry point* `smartrebalance-route`, archivando los planes y mapas en subcarpetas diarias `YYYY-MM-DD/` y propagando el tipo de día efectivo (`WEEKDAY`/`WEEKEND`) al exportador de mapas.

### 5. `orchestration` (Orquestación Operativa End-to-End)
Capa superior que coordina `etl`, `modeling`, `agent` y `routing` manteniendo una dirección de dependencias estricta sin acoplar los subpaquetes entre sí:
* **`dispatch.py`:** Implementa `run_dispatch_cycle()` y el *entry point* CLI `smartrebalance-dispatch` para el despacho operativo en bloque (**v1**): limpieza opcional de carpetas de prueba (`clean_output_directory`), ETL rápido reutilizando caché de APIs y matriz viaria, inferencia *batch*, detección automática de origen (`depot` vs. `fleet_state.json`), turnos de 8 h, política en cascada y trazabilidad acumulativa en `fleet_history.jsonl` (`append_fleet_history_log`, preparado con `trigger_type` e `incident_reason` para la futura v2 de replanificación individual).

---

## 💻 Uso como Paquete Python

Tras ejecutar `pip install -e .` desde la raíz del proyecto (`TFM/`), cualquier módulo puede importarse directamente sin manipular `sys.path`:

```python
from etl.cli import run_etl_pipeline
from modeling.features import build_feature_matrix
from modeling.train import train_and_save_models
from modeling.retrain import run_retrain_and_promote
from modeling.predict import run_batch_inference
from agent import decidir_tau
from routing import resolve_shift_fleet_plan, run_single_cycle
from orchestration import run_dispatch_cycle
```