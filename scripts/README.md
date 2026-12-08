# ⚙️ Orquestadores y Ejecución de Pipelines (`scripts/`)

Este directorio contiene los puntos de entrada ejecutables (wrappers ligeros sobre `src/`) para lanzar de forma repetible y desacoplada los seis flujos principales de **SmartRebalance ZGZ**: preparación de datos (ETL), entrenamiento base, reentrenamiento con promoción *Champion vs. Challenger*, inferencia *batch*, optimización de rutas y despacho operativo completo *end-to-end*.

> **Requisito previo:** Todos los comandos deben ejecutarse desde la **raíz del repositorio (`TFM/`)** con el entorno virtual `.venv` activado y el paquete local registrado (`pip install -e .`).

## 🗂️ Scripts Disponibles

```text
scripts/
├── main_BBDD.py       # Pipeline ETL completo (Bronze -> Silver -> Gold) vía src/etl/cli.py
├── train_model.py     # Entrenamiento LightGBM multi-horizonte, calibración y trazabilidad SHA-256
├── retrain_model.py   # Reentrenamiento E2E (ETL -> Staging) y promoción Champion vs. Challenger
├── predict_model.py   # Inferencia batch desacoplada y banderas de alerta sobre data/gold/
├── plan_routes.py     # Optimización CVRPPD (OR-Tools) para un ciclo de flota
├── run_dispatch.py    # Orquestador operativo end-to-end en bloque (ETL -> Predict -> LLM -> Rutas)
└── README.md          # Guía de ejecución, casos de uso y referencia de parámetros CLI
```

---

## ▶️ 1. Pipeline ETL (`main_BBDD.py`)

Procesa los ficheros de `data/raw/` (incluyendo `data/raw/historical/`) y regenera desde cero `data/silver/` y `data/gold/` (preservando la matriz viaria cacheada salvo recálculo explícito).

```bash
# Modo interactivo estándar
python scripts/main_BBDD.py

# Equivalente mediante entry point CLI
smartrebalance-etl

# Modo desatendido (sincroniza histórico desde GitHub y regenera Silver/Gold sin prompts)
smartrebalance-etl --auto-confirm --no-force-download --sync-github --no-rebuild-routing-matrix
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--auto-confirm` | Omite la confirmación interactiva al limpiar `data/silver/` y `data/gold/` | Desactivado |
| `--force-download` / `--no-force-download` | Fuerza redescarga de la API o reutiliza la caché local | `None` (Interactivo) |
| `--sync-github` / `--no-sync-github` | Sincroniza o no el histórico Parquet desde GitHub | `None` (Interactivo) |
| `--remote-branch` | Rama remota de GitHub usada para sincronizar el histórico | `origin/main` |
| `--rebuild-routing-matrix` / `--no-rebuild-routing-matrix` | Recalcula `dim_station_distances.parquet` con Dijkstra o conserva la caché | `None` (Interactivo) |
| `--force-download-graph` | Fuerza la redescarga del grafo OSMnx (`zaragoza_drive.graphml`) | Desactivado |

---

## ▶️ 2. Entrenamiento del Modelo (`train_model.py`)

Entrena los tres modelos **LightGBM** (`+1h`, `+2h`, `+3h`) sobre `data/gold/`, calcula el hash **SHA-256** de entrada, calibra en Validación el umbral óptimo de saturación por horizonte, evalúa frente al *baseline* Naive y guarda modelos, `metadata.json`, *snapshot* local y `training_history.jsonl`.

```bash
python scripts/train_model.py
# Equivalente CLI:
smartrebalance-train
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--gold-dir` | Directorio con la capa Gold de entrada | `data/gold` |
| `--output-dir` | Directorio destino para modelos `.joblib`, `metadata.json` e historial | `models/lgbm_v1` |
| `--no-snapshot-data` | Omite la copia de los `.parquet` en `data/snapshots_train/<run_id>/` | Desactivado |
| `--snapshots-dir` | Directorio raíz para los *snapshots* locales de entrenamiento | `data/snapshots_train` |

---

## ▶️ 3. Reentrenamiento y Promoción *Champion vs. Challenger* (`retrain_model.py`)

