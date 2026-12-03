# Entrega 03 — Machine Learning: Predicción Multi-Horizonte de Ocupación (`SmartRebalance ZGZ`)

**Proyecto:** SmartRebalance ZGZ (Sistema de Redistribución Inteligente para Bizi Zaragoza)  
**Archivo de entregable:** `docs/entregas/03_machine_learning.md`  
**Cuadernos de experimentación asociados:** `notebooks/modelado_predictivo.ipynb` y `notebooks/EDA_prediccion_saturacion.ipynb` (sobre el *snapshot* reproducible `data/gold_snapshot_ml_20261122/`)  
**Módulos de código asociados:** `src/modeling/` (`features.py`, `train.py`, `predict.py`) y orquestadores `scripts/train_model.py` / `scripts/predict_model.py`

---

## 1. Qué problema resuelve el modelo

### 1.1. Necesidad del producto y decisión que habilita

El sistema público de bicicleta compartida **Bizi Zaragoza** cuenta con **276 estaciones** distribuidas por toda la ciudad, pero dispone de una flota logística muy restringida: únicamente **6 furgonetas** operando en turnos de **24 horas** con una capacidad física máxima de **22 bicicletas por vehículo**.

Si el equipo logístico actúa únicamente de forma reactiva (acudiendo cuando una estación ya marca $0\%$ o $100\%$ de ocupación), llega tarde al pico de demanda. El módulo de Machine Learning resuelve un problema de **predicción supervisada de series temporales tabulares multi-horizonte (regresión continua con derivación de alertas operativas)** que anticipa la ocupación futura de cada estación a $+1\text{ hora}$ (alerta inminente), $+2\text{ horas}$ y $+3\text{ horas}$ (planificación táctica previa a horas punta).

* **Quién utiliza el resultado y para qué:**
  1. **Jefes de turno y operarios de logística (a través del frontal):** Visualizan qué estaciones entrarán en riesgo de vaciado ($< 20\%$) o saturación ($> 80\%$) antes de que ocurra el colapso, permitiendo priorizar intervenciones preventivas.
  2. **Capa de decisión / planificador de rutas:** Consume las predicciones continuas $\hat{y}_{s, t+h}$ y las alertas calibradas junto con la ocupación actual $y_{s, t}$ para estimar la demanda neta de bicicletas a retirar o reponer por estación.

---

## 2. Datos de entrada y salida

Partiendo de la **Capa Gold** consolidada en la Entrega 02 (`df_gold.parquet`, `dim_stations.parquet` y `dim_calendar.parquet`), el experimento principal reproducible se ejecuta sobre la instantánea congelada de **23 días naturales** (`data/gold_snapshot_ml_20261122/`, del `31/10/2026` al `22/11/2026`: **782.736 registros 100 % reales** filtrados con `is_estimated == 0` a granularidad de 10 minutos sobre **276 estaciones** y **2.836 instantes de captura**). Tras alinear los retardos y los horizontes futuros, se obtiene una matriz supervisada de **766.610 muestras válidas**.

### 2.1. Variable objetivo (Salida esperada)

Para cada estación $s$ e instante de consulta $t$, se entrenan tres modelos independientes correspondientes a los horizontes tácticos $h \in \{1\text{ h}, 2\text{ h}, 3\text{ h}\}$:

* **`target_occ_1h`, `target_occ_2h`, `target_occ_3h`:** Porcentaje de ocupación física real observada (`occupancy_pct = bikes_available / capacity`, en $[0, 1]$), alineado mediante `merge_asof` con tolerancia estricta de $10\text{ minutos}$ en $+1\text{ h}$, $+2\text{ h}$ y $+3\text{ h}$.
* **Desacoplamiento de recomendaciones externas:** Los valores sugeridos por la API de origen (`bikesToMove`) nunca se emplean como verdad observada (*ground truth*).

### 2.2. Variables de entrada disponibles en el momento de uso ($\le t$)

La ingeniería de características está centralizada en `src/modeling/features.py` (**30 predictores por horizonte**, compartidos entre entrenamiento e inferencia para evitar *training-serving skew*) bajo **causalidad estricta**:

