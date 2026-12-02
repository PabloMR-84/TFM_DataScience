# 🤖 Artefactos de Modelos y Model Card (`models/`)

Este directorio almacena los modelos entrenados en producción, sus metadatos de trazabilidad y el historial acumulativo de entrenamientos para **SmartRebalance ZGZ**.

## 🗂️ Estructura de Directorios

```text
models/
├── lgbm_v1/                      # Versión actual del modelo campeón (LightGBM multi-horizonte)
│   ├── lgbm_1h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +1h
│   ├── lgbm_2h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +2h
│   ├── lgbm_3h.joblib            # [Ignorado en Git] Modelo serializado para horizonte +3h
│   ├── metadata.json             # [Versionado en Git] Último entrenamiento (SHA-256, snapshot, umbrales y métricas)
│   └── training_history.jsonl    # [Versionado en Git] Historial acumulativo de entrenamientos (SHA-256 y métricas)
└── README.md                     # Documentación de artefactos y Model Card
```

> **Política de control de versiones y separación de datos:** Los ficheros binarios de modelos (`*.joblib`, `*.pkl`) están excluidos en `.gitignore` para mantener ligero el repositorio. Asimismo, para no mezclar conjuntos de datos dentro de `models/`, cada entrenamiento congela por defecto una copia exacta de los `.parquet` utilizados en `data/snapshots_train/<run_id>/` (también ignorado en `.gitignore` para vivir únicamente en local). Tanto `metadata.json` (estado activo del modelo) como `training_history.jsonl` (registro acumulativo de ejecuciones previas) **sí se versionan en Git**, garantizando la trazabilidad completa entre los datos de entrenamiento (`data_sha256` y `data_snapshot_dir`), los umbrales calibrados, los hiperparámetros y las métricas obtenidas en cada reentrenamiento.

---

## 📋 Model Card — `lgbm_v1` (LightGBM Multi-Horizonte)

### 1. Descripción y Uso Previsto
* **Arquitectura:** Tres regresores independientes `LGBMRegressor` (LightGBM) con hiperparámetros optimizados mediante Optuna para los horizontes tácticos $h \in \{1\text{ h}, 2\text{ h}, 3\text{ h}\}$, configurados con un tope de `MAX_N_ESTIMATORS = 2000` árboles y parada temprana (`early_stopping = 50` sobre `df_val`), complementados con **calibración automática *anti-leakage* de umbrales de alerta de saturación** sobre Validación.
* **Ajuste de capacidad (`1000` $\rightarrow$ `2000` estimadores):** Al superar el millón de filas en la capa Gold (32 días de histórico), los modelos alcanzaban el límite previo de `1000` árboles antes de converger. Ampliar `max_n_estimators` a `2000` (manteniendo `early_stopping = 50`) permitió que cada horizonte convergiera de forma natural (`best_iteration`: `1232` en $+1\text{ h}$, `1341` en $+2\text{ h}$ y `1995` en $+3\text{ h}$), logrando mejoras generalizadas especialmente en $+3\text{ h}$ (donde el `learning_rate` más bajo de `0,020` requería más iteraciones, elevando el F1 de saturación base de `0,2047` a `0,2375`).
* **Variable objetivo:** Tasa de ocupación física real futura por estación ($\hat{y}_{s, t+h} \in [0, 1]$).
* **Uso previsto en producto:**
  * **Horizontes $+2\text{ h}$ y $+3\text{ h}$ (planificación táctica):** Alimentar el motor de optimización de rutas de la flota de rebalanceo (6 furgonetas de 22 plazas en operación 24 h) combinando las predicciones continuas (`pred_lgbm_{h}h`) con las banderas de alerta de vaciado (`pred_empty_{h}h`) y saturación calibrada (`pred_sat_{h}h`).
  * **Horizonte $+1\text{ h}$ (referencia a corto plazo):** Complementar el estado real observado. Para intervenciones reactivas inmediatas, la ocupación actual ya concentra la mayor parte de la señal.
* **Tipo de inferencia:** *Batch* (ejecutada bajo demanda o por ciclo mediante `scripts/predict_model.py` o `smartrebalance-predict`).

### 2. Datos de Entrenamiento y Validación
* **Fuente:** Capa Gold de producción (`data/gold/df_gold.parquet`, `dim_stations.parquet`, `dim_calendar.parquet`), filtrando exclusivamente registros físicos reales (`is_estimated == 0`).
* **Cobertura del modelo activo (`run_id: 20261201T185038Z`):** 276 estaciones activas de Zaragoza durante 32 días (`31 oct – 01 dic 2026`, `1.142.364` filas en `df_gold.parquet`), con partición cronológica estricta (`70 % Train / 15 % Validación / 15 % Test`: `782.618` / `163.668` / `168.636` filas) y ventanas de embargo de $3\text{ h } 10\text{ min}$ ($190\text{ min}$, cubriendo el horizonte máximo más la tolerancia de emparejamiento del *target*) entre bloques para evitar fuga de datos (*data leakage*).
* **Predictores:** 30 variables por horizonte (27 base de estado físico, retardos de $10\text{ min}$ a $7\text{ días}$, perfil basal causal, saltos logísticos y calendario cíclico, más 3 variables cíclicas de la hora objetivo $t + h$).

### 3. Métricas de Evaluación en Test (*Out-of-Time*)

Resultados del modelo activo (`run_id: 20261201T185038Z`, 32 días de histórico, `max_n_estimators = 2000`), incluyendo la ganancia de la calibración de umbrales de saturación en `df_val` (metodología validada en `notebooks/EDA_prediccion_saturacion.ipynb`):