Automatiza el ciclo completo de reentrenamiento sin necesidad de lanzar `main_BBDD.py` previamente (`src/modeling/retrain.py`, *entry point* `smartrebalance-retrain`):
1. Sincroniza `data/raw/historical/` desde GitHub y reconstruye `data/silver/` y `data/gold/` (reutilizando la caché de APIs estáticas y `dim_station_distances.parquet`).
2. Entrena un modelo **Challenger** en una carpeta temporal aislada (`models/lgbm_candidate/`).
3. Evalúa el **Champion** actual (`models/lgbm_v1/`) y el **Challenger** exactamente sobre el **mismo `df_test` reciente**.
4. Promueve el *Challenger* solo si mejora el **MAE ponderado** (`+1h`: 50 %, `+2h`: 35 %, `+3h`: 15 %) por encima de `--min-improvement`, archivando el *Champion* anterior en `models/archive/` y registrando siempre el resultado en `models/lgbm_v1/training_history.jsonl`.

```bash
# Flujo estándar (sincroniza GitHub -> construye Gold -> entrena y compara)
python scripts/retrain_model.py
# Equivalente CLI:
smartrebalance-retrain

# Recomendado tras varios días/semanas: actualiza también APIs estáticas (requiere BIZI_API_KEY en .env)
python scripts/retrain_model.py --refresh-apis

# Usar únicamente históricos locales (sin git fetch)
python scripts/retrain_model.py --skip-sync

# Omitir ETL si acabas de regenerar data/gold/
python scripts/retrain_model.py --skip-etl
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--gold-dir` | Directorio con la capa Gold de entrada | `data/gold` |
| `--prod-dir` | Directorio del modelo *Champion* en producción | `models/lgbm_v1` |
| `--candidate-dir` | Carpeta temporal (*staging*) para entrenar el *Challenger* | `models/lgbm_candidate` |
| `--archive-dir` | Carpeta de respaldo donde se archiva el *Champion* sustituido | `models/archive` |
| `--min-improvement` | Mejora mínima en MAE ponderado para promover el *Challenger* | `0.0005` |
| `--skip-etl` | Omite la reconstrucción de Silver/Gold y usa la capa Gold actual | Desactivado |
| `--skip-sync` | Omite la sincronización de `data/raw/historical/` desde GitHub | Desactivado |
| `--refresh-apis` | Fuerza la redescarga de las APIs estáticas en lugar de usar la caché local | Desactivado |
| `--remote-branch` | Rama remota de GitHub usada para sincronizar el histórico | `origin/main` |
| `--keep-candidate` | Conserva `models/lgbm_candidate/` tras finalizar para inspección | Desactivado |

---

## ▶️ 4. Inferencia Batch (`predict_model.py`)

Carga los modelos entrenados y umbrales calibrados desde `models/lgbm_v1/` (sin reentrenar) y exporta predicciones continuas y alertas binarias en `data/predictions/predictions_lgbm.parquet`.

```bash
# Ejecución estándar (últimas 72h -> recomendado para mantener criticidad histórica causal)
python scripts/predict_model.py

# Solo última captura disponible
python scripts/predict_model.py --latest-only

# Equivalente CLI
smartrebalance-predict --last-hours 168
```

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--gold-dir` | Directorio con la capa Gold de entrada | `data/gold` |
| `--model-dir` | Directorio con `lgbm_{h}h.joblib` y `metadata.json` | `models/lgbm_v1` |
| `--output-path` | Ruta del fichero `.parquet` de salida | `data/predictions/predictions_lgbm.parquet` |
| `--latest-only` | Predice únicamente el `timestamp` más reciente | Desactivado |
| `--last-hours` | Ventana de horas recientes a exportar (`0` exporta todo el histórico) | `72` |

---

## ▶️ 5. Optimización Prescriptiva de Rutas (`plan_routes.py`)

Resuelve un ciclo operativo **CVRPPD** en **Google OR-Tools** aplicando por defecto el **calendario de turnos continuos de 8 horas** (`src/routing/shifts.py`), la **política adaptativa en cascada de 3 niveles** (`src/routing/demand.py`) y el agente LLM (`src/agent/`). *(El detalle completo de los turnos y niveles de cascada se documenta en `src/README.md`).*

```bash
# Ejecución estándar (agente LLM + turnos 8h + cascada + salida desde Cogullada)
python scripts/plan_routes.py

# Prueba rápida con tau_mode manual (sin llamar al agente LLM)
python scripts/plan_routes.py --tau-mode 0.60

# Encadenar ciclo siguiente desde el estado previo guardado
python scripts/plan_routes.py --start-mode fleet_state --fleet-state-in data/routes/fleet_state.json

# Comparativa clásica: 6 furgonetas fijas + solo Tier 1 estricto
python scripts/plan_routes.py --full-fleet --no-cascade --tau-mode 0.60

