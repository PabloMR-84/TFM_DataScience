# 🤖 Artefactos de Modelos y Model Card (`models/`)

Este directorio almacena los modelos entrenados en producción, el área de evaluación temporal (*staging*), el archivo histórico de versiones sustituidas, sus metadatos de trazabilidad y el historial acumulativo de entrenamientos para **SmartRebalance ZGZ**.

## 🗂️ Estructura de Directorios

```text
models/
├── lgbm_v1/                      # Versión activa del modelo campeón (Champion en producción)
│   ├── lgbm_1h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +1h
│   ├── lgbm_2h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +2h
│   ├── lgbm_3h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +3h
│   ├── metadata.json             # [Versionado en Git] Último campeón (SHA-256, snapshot, umbrales, métricas y promoción)
│   └── training_history.jsonl    # [Versionado en Git] Historial acumulativo de entrenamientos y comparativas
├── lgbm_candidate/               # [Ignorado en Git] Carpeta temporal de staging para entrenar el Challenger
├── archive/                      # [Ignorado en Git] Respaldo de modelos Champion anteriores (rollback inmediato)
│   └── lgbm_v1_<YYYYMMDDTHHMMSSZ>/
└── README.md                     # Documentación de artefactos y Model Card
```

> **Política de control de versiones y separación de datos:** Los ficheros binarios de modelos (`*.joblib`, `*.pkl`), la carpeta temporal `models/lgbm_candidate/` y los respaldos locales `models/archive/` están excluidos en `.gitignore` para mantener ligero el repositorio. Asimismo, cada entrenamiento congela por defecto una copia exacta de los `.parquet` utilizados en `data/snapshots_train/<run_id>/` (también ignorado en `.gitignore` para vivir únicamente en local). Tanto `metadata.json` (estado activo del *Champion*) como `training_history.jsonl` (registro acumulativo de ejecuciones promovidas o rechazadas) **sí se versionan en Git**, garantizando la trazabilidad completa entre los datos de entrenamiento (`data_sha256` y `data_snapshot_dir`), los umbrales calibrados, los hiperparámetros, la comparativa *Champion vs. Challenger* y las métricas obtenidas.

---

## 📋 Model Card — `lgbm_v1` (LightGBM Multi-Horizonte)

### 1. Descripción y Uso Previsto
* **Arquitectura:** Tres regresores independientes `LGBMRegressor` (LightGBM) con hiperparámetros optimizados mediante Optuna para los horizontes tácticos $h \in \{1\text{ h}, 2\text{ h}, 3\text{ h}\}$, configurados con un tope de `MAX_N_ESTIMATORS = 2000` árboles y parada temprana (`early_stopping = 50` sobre `df_val`), complementados con **calibración automática *anti-leakage* de umbrales de alerta de saturación** sobre Validación.
* **Variable objetivo:** Tasa de ocupación física real futura por estación ($\hat{y}_{s, t+h} \in [0, 1]$).
* **Uso previsto en producto:**
  * **Horizontes $+2\text{ h}$ y $+3\text{ h}$ (planificación táctica):** Alimentar el motor de optimización de rutas de la flota de rebalanceo (hasta 6 furgonetas de 22 plazas bajo turnos continuos de 8 h) combinando las predicciones continuas (`pred_lgbm_{h}h`) con las banderas de alerta de vaciado (`pred_empty_{h}h`) y saturación calibrada (`pred_sat_{h}h`).
  * **Horizonte $+1\text{ h}$ (referencia a corto plazo):** Complementar el estado real observado. Para intervenciones reactivas inmediatas, la ocupación actual ya concentra la mayor parte de la señal.
* **Tipo de inferencia:** *Batch* (ejecutada bajo demanda o dentro del despacho operativo mediante `scripts/predict_model.py`, `smartrebalance-predict` o `scripts/run_dispatch.py`).

### 2. Datos de Entrenamiento y Validación
* **Fuente:** Capa Gold de producción (`data/gold/df_gold.parquet`, `dim_stations.parquet`, `dim_calendar.parquet`), filtrando exclusivamente registros físicos reales observados y válidos (`is_estimated == 0` y `occupancy_pct.notna()`).
* **Cobertura del modelo activo (`run_id: 20261208T130353Z`, promovido el `2026-12-08`):** 276 estaciones activas de Zaragoza durante **39 días** (`31 oct – 08 dic 2026`, `1.410.636` filas en `df_gold.parquet`), con partición cronológica estricta (`70 % Train / 15 % Validación / 15 % Test`: `969.253` / `203.530` / `208.911` filas) y ventanas de embargo de $3\text{ h } 10\text{ min}$ ($190\text{ min}$, cubriendo el horizonte máximo más la tolerancia de emparejamiento del *target*) entre bloques para evitar fuga de datos (*data leakage*).
* **Predictores:** 30 variables por horizonte (27 base de estado físico, retardos de $10\text{ min}$ a $7\text{ días}$, perfil basal causal, saltos logísticos y calendario cíclico, más 3 variables cíclicas de la hora objetivo $t + h$).

### 3. Métricas de Evaluación en Test (*Out-of-Time*) y Comparativa de Promoción

Resultados del modelo activo (`run_id: 20261208T130353Z`, 39 días de histórico) frente al *baseline* Naive y frente al *Champion* anterior evaluados sobre el **mismo `df_test` reciente** (`208.911` registros):