| Horizonte | `best_iteration` | MAE (LightGBM) | MAE (Baseline Naive) | RMSE | $R^2$ | F1 Vacía ($< 20\%$) | F1 Sat. Base ($> 80\%$) | Umbral Calibrado (`df_val`) | F1 Sat. Calibrada (`df_test`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **$+1\text{ h}$** | `1232` | **0,0929** | 0,1018 | 0,1321 | 0,7318 | 0,8466 | 0,4889 | `72,0%` | **0,5745** |
| **$+2\text{ h}$** | `1341` | **0,1162** | 0,1447 | 0,1592 | 0,6089 | 0,7964 | 0,3270 | `67,0%` | **0,4711** |
| **$+3\text{ h}$** | `1995` | **0,1281** | 0,1742 | 0,1720 | 0,5427 | 0,7674 | 0,2375 | `65,0%` | **0,4280** |

### 4. Limitaciones Conocidas
* **Suavizado de picos en estaciones saturadas ($> 80\%$):** Debido al desbalanceo de la red, el regresor entrenado bajo MAE tiende a subestimar los picos extremos de llenado. Esta limitación se mitiga operativamente calibrando automáticamente en `df_val` los umbrales de alerta por horizonte (sin alterar la predicción continua `pred_lgbm_{h}h`), tal como se valida en `notebooks/EDA_prediccion_saturacion.ipynb`.
* **Estacionalidad limitada:** El entrenamiento activo cubre algo más de un mes de otoño; cambios estacionales (invierno, verano, festividades atípicas o meteorología extrema) requieren reentrenamiento periódico sobre la capa Gold actualizada.
* **Ruido por intervenciones manuales y lecturas *offline*:** Las cargas y descargas de las furgonetas generan saltos abruptos no atribuibles a la demanda de usuarios (parcialmente mitigados mediante variables *proxy* de saltos logísticos). Asimismo, existen episodios puntuales de lecturas *offline* (`bikes_available == 0` y `anchors_free == 0`), auditados en `notebooks/modelado_predictivo.ipynb` (Sección 1.3) y filtrados antes de la optimización de rutas.

---

## 🔍 Trazabilidad, Snapshots de Datos y Regeneración

### 1. Metadatos del modelo activo (`metadata.json`)
Cada ejecución de entrenamiento guarda en `models/lgbm_v1/metadata.json`:
* `run_id` y `trained_at_utc`: Identificador único (`YYYYMMDDTHHMMSSZ`) y marca temporal UTC del entrenamiento.
* `max_n_estimators`: Límite máximo de árboles configurado en `src/modeling/train.py` (`2000`, con `early_stopping = 50`).
* `data_sha256`: Huella digital SHA-256 exacta de `df_gold.parquet`, `dim_stations.parquet` y `dim_calendar.parquet` para auditoría e integridad bit a bit.
* `data_snapshot_dir`: Ruta local (`data/snapshots_train/<run_id>/`) donde se congelaron los tres `.parquet` de entrada (o `null` si se ejecutó con `--no-snapshot-data`).
* `occupancy_thresholds`: Umbrales reales de negocio (`low_real = 0.20`, `high_real = 0.80`), método de calibración (`val_f1_grid_search_0.50_0.80_step_0.01`) y umbrales de alerta de saturación calibrados por horizonte (`saturation_alert_by_horizon`), consumidos directamente por `src/modeling/predict.py` y `src/routing/demand.py`.
* `dataset_summary`: Rango temporal, volumen de filas, número de estaciones y duración del embargo aplicado (`embargo_minutes = 190`).
* `station_categories`: Niveles categóricos exactos de `station_id_cat` para garantizar consistencia entre entrenamiento e inferencia.
* `hyperparameters` y `metrics`: Configuración exacta, `best_iteration` alcanzado y métricas en Validación y Test frente al *baseline* Naive (`mae`, `rmse`, `r2`, `f1_empty`, `recall_empty`, `precision_full`, `recall_full`, `f1_full`, `f1_full_base_80` y `saturation_alert_threshold`).

### 2. Historial acumulativo (`training_history.jsonl`)
Al reentrenar sobre la misma carpeta (`models/lgbm_v1/`), los archivos `.joblib` y `metadata.json` se actualizan con la última ejecución, pero `src/modeling/train.py` **añade automáticamente una nueva línea** a `training_history.jsonl` (rescatando también el `metadata.json` anterior si el historial aún no existía). Así se conserva la evolución histórica de todos los `data_sha256`, rutas de *snapshot* (`data_snapshot_dir`), umbrales calibrados y métricas.

Consulta rápida en Python:

```python
import pandas as pd

df_hist = pd.read_json("models/lgbm_v1/training_history.jsonl", lines=True)
```

### 3. Regeneración, congelado de datos y versionado de artefactos
Para regenerar los binarios `.joblib` localmente a partir de `data/gold/` —actualizando `models/lgbm_v1/`, su historial y **congelando automáticamente** una copia local de los `.parquet` usados en `data/snapshots_train/<run_id>/`:

```bash
python scripts/train_model.py
# o mediante el entry point instalado:
smartrebalance-train
```

Para entrenar en pruebas rápidas **sin duplicar** los ficheros `.parquet` en disco (`"data_snapshot_dir": null`):

```bash
python scripts/train_model.py --no-snapshot-data
```

Para aislar una nueva versión del modelo sin sobrescribir `lgbm_v1/` (también admite `--gold-dir` y `--snapshots-dir`):

```bash
python scripts/train_model.py --output-dir models/lgbm_v2
```