# Equivalente CLI
smartrebalance-route --tau-mode 0.60
```

### Artefactos generados (`data/routes/`)
* `route_<YYYYMMDD_HHMM>_<id>.json`: Plan completo (`RoutePlan` en JSON) con KPIs, $\tau_{\text{mode}}$ y paradas por furgoneta.
* `fleet_state.json`: Posición y carga remanente de las 6 furgonetas (activas + reserva/taller) para encadenar ciclos.
* `route_<YYYYMMDD_HHMM>_<id>.html`: Mapa interactivo **Folium** (capas **Mapa Claro Esri** y **Callejero IGN España**, sin API key) *(se omite con `--no-map`)*.

### Argumentos opcionales
| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--timestamp` | Instante objetivo en formato ISO 8601 | Hora actual (`Europe/Madrid`) |
| `--start-mode` | Origen de flota: `depot` (Cogullada), `fleet_state` (JSON previo) o `virtual` | `depot` |
| `--fleet-state-in` | Ruta al `fleet_state.json` de entrada (obligatorio si `--start-mode fleet_state`) | `None` |
| `--return-to-base` | Añade trayecto de regreso al garaje tras la última parada | Desactivado |
| `--full-fleet` | Desactiva los turnos continuos de 8h y fuerza las 6 furgonetas activas | Desactivado |
| `--no-cascade` | Desactiva Nivel 2 (donantes suaves) y Nivel 3 (Modo Valle); solo Tier 1 | Desactivado |
| `--tau-mode` | Override manual de $\tau_{\text{mode}} \in [0, 1]$ (omite llamada al agente LLM) | `None` (Agente LLM) |
| `--horizonte` | Horizonte prioritario (`+1h`, `+1h/+2h`, `+2h`, `+2h/+3h`; solo con `--tau-mode`) | `+1h/+2h` |
| `--contexto` | Contexto operativo adicional (eventos, cortes, alertas) para el agente LLM | Sin incidencias |
| `--predictions-path` | Parquet de predicciones multi-horizonte de LightGBM | `data/predictions/predictions_lgbm.parquet` |
| `--dim-stations-path` | Catálogo geográfico y de capacidades (`dim_stations.parquet`) | `data/gold/dim_stations.parquet` |
| `--distances-path` | Matriz viaria OD (`dim_station_distances.parquet`) | `data/gold/dim_station_distances.parquet` |
| `--graph-path` | Grafo viario OSMnx (`zaragoza_drive.graphml`) | `data/raw/zaragoza_drive.graphml` |
| `--metadata-path` | `metadata.json` con umbrales calibrados de saturación | `models/lgbm_v1/metadata.json` |
| `--output-dir` | Directorio de salida para JSON, `fleet_state.json` y mapa HTML | `data/routes` |
| `--max-route-min` | Techo máximo en minutos para la ruta operativa entre paradas | `90` |
| `--time-limit-sec` | Límite máximo de cómputo del solver OR-Tools en segundos | `15` |
| `--no-map` | Omite la generación del mapa interactivo HTML de Folium | Desactivado |

---

## ▶️ 6. Despacho Operativo End-to-End en Bloque (`run_dispatch.py`)

Orquestador operativo principal (`src/orchestration/dispatch.py`, *entry point* `smartrebalance-dispatch`) para la operación diaria en bloque (**v1**). En un solo comando ejecuta:
1. **ETL rápido:** sincroniza `data/raw/historical/` y regenera Gold reutilizando caché de APIs estáticas y matriz viaria.
2. **Inferencia LightGBM:** actualiza `predictions_lgbm.parquet` (ventana de 72h).
3. **Resolución automática de flota y turnos de 8h:** sale desde **Cogullada** si no existe `fleet_state.json` (o con `--reset-depot` / `--clean-output`), o encadena automáticamente desde las últimas estaciones y cargas remanentes; el número de furgonetas activas se rige por `src/routing/shifts.py` salvo `--full-fleet`.
4. **Agente LLM + Cascada + OR-Tools + Trazabilidad:** genera rutas, mapa HTML y registra el despacho en `fleet_history.jsonl` (`logs/fleet_history.jsonl` en producción o `<output-dir>/fleet_history.jsonl` en carpetas de prueba).

### 🚀 Comandos Rápidos por Caso de Uso