* **Estado físico actual y capacidad ($t$):** `occupancy_pct`, `bikes_available`, `anchors_free`, `capacity` y `disabled_units` (unidades bloqueadas por avería o mantenimiento: `capacity - bikes_available - anchors_free`).
* **Ubicación e identidad espacial:** `station_id_cat` (variable categórica nativa de las 276 estaciones), `latitude` y `longitude`.
* **Retardos, velocidad y volatilidad ($\le t$):** Retardos exactos mediante `merge_asof` (`occ_lag_10m`, `occ_lag_30m`, `occ_lag_1h`, `occ_lag_24h`, `occ_lag_7d`), velocidad de cambio reciente (`delta_occ_30m`, `delta_occ_1h`) y volatilidad móvil de la última hora (`rolling_std_1h`).
* **Perfil basal causal ($\le t$):** `causal_hist_occ_mean` (media histórica acumulada usando exclusivamente días previos del mismo `(station_id, day_type_effective, hour)`) y desviación frente al patrón esperado (`occ_diff_vs_hist_mean`).
* **Huella logística de furgonetas ($\le t$):** Variación brusca en 10 minutos (`delta_bikes_10m`), indicador de salto logístico (`is_logistic_jump` cuando $|\Delta \text{bicis}_{10\text{m}}| \ge 8$) y acumulado en la última hora (`logistic_jumps_last_1h`).
* **Codificación cíclica y calendario determinista ($t$ y $t+h$):** Componentes trigonométricas de hora y día de la semana (`hour_sin`, `hour_cos`, `dow_sin`, `dow_cos`), indicadores de fin de semana y festivo (`is_weekend_flag`, `is_holiday`) y variables conocidas de la hora objetivo (`target_hour_sin_{h}h`, `target_hour_cos_{h}h`, `target_is_weekend_{h}h`).

### 2.3. Control de riesgos, *Data Leakage* y calidad

1. **Prevención de fuga temporal (*Anti-Leakage*):** Ninguna variable agregada de `dim_calendar` ni perfiles globales estáticos de `dim_patterns` se incorporan vulnerando su marca de disponibilidad temporal (`available_at <= timestamp`). El perfil basal `causal_hist_occ_mean` se calcula de forma estrictamente expansiva (*expanding window*) y la calibración de umbrales de saturación se ejecuta exclusivamente sobre `df_val`.
2. **Trazabilidad y reproducibilidad:** El pipeline de entrenamiento (`src/modeling/train.py`) registra la huella criptográfica **SHA-256** de las tablas Gold de entrada en `models/lgbm_v1/metadata.json`, mantiene un historial acumulativo en `models/lgbm_v1/training_history.jsonl` y permite congelar automáticamente los *snapshots* de entrenamiento (`data/snapshots_train/<run_id>/`).
3. **Auditoría de lecturas *offline*:** En `notebooks/modelado_predictivo.ipynb` (Sección 1.3) se auditan las capturas puntuales donde la API reporta simultáneamente `bikes_available == 0` y `anchors_free == 0`, dejándolas trazadas como limitación conocida de calidad de origen.

---

## 3. Baseline y selección de modelos

Para justificar la complejidad del modelo elegido, se comparan tres niveles de modelado exactamente sobre las mismas particiones temporales:

1. **Baselines de referencia:**
   * **Baseline 1 — Persistencia (*Naive*):** Asume que la ocupación futura será igual a la actual ($\hat{y}_{s, t+h} = y_{s, t}$). Es una referencia exigente a $+1\text{ h}$ por la autocorrelación de la serie, pero degrada con rapidez a $+2\text{ h}$ y $+3\text{ h}$.
   * **Baseline 2 — Perfil Histórico Causal:** Predice la media histórica acumulada hasta $t$ para esa estación, tipo de día y hora objetivo.
   * **Baseline 3 — Regresión Lineal Regularizada (`Ridge`):** Modelo lineal con estandarización numérica y codificación de estaciones.