| Horizonte | MAE (Challenger Activo) | MAE (Champion Previo) | MAE (Baseline Naive) | $R^2$ | F1 Sat. Base ($> 80\%$) | Umbral Calibrado (`df_val`) | F1 Sat. Calibrada (`df_test`) | Precisión / Recall Sat. |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **$+1\text{ h}$** | **0,0893** | 0,0903 | 0,0938 | 0,7292 | 0,4576 | `73,0%` | **0,5598** | `56,05%` / `55,90%` |
| **$+2\text{ h}$** | **0,1159** | 0,1170 | 0,1357 | 0,5765 | 0,3068 | `68,0%` | **0,4569** | `43,96%` / `47,56%` |
| **$+3\text{ h}$** | **0,1281** | 0,1302 | 0,1654 | 0,5008 | 0,2327 | `67,0%` | **0,4060** | `40,90%` / `40,31%` |

* **Criterio de promoción aplicado (`src/modeling/retrain.py`):** MAE ponderado por prioridad operativa ($0{,}50 \cdot \text{MAE}_{+1\text{h}} + 0{,}35 \cdot \text{MAE}_{+2\text{h}} + 0{,}15 \cdot \text{MAE}_{+3\text{h}}$), pasando de **`0,10563`** (*Champion* anterior) a **`0,10443`** (*Challenger* promovido, mejora de **`+0,00120`**, superando el margen mínimo exigido de `0,00050`).

### 4. Limitaciones Conocidas
* **Suavizado de picos en estaciones saturadas ($> 80\%$):** Debido al desbalanceo de la red, el regresor entrenado bajo MAE tiende a subestimar los picos extremos de llenado. Esta limitación se mitiga operativamente calibrando automáticamente en `df_val` los umbrales de alerta por horizonte (sin alterar la predicción continua `pred_lgbm_{h}h`), tal como se valida en `notebooks/EDA_prediccion_saturacion.ipynb`.
* **Estacionalidad limitada:** El entrenamiento activo cubre otoño e inicio de invierno; cambios estacionales (pleno invierno, primavera, verano, festividades atípicas o meteorología extrema) requieren reentrenamiento periódico sobre la capa Gold actualizada.
* **Ruido por intervenciones manuales y lecturas *offline*:** Las cargas y descargas de las furgonetas generan saltos abruptos no atribuibles a la demanda de usuarios (parcialmente mitigados mediante variables *proxy* de saltos logísticos). Asimismo, existen episodios puntuales de lecturas *offline* (`bikes_available == 0` y `anchors_free == 0`), auditados en `notebooks/modelado_predictivo.ipynb` (Sección 1.3) y filtrados antes de la optimización de rutas.

---

## 🔍 Trazabilidad, Gobierno *Champion vs. Challenger* y Regeneración

### 1. Metadatos del modelo activo (`metadata.json`)
Cada ejecución guarda en `models/lgbm_v1/metadata.json`:
* `run_id`, `alias` (`"champion"`) y `trained_at_utc`: Identificador único (`YYYYMMDDTHHMMSSZ`), rol activo y marca temporal UTC del entrenamiento.
* `data_sha256`: Huella digital SHA-256 exacta de `df_gold.parquet`, `dim_stations.parquet` y `dim_calendar.parquet` para auditoría e integridad bit a bit.
* `data_snapshot_dir`: Ruta local (`data/snapshots_train/<run_id>/`) donde se congelaron los tres `.parquet` de entrada.
* `occupancy_thresholds`: Umbrales reales de negocio (`low_real = 0.20`, `high_real = 0.80`), método de calibración (`val_f1_grid_search_0.50_0.80_step_0.01`) y umbrales de alerta de saturación calibrados por horizonte (`saturation_alert_by_horizon`), consumidos directamente por `src/modeling/predict.py` y `src/routing/demand.py`.
* `dataset_summary`: Rango temporal, volumen de filas, número de estaciones y duración del embargo aplicado (`embargo_minutes = 190`).
* `station_categories`: Niveles categóricos exactos de `station_id_cat` para garantizar consistencia entre entrenamiento e inferencia.
* `hyperparameters`, `metrics` y `promotion`: Configuración exacta, métricas en Validación y Test frente al *baseline* Naive y resultado de la comparativa *Champion vs. Challenger*.

### 2. Historial acumulativo (`training_history.jsonl`)
Cada vez que se ejecuta el reentrenamiento (`retrain_model.py`) o el entrenamiento directo (`train_model.py`), se añade una nueva línea a `models/lgbm_v1/training_history.jsonl` conservando tanto los modelos promovidos (`"PROMOTED"`) como los candidatos descartados (`"REJECTED"`), junto con sus huellas `data_sha256` y métricas comparables sobre el mismo corte temporal.

Consulta rápida en Python:

```python
import pandas as pd

df_hist = pd.read_json("models/lgbm_v1/training_history.jsonl", lines=True)
```

### 3. Reentrenamiento con promoción automática (*Champion vs. Challenger*)
El flujo recomendado para incorporar nuevos días de histórico reconstruye automáticamente la capa Gold, entrena un candidato en `models/lgbm_candidate/`, lo compara contra `models/lgbm_v1/` sobre el mismo `df_test` y solo lo promueve si supera el umbral de mejora (archivando el anterior en `models/archive/`):

```bash
# Flujo completo (sincroniza GitHub -> construye Gold -> entrena y compara)
python scripts/retrain_model.py
# o mediante el entry point instalado:
smartrebalance-retrain

# Recomendado tras varios días/semanas: actualiza también APIs estáticas (requiere BIZI_API_KEY en .env)
python scripts/retrain_model.py --refresh-apis

# Si ya se ha regenerado data/gold/ previamente
python scripts/retrain_model.py --skip-etl
```

Para entrenar directamente sin etapa de comparación *Champion vs. Challenger* (por ejemplo, al crear una nueva familia `models/lgbm_v2`):

```bash
python scripts/train_model.py --output-dir models/lgbm_v2
```