```bash
# 1. Operación normal en producción (data/routes/): sincroniza, predice y encadena automáticamente
python scripts/run_dispatch.py
# Equivalente CLI:
smartrebalance-dispatch

# 2. Nuevo turno desde Cogullada (conservando todo el historial de rutas)
python scripts/run_dispatch.py --reset-depot

# 3. Cierre de turno (incluye trayecto de regreso al garaje tras la última parada)
python scripts/run_dispatch.py --return-to-base

# 4. Pruebas / Simulaciones aisladas en data/routes_test/ (no toca data/routes/ ni logs/)
#    Ciclo 1 (desde cero): vacía routes_test/ y sale de Cogullada
python scripts/run_dispatch.py --output-dir data/routes_test --clean-output
#    Ciclo 2 (encadenado 5 min después): reutiliza ETL y sale desde routes_test/fleet_state.json
python scripts/run_dispatch.py --output-dir data/routes_test --skip-etl

# 5. Prueba rápida en local (sin GitHub, sin ETL, sin predict ni llamada al LLM)
python scripts/run_dispatch.py --output-dir data/routes_test --skip-etl --skip-predict --tau-mode 0.60

# 6. Inyectar contexto operativo extraordinario al Agente LLM
python scripts/run_dispatch.py --contexto "Partido en La Romareda y corte en Paseo Independencia."

# 7. Limpiar data/routes/ de producción y empezar de 0 (pide confirmación; añadir --yes para saltarla)
python scripts/run_dispatch.py --clean-output
```

### ⚖️ Diferencia clave: `--reset-depot` vs `--clean-output`

| Flag | ¿Borra rutas/mapas anteriores? | ¿Desde dónde salen las furgonetas? | Cuándo usarlo |
| :--- | :---: | :--- | :--- |
| **`--reset-depot`** | ❌ No (conserva historial) | Base Logística de Cogullada | Inicio de un nuevo turno real. |
| **`--clean-output`** | ✅ Sí (vacía `--output-dir`) | Base Logística de Cogullada | Pruebas limpias en `data/routes_test/` o reinicio total. |

### 🛠️ Referencia Completa de Parámetros CLI (`run_dispatch.py`)

**Control de directorios, flota y turnos**
| Parámetro | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--output-dir` | Carpeta destino para rutas, mapas y `fleet_state.json` | `data/routes` |
| `--clean-output` | Vacía `--output-dir` antes de ejecutar (fuerza salida desde Cogullada) | Desactivado |
| `--yes` | Omite confirmación interactiva al usar `--clean-output` en `data/routes/` | Desactivado |
| `--reset-depot` | Fuerza salida desde Cogullada sin borrar archivos previos | Desactivado |
| `--return-to-base` | Añade trayecto de regreso al garaje tras la última parada | Desactivado |
| `--full-fleet` | Desactiva los turnos continuos de 8h y fuerza las 6 furgonetas activas | Desactivado |
| `--no-cascade` | Desactiva donantes suaves (Nivel 2) y Modo Valle (Nivel 3); solo Tier 1 | Desactivado |
| `--history-log` | Ruta personalizada para el archivo JSONL de trazabilidad | Automática |

**Control de ETL e inferencia**
| Parámetro | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--skip-etl` | Omite ETL y usa la capa `data/gold/` actual | Desactivado |
| `--skip-sync` | No sincroniza `data/raw/historical/` desde GitHub (solo local) | Desactivado |
| `--refresh-apis` | Fuerza redescarga de APIs estáticas (normalmente solo al reentrenar) | Desactivado |
| `--remote-branch` | Rama remota de GitHub para sincronizar el histórico | `origin/main` |
| `--skip-predict` | Omite inferencia y reutiliza `predictions_lgbm.parquet` | Desactivado |
| `--last-hours` | Ventana de horas recientes a exportar en inferencia (`0` = todo) | `72` |
| `--model-dir` | Directorio del modelo LightGBM y `metadata.json` | `models/lgbm_v1` |

**Control de Agente LLM y OR-Tools**
| Parámetro | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--timestamp` | Timestamp ISO objetivo manual (si se omite, toma la última captura) | Último disponible |
| `--tau-mode` | Fija $\tau_{\text{mode}} \in [0, 1]$ manualmente (omite llamada al agente LLM) | `None` (Agente LLM) |
| `--horizonte` | Horizonte prioritario (`+1h`, `+1h/+2h`, `+2h`, `+2h/+3h`; solo con `--tau-mode`) | `+1h/+2h` |
| `--contexto` | Texto libre con incidencias/eventos en Zaragoza para el agente LLM | Sin incidencias |
| `--max-route-min` | Techo máximo en minutos de ruta operativa entre paradas | `90` |
| `--time-limit-sec` | Tiempo máximo de cómputo de OR-Tools en segundos | `15` |
| `--no-map` | Desactiva la generación del mapa interactivo HTML de Folium | Desactivado |