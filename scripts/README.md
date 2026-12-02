# ⚙️ Orquestadores y Ejecución de Pipelines (`scripts/`)

Este directorio contiene los puntos de entrada ejecutables para lanzar de forma repetible y desacoplada los cuatro flujos principales de **SmartRebalance ZGZ**: la preparación de datos (ETL), el entrenamiento del modelo predictivo, la inferencia *batch* y la optimización prescriptiva de rutas.

> **Requisito previo:** Todos los comandos deben ejecutarse desde la **raíz del repositorio (`TFM/`)** con el entorno virtual `.venv` activado y el paquete local registrado (`pip install -e .`).

## 🗂️ Scripts Disponibles

```text
scripts/
├── main_BBDD.py       # Pipeline ETL completo (Bronze -> Silver -> Gold) vía src/etl/cli.py
├── train_model.py     # Entrenamiento LightGBM multi-horizonte, calibración y trazabilidad SHA-256
├── predict_model.py   # Inferencia batch desacoplada y banderas de alerta sobre data/gold/
├── plan_routes.py     # Optimización CVRPPD (OR-Tools) para un ciclo de las 6 furgonetas
└── README.md          # Guía de ejecución y parámetros CLI
```

---

## ▶️ 1. Pipeline ETL (`main_BBDD.py`)

Procesa los ficheros de `data/raw/` (incluyendo el histórico en `data/raw/historical/`) y regenera desde cero las capas `data/silver/` y `data/gold/` (preservando la matriz viaria cacheada salvo recálculo explícito). Si se ejecuta sin argumentos mantiene el modo interactivo original; con *flags* puede lanzarse 100 % desatendido.

```bash
# Modo interactivo estándar (pregunta confirmaciones y caché paso a paso)
python scripts/main_BBDD.py

# Equivalente mediante entry point CLI definido en pyproject.toml
smartrebalance-etl

# Modo desatendido (sincroniza histórico desde GitHub y regenera Silver/Gold sin prompts)
smartrebalance-etl --auto-confirm --no-force-download --sync-github --no-rebuild-routing-matrix
```

* **Entrada:** `data/raw/` y API de DatosBizi (o modo *offline* si se reutiliza caché local).
* **Salida:** Tablas limpias en `data/silver/` y modelo en estrella + `df_gold.parquet` + `dim_station_distances.parquet` + `coverage_report` en `data/gold/`.

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--auto-confirm` | Omite la confirmación interactiva al limpiar `data/silver/` y `data/gold/` | Desactivado |
| `--force-download` / `--no-force-download` | Fuerza redescarga de la API o reutiliza la caché local | `None` (Interactivo) |
| `--sync-github` / `--no-sync-github` | Sincroniza o no el histórico Parquet desde GitHub | `None` (Interactivo) |
| `--remote-branch` | Rama remota de GitHub usada para sincronizar el histórico | `origin/main` |
| `--rebuild-routing-matrix` / `--no-rebuild-routing-matrix` | Recalcula `dim_station_distances.parquet` con Dijkstra o conserva la caché | `None` (Interactivo) |
| `--force-download-graph` | Fuerza la redescarga del grafo OSMnx de Zaragoza (`zaragoza_drive.graphml`) | Desactivado |

---

## ▶️ 2. Entrenamiento del Modelo (`train_model.py`)

Entrena los tres modelos **LightGBM** (`+1h`, `+2h`, `+3h`) sobre `data/gold/`, calcula el hash **SHA-256** de los ficheros de entrada, calibra dinámicamente sobre Validación (`df_val`) el umbral óptimo de alerta de saturación por horizonte, evalúa en Validación y Test frente al *baseline* Naive (incluyendo `precision_full`, `recall_full`, `f1_full` y `f1_full_base_80`) y guarda los artefactos, `metadata.json` y el historial acumulativo `training_history.jsonl`.

```bash
# Ejecución estándar (lee data/gold/ y guarda en models/lgbm_v1/)
python scripts/train_model.py

# Equivalente mediante entry point CLI definido en pyproject.toml
smartrebalance-train
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--gold-dir` | Directorio con la capa Gold de entrada | `data/gold` |
| `--output-dir` | Directorio destino para modelos `.joblib`, `metadata.json` e historial | `models/lgbm_v1` |
| `--no-snapshot-data` | Si se activa, omite la copia de los `.parquet` en `data/snapshots_train/<run_id>/` | Desactivado |
| `--snapshots-dir` | Directorio raíz para los *snapshots* locales de entrenamiento | `data/snapshots_train` |

**Ejemplo con rutas personalizadas:**
```bash
python scripts/train_model.py --gold-dir data/gold --output-dir models/lgbm_v1
```

---

## ▶️ 3. Inferencia Batch (`predict_model.py`)

Carga los modelos entrenados y los umbrales calibrados desde `models/lgbm_v1/` (sin reentrenar), reconstruye las características sobre `data/gold/` y exporta las predicciones continuas multi-horizonte (`pred_lgbm_1h`, `pred_lgbm_2h`, `pred_lgbm_3h`) junto con las banderas binarias de alerta de vaciado (`pred_empty_{h}h`) y saturación calibrada (`pred_sat_{h}h`).

* **Tipo de inferencia:** *Batch* (sin servidor HTTP/online).

```bash
# Ejecución estándar (últimas 72 horas observadas -> data/predictions/predictions_lgbm.parquet)
python scripts/predict_model.py