2. **Alternativas de Machine Learning no lineal:**
   * **Random Forest Regressor:** Ensamble de árboles de decisión con control de profundidad y tamaño mínimo de hoja.
   * **XGBoost Regressor:** *Gradient Boosting* basado en histogramas con *early stopping*.
   * **LightGBM Regressor (Base y optimizado con Optuna):** *Gradient Boosting* orientado a hojas con soporte nativo para `station_id_cat`, función objetivo `regression` evaluada por `MAE`, *early stopping* sobre `df_val` y ajuste bayesiano de hiperparámetros con **Optuna** específico para cada horizonte ($+1\text{ h}, +2\text{ h}, +3\text{ h}$).

---

## 4. Validación y evaluación

### 4.1. Estrategia de partición temporal con embargo

Para impedir cualquier fuga de información entre particiones derivada del solapamiento de los horizontes futuros ($+3\text{ h}$) y de la tolerancia de búsqueda de `merge_asof` ($+10\text{ min}$), se aplica una **partición cronológica estricta (`70 % / 15 % / 15 %`)** sobre marcas temporales completas, separada por **ventanas de embargo**:

* **Entrenamiento (`df_train`):** `531.458` registros.
* **Validación (`df_val`):** `109.848` registros, empleado para *early stopping*, selección de modelo, optimización con **Optuna** y **calibración *anti-leakage* de los umbrales de saturación**.
* **Test ciego (`df_test`):** `114.816` registros (`44,23 %` laborables / `55,77 %` fin de semana), reservado exclusivamente para la evaluación final fuera de muestra.
* **Auditoría y refuerzo del embargo:** La prueba de sensibilidad en `notebooks/modelado_predictivo.ipynb` (Sección 13) verificó `0` filas en riesgo de cruce de frontera sobre el *snapshot* de 23 días (`margen real ≈ 3 h 20 min`). Para blindar futuros reentrenamientos, el embargo en `src/modeling/train.py` se amplió formalmente a **$3\text{ h } 10\text{ min}$ (`190 min`)**.

### 4.2. Métricas orientadas al negocio

* **Métricas continuas:** **MAE** (error absoluto medio en puntos de ocupación, traducible directamente a bicicletas mediante $\text{MAE} \times \text{capacidad}$), **RMSE** y $R^2$.
* **Métricas operativas de eventos críticos:** **F1-Score**, **Precisión** y **Recall** en la detección temprana de **estación vacía ($< 20\%$)** y **estación saturada ($> 80\%$)**, contrastando el umbral base fijo (`0,80`) frente al umbral calibrado en `df_val`.

### 4.3. Resultados en Validación y Evaluación Ciega (`df_test`)

En validación (`df_val`), **LightGBM optimizado con Optuna** supera de forma consistente a todos los *baselines*, Random Forest, XGBoost y la configuración base, alcanzando un MAE de **`0,0903`** ($+1\text{ h}$), **`0,1120`** ($+2\text{ h}$) y **`0,1231`** ($+3\text{ h}$).

La siguiente tabla resume el rendimiento fuera de muestra en `df_test` frente a la Persistencia (*Naive*), incorporando la calibración de umbrales de saturación validada en `notebooks/EDA_prediccion_saturacion.ipynb`:

| Horizonte | Val MAE | Test MAE (LightGBM) | Test MAE (Naive) | Test RMSE | Test $R^2$ | F1 Vacía ($< 20\%$) | Recall Vacía ($< 20\%$) | F1 Sat. Base ($> 80\%$) | Umbral Calibrado (`df_val`) | F1 Sat. Calibrada (`df_test`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **$+1\text{ h}$** | `0,0903` | **`0,0938`** | `0,0999` | `0,1335` | `0,7333` | `0,8464` | `0,8490` | `0,3888` | $74,0\%$ | **`0,4985`** |
| **$+2\text{ h}$** | `0,1120` | **`0,1190`** | `0,1411` | `0,1624` | `0,6058` | `0,7921` | `0,7675` | `0,2348` | $70,0\%$ | **`0,4018`** |
| **$+3\text{ h}$** | `0,1231` | **`0,1318`** | `0,1702` | `0,1755` | `0,5383` | `0,7573` | `0,7115` | `0,1702` | $65,0\%$ | **`0,3694`** |

* **Comparativa frente a los *baselines*:**
  * En **$+1\text{ h}$**, LightGBM mejora a *Naive* en MAE (`0,0938` vs. `0,0999`), RMSE (`0,1335` vs. `0,1592`), $R^2$ (`0,7333` vs. `0,6212`) y F1 Vacía (`0,8464` vs. `0,8339`), aunque la ganancia en MAE es moderada (`0,61 pp`) por la alta inercia a corto plazo.
  * En los **horizontes tácticos $+2\text{ h}$ y $+3\text{ h}$**, el aprendizaje automático aporta el mayor valor diferencial: en $+2\text{ h}$ reduce el MAE a `0,1190` ($R^2 = 0,6058$) frente a *Naive* (`MAE = 0,1411`, $R^2 = 0,3230$) y *Ridge* (`MAE = 0,1430`, $R^2 = 0,4527$); en $+3\text{ h}$ mantiene `MAE = 0,1318` ($R^2 = 0,5383$) frente al deterioro severo de *Naive* (`MAE = 0,1702`, $R^2 = 0,0713$).
* **Verificación de escalabilidad con más histórico:** Un reentrenamiento posterior del mismo pipeline sobre **32 días** (`1.142.364` filas, `31/10/2026` – `01/12/2026`, ampliando el tope de iteraciones `MAX_N_ESTIMATORS` a `2000` con `early_stopping = 50`) confirmó la mejora progresiva al acumular más datos, reduciendo el `Test MAE` a **`0,0929` ($+1\text{ h}$)**, **`0,1162` ($+2\text{ h}$)** y **`0,1281` ($+3\text{ h}$)**, y elevando en $+3\text{ h}$ el $R^2$ a `0,5427` y el `F1 Sat. Calibrada` a **`0,4280`**.

### 4.4. Análisis de errores, explicabilidad (SHAP) y limitaciones

* **Explicabilidad global (SHAP):** El análisis `TreeExplainer` confirma relaciones físicas coherentes, combinando la inercia reciente (`occupancy_pct` y retardos cortos), la identidad espacial (`station_id_cat`), la velocidad de cambio reciente y las componentes cíclicas horarias tanto de $t$ como de $t + h$.
* **Patrón horario y espacial del error:** El MAE es mínimo de madrugada (`02:00–04:00`: ~`5,4 %` en $+1\text{ h}$, ~`8,4 %` en $+2\text{ h}$, ~`10,2 %` en $+3\text{ h}$) y máximo en la franja vespertina (`18:00–20:00`: ~`12,2 %` / `14,5 %` / `15,8 %`). Espacialmente en $+2\text{ h}$, los mayores errores se concentran en nodos de altísima rotación (`75-Salvador Allende`: `0,2239`; `109-H. Miguel Servet`: `0,2063`; `91-S. Francisco: Fdo. Católico`: `0,2046`), mientras que las estaciones periféricas estables registran errores por debajo del `5 %` (`231-Heroínas Sitios: Gómara`: `0,0344`).
* **Diagnóstico de saturaciones extremas (`notebooks/EDA_prediccion_saturacion.ipynb`):**
  * **Causa raíz:** Los episodios saturados ($> 80\%$) representan solo ~`4,8 %` de las observaciones, por lo que el regresor entrenado bajo MAE suaviza los picos extremos y subestima la ocupación en episodios de llenado real (media real `91,0 %`) en **`-20,24 pp` ($+1\text{ h}$)**, **`-28,61 pp` ($+2\text{ h}$)** y **`-33,31 pp` ($+3\text{ h}$)**.
  * **Solución adoptada (*Threshold Tuning* en `df_val`):** Mantener intacta la predicción continua `pred_lgbm_{h}h` (para no distorsionar el MAE ni el volumen de bicis a mover) y calibrar dinámicamente en `df_val` el umbral de alerta de saturación por horizonte (`74,0 %`, `70,0 %` y `65,0 %`), elevando el `F1 Saturada` en `Test` hasta `0,4985` / `0,4018` / `0,3694` mientras los falsos positivos mantienen ocupaciones reales elevadas (`60,9 %`–`65,5 %`). Se descartó añadir un clasificador binario paralelo (`LGBMClassifier`) al aportar ganancias marginales (`+0,0195` en $+2\text{ h}$ y `+0,0095` en $+3\text{ h}$) que no justifican duplicar la arquitectura de 3 a 6 modelos.
* **Limitaciones principales:** Ausencia de variables meteorológicas (lluvia o cierzo fuerte alteran los patrones históricos), falta de telemetría GPS directa de las furgonetas (mitigada parcialmente mediante *proxies* de saltos logísticos) y presencia minoritaria de lecturas *offline* (`bikes_available == 0` y `anchors_free == 0`).

---

## 5. Decisión y uso en el producto

### 5.1. Solución elegida y suficiencia para el MVP

Se selecciona **`LightGBMRegressor` multi-horizonte optimizado con Optuna ($+1\text{ h}, +2\text{ h}, +3\text{ h}$)** junto con la **calibración automática en Validación de umbrales de alerta de saturación**, empaquetado de forma reproducible en `src/modeling/` (`scripts/train_model.py` y `scripts/predict_model.py`).

* **Por qué es suficiente para el MVP:** Un error medio de ~`1,8–2,4` bicicletas en $+1\text{ h}$ y $+2\text{ h}$, combinado con una detección sólida de vaciados (`F1 Vacía` entre `0,7573` y `0,8464`) y alertas de saturación calibradas por horizonte, ofrece una señal suficientemente precisa para priorizar qué estaciones requieren intervención preventiva antes de alcanzar el colapso.

### 5.2. Contrato de salida para el producto (`data/predictions/predictions_lgbm.parquet`)

El archivo exportado por `scripts/predict_model.py` proporciona directamente las predicciones continuas y las banderas de alerta que consumirá el frontal y la capa de planificación de rutas:

| Campo | Tipo | Significado y uso en el producto |
| :--- | :--- | :--- |
| `station_id` | `int` | Identificador único de la estación (cruce con `dim_stations` para nombre, coordenadas y capacidad). |
| `timestamp` | `datetime` | Marca temporal de emisión de la predicción (`Europe/Madrid`). |
| `hour` / `day_type_effective` | `int` / `str` | Contexto horario y tipo de día efectivo (`WEEKDAY` / `WEEKEND`). |
| `occupancy_pct` | `float [0, 1]` | Ocupación física real observada en el instante actual $t$. |
| `bikes_available` / `anchors_free` | `int` | Disponibilidad física real observada en $t$. |
| `pred_lgbm_1h`, `pred_lgbm_2h`, `pred_lgbm_3h` | `float [0, 1]` | Predicción continua de ocupación a $+1\text{ h}$, $+2\text{ h}$ y $+3\text{ h}$ (base para estimar bicicletas esperadas). |
| `pred_empty_1h`, `pred_empty_2h`, `pred_empty_3h` | `int8 {0, 1}` | Alerta binaria de riesgo de vaciado (`pred_lgbm_{h}h < 0.20`). |
| `pred_sat_1h`, `pred_sat_2h`, `pred_sat_3h` | `int8 {0, 1}` | Alerta binaria de riesgo de saturación evaluada con el umbral calibrado en `df_val` y guardado en `metadata.json` (ej. `> 0.74`, `> 0.70`, `> 0.65`). |

* **Principales cautelas de uso en el producto:**
  * Combinar siempre la predicción futura $\hat{y}_{s, t+h}$ con el estado físico real observado $y_{s, t}$, reduciendo el peso de la predicción en días atípicos (lluvia intensa, cierzo fuerte o eventos extraordinarios como Fiestas del Pilar).
  * Utilizar las banderas calibradas `pred_sat_{h}h` para disparar alertas preventivas de llenado, pero acotar siempre cualquier orden de retirada o reposición a la capacidad física real disponible en la estación.
  * Filtrar estaciones *offline* (`bikes_available == 0` y `anchors_free == 0`) antes de mostrar alertas operativas al usuario final.