# Modo última captura (solo el instante más reciente disponible para las 276 estaciones)
python scripts/predict_model.py --latest-only

# Equivalente mediante entry point CLI
smartrebalance-predict --last-hours 168
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--gold-dir` | Directorio con la capa Gold de entrada | `data/gold` |
| `--model-dir` | Directorio con `lgbm_{h}h.joblib` y `metadata.json` | `models/lgbm_v1` |
| `--output-path` | Ruta del fichero `.parquet` de salida | `data/predictions/predictions_lgbm.parquet` |
| `--latest-only` | Si se activa, predice únicamente el `timestamp` más reciente | Desactivado |
| `--last-hours` | Ventana de horas recientes a exportar (`0` exporta todo el histórico) | `72` |

---

## ▶️ 4. Optimización Prescriptiva de Rutas (`plan_routes.py`)

Resuelve un ciclo operativo **CVRPPD** en **Google OR-Tools** para la flota real de Zaragoza (**6 furgonetas**, **22 plazas**, techo estricto de **90 minutos** entre paradas y `6 min` de maniobra por parada). Por defecto consulta al agente LLM (`src/agent/`) para fijar $\tau_{\text{mode}}$ y parte desde la base logística en **Carretera de Cogullada, 20, naves 5-6**, optimizando el trayecto inicial de aproximación pero desacoplándolo del techo operativo de 90 minutos.

```bash
# Ejecución estándar en producción (agente LLM + salida desde garaje de Cogullada)
python scripts/plan_routes.py

# Prueba rápida con tau_mode manual (sin llamar al agente LLM)
python scripts/plan_routes.py --tau-mode 0.60

# Encadenar un ciclo siguiente partiendo del último estado guardado de las 6 furgonetas
python scripts/plan_routes.py --start-mode fleet_state --fleet-state-in data/routes/fleet_state.json

# Cierre de turno incluyendo trayecto de regreso al garaje de Cogullada
python scripts/plan_routes.py --return-to-base

# Equivalente mediante entry point CLI
smartrebalance-route --tau-mode 0.60
```

### Artefactos generados (`data/routes/`)
Cada ejecución guarda automáticamente en `--output-dir`:
* `route_<YYYYMMDD_HHMM>_<id>.json`: Plan completo (`RoutePlan` en JSON) con KPIs, $\tau_{\text{mode}}$, desglose de aproximación/ruta y paradas ordenadas por furgoneta (`VAN_01`–`VAN_06`).
* `fleet_state.json`: Posición y carga remanente final de cada furgoneta para encadenar futuros ciclos.
* `route_<YYYYMMDD_HHMM>_<id>.html`: Mapa interactivo **Folium** con aproximación en línea discontinua y ruta operativa en línea continua *(se omite con `--no-map`)*.

### Argumentos opcionales

**Control operativo y de flota**
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--timestamp` | Instante objetivo en formato ISO 8601 | Hora actual (`Europe/Madrid`) |
| `--start-mode` | Origen de la flota: `depot` (Cogullada), `fleet_state` (JSON previo) o `virtual` (coste 0) | `depot` |
| `--fleet-state-in` | Ruta al `fleet_state.json` de entrada (obligatorio si `--start-mode fleet_state`) | `None` |
| `--return-to-base` | Añade el trayecto de regreso al garaje de Cogullada tras la última parada | Desactivado |
| `--max-route-min` | Techo máximo en minutos para la ruta operativa entre paradas | `90` |
| `--time-limit-sec` | Límite máximo de cómputo del solver OR-Tools en segundos | `15` |

**Regulación de $\tau_{\text{mode}}$ (Agente LLM u *override* manual)**
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--tau-mode` | Fija manualmente $\tau_{\text{mode}} \in [0, 1]$ (si se omite, decide `src/agent/`) | `None` (Agente LLM) |
| `--horizonte` | Horizonte prioritario (`+1h`, `+1h/+2h`, `+2h`, `+2h/+3h`; solo si se pasa `--tau-mode`) | `+1h/+2h` |
| `--contexto` | Contexto operativo adicional (eventos, cortes, alertas) enviado al agente LLM | Sin incidencias |

**Rutas de datos y salida**
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--predictions-path` | Parquet con estado actual y predicciones multi-horizonte de LightGBM | `data/predictions/predictions_lgbm.parquet` |
| `--dim-stations-path` | Catálogo geográfico y de capacidades de estaciones (`dim_stations.parquet`) | `data/gold/dim_stations.parquet` |
| `--distances-path` | Matriz viaria origen-destino entre estaciones (`dim_station_distances.parquet`) | `data/gold/dim_station_distances.parquet` |
| `--graph-path` | Grafo viario OSMnx (`zaragoza_drive.graphml`) para conectar Cogullada y trazar el mapa | `data/raw/zaragoza_drive.graphml` |
| `--metadata-path` | Ruta a `metadata.json` para cargar dinámicamente los umbrales calibrados de saturación | `models/lgbm_v1/metadata.json` |
| `--output-dir` | Directorio de salida para `route_*.json`, `fleet_state.json` y mapa HTML | `data/routes` |
| `--no-map` | Si se activa, omite la generación del mapa interactivo HTML de Folium | Desactivado |