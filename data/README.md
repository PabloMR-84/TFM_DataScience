# 📂 Arquitectura y Gestión de Datos (`data/`)

Este directorio almacena todas las capas de datos del proyecto **SmartRebalance ZGZ**, organizadas siguiendo una **Arquitectura Medallón** (`raw` $\rightarrow$ `silver` $\rightarrow$ `gold`), junto con la configuración de plantilla (`fleet/`), el paquete de simulaciones del Modo Demo (`demo/`), las salidas de inferencia (`predictions/`), los planes y mapas de rutas (`routes/`, `routes_test/`), los *snapshots* locales de entrenamiento (`snapshots_train/`) y la instantánea congelada para experimentación (`gold_snapshot_ml_20261122/`).

> **Nota sobre credenciales:** El procedimiento para obtener y configurar la variable de entorno `BIZI_API_KEY` se encuentra detallado en el [`README.md` principal](../README.md). No obstante, el pipeline ETL permite ejecutarse en **modo 100 % offline** reutilizando los ficheros cacheados en `data/raw/`.

---

## 🌐 1. Procedencia de los Datos

Los datos del sistema de bicicletas públicas de Zaragoza provienen de tres fuentes abiertas principales:

1. **API de DatosBizi Zaragoza (`https://datosbizi.com/api`):**
   * **Fuente primaria:** Feed oficial **GBFS v2** del servicio Bizi Zaragoza (`https://zaragoza.publicbikesystem.net/customer/gbfs/v2/gbfs.json`), agregado y enriquecido mediante *endpoints* históricos y analíticos.
   * **Cobertura:** Las **276 estaciones** activas de la red urbana de Zaragoza.
   * **Endpoints consumidos en la ingesta:**
     * `/api/stations`: Estado instantáneo y metadatos geográficos/capacidad de las estaciones.
     * `/api/rebalancing`: Sugerencias operativas externas de redistribución.
     * `/api/rankings`: Métricas de rotación (`turnover_score`) y horas en estado crítico (`empty_hours`, `full_hours`, `problem_hours`).
     * `/api/patterns`: Curvas basales históricas de ocupación por estación, tipo de día y hora.
     * `/api/history`: Indicadores macro diarios agregados a nivel de ciudad (`demand_score`, `city_avg_occupancy`, `balance_index`).
2. **API Pública Nager.Date (`https://date.nager.at`):**
   * Utilizada durante la construcción de la dimensión calendario en la capa Gold para identificar automáticamente festivos nacionales y autonómicos (`ES-AR`), complementada con reglas locales recurrentes de Zaragoza (Cincomarzada, Fiestas del Pilar y vísperas críticas de movilidad).
3. **OpenStreetMap vía OSMnx:**
   * Grafo viario dirigido de Zaragoza (`zaragoza_drive.graphml`) utilizado para mapear las 276 estaciones al callejero real, calcular la matriz de tiempos y distancias origen-destino con Dijkstra (`dim_station_distances.parquet`), conectar la Base Logística de Cogullada y trazar las rutas calle a calle en Folium.

---

## 🗂️ 2. Estructura de Directorios

```text
data/
├── raw/                        # Capa Bronze: caché de APIs, grafo OSMnx y capturas históricas
│   ├── historical/             # [Versionado en Git] Capturas automáticas cada 10 min (Parquet diario)
│   └── zaragoza_drive.graphml  # Grafo viario de Zaragoza cacheado localmente (ignorado en Git)
├── fleet/                      # [Versionado en Git] Configuración de plantilla y turnos (40 h)
│   └── fleet_operators.json    # Conductores titulares/cobertura, cuadrante semanal y PINs de acceso
├── demo/                       # Paquete precalculado del Modo Demo (descargable en Drive; ignorado en Git)
├── silver/                     # Capa Silver: datos limpios, tipados y nodos viarios (regenerable)
├── gold/                       # Capa Gold: modelo en estrella, matriz OD y df_gold (regenerable)
├── predictions/                # Inferencia batch generada por scripts/predict_model.py (regenerable)
├── routes/                     # Planes/mapas en subcarpetas YYYY-MM-DD/ y fleet_state.json (ignorado)
├── routes_test/                # Carpeta aislada para simulaciones y pruebas de run_dispatch.py (ignorado)
├── snapshots_train/            # Copias locales de data/gold/ por <run_id> de entrenamiento (ignorado)
├── gold_snapshot_ml_20261122/  # Instantánea congelada exclusiva para reproducibilidad en notebooks/
└── README.md                   # Documentación de la arquitectura de datos
```

---

## 🥉 3. Detalle de las Capas y Directorios

### Capa Bronze / Raw (`data/raw/`)
Almacena las respuestas originales de la API sin alterar su estructura ni imputar valores, preservando los metadatos temporales de raíz (`generatedAt`, `windowStart`, `windowEnd`) para garantizar la trazabilidad, junto con el grafo viario cacheado `zaragoza_drive.graphml`.
* **Subcarpeta `data/raw/historical/` (Ingesta Automatizada):**
  * Contiene la serie temporal real de estado de las 276 estaciones capturada con una frecuencia de **10 minutos** ($144\text{ capturas/día}$ por estación).
  * Se alimenta de forma desatendida mediante un flujo de **GitHub Actions** (`extract.py`) que consolida las lecturas en archivos diarios en formato columnar **Apache Parquet** (`bizi_YYYYMMDD.parquet`) mediante escritura atómica.
  * A diferencia del resto de ficheros de datos, **esta subcarpeta sí está versionada en Git** para garantizar un histórico continuo, compartido e incremental en el repositorio.

### Plantilla y Turnos de Flota (`data/fleet/`)
* **`fleet_operators.json` (Versionado en Git):** Define la plantilla de 18 operarios (titulares y cobertura/correturnos), su asignación a las 6 unidades (`VAN_01`–`VAN_06`) por turno continuo de 8 horas (`WEEKDAY` y `WEEKEND`), el cuadrante semanal de 40 horas (`WEEKLY_ROSTER_40H`) y las claves de acceso de demostración (`OPERATOR_PINS`) consumidas por el panel de Streamlit y los mapas Folium.

### Paquete del Modo Demo (`data/demo/`)
Ignorado en `.gitignore` por peso de mapas HTML; disponible por dos vías:
* **Descarga directa (recomendada tras clonar el repositorio):** Descarga el contenido completo desde [Google Drive (`data/demo/`)](https://drive.google.com/drive/folders/14lUzigEd7Uj3w10gJnFT8jx2-6kZwKcL?usp=sharing) y ubícalo en `data/demo/`.
* **Regeneración local:** Ejecuta `python scripts/build_demo_pack.py`.
* **Contenido:** `manifest.json`, las 12 simulaciones precalculadas (`.json` y `.html` para una jornada laborable y un festivo, incluyendo incidencias urbanas), `fleet_history.jsonl` y `demo_agent_decisions.jsonl` aislados para explorar el panel de Streamlit sin credenciales ni consumo de API.

### Capa Silver (`data/silver/`)
Generada automáticamente por el módulo `src/etl/cleaning.py`. Aplica reglas deterministas de saneamiento sobre la capa Raw:
* Estandarización de nombres de columnas a `snake_case` y homogeneización estricta a **`Europe/Madrid`**.
* Preservación de valores ausentes reales mediante tipos anulables de Pandas (`Int64`).
* Validación de integridad física ($\text{capacity} > 0$, $0 \le \text{bicicletas / anclajes} \le \text{capacity}$, ocupación $\in [0.0, 1.0]$) y deduplicación por `(station_id, timestamp)`.
* Mapeo de las 276 estaciones al mayor componente fuertemente conexo del callejero (`road_network_nodes_silver.parquet`, preservado en caché salvo recálculo explícito).

### Capa Gold (`data/gold/`)
Generada automáticamente por `src/etl/models_gold.py` en formato Parquet optimizado para analítica, ML y optimización de rutas:
* **Modelo Dimensional en Estrella:** Separa entidades descriptivas (`dim_stations`, `dim_calendar`, `dim_patterns`) de los eventos granulares (`fact_station_snapshots`), junto con el informe de completitud del recolector (`coverage_report`).
* **Matriz Viaria Origen-Destino (`dim_station_distances.parquet`):** Matriz $276 \times 276$ con distancias y tiempos reales de conducción entre estaciones calculados con Dijkstra (preservada en caché durante los ETL rápidos).
* **Tabla Maestra Consolidada (`df_gold.parquet`):** Dataset unificado consumido directamente por `scripts/train_model.py` y `scripts/predict_model.py`, donde cada fila representa el estado de una estación en un instante $t$ (cada 10 minutos).
* **Reglas *Anti-Data Leakage*:** Los cruces con rankings, patrones horarios y agregados diarios de ciudad se resuelven mediante `merge_asof` hacia atrás exigiendo disponibilidad temporal estricta ($\text{available\_at} \le \text{timestamp}$). Los registros reconstruidos por arranque en frío (*Cold Start*) se aíslan en `occupancy_estimated` (`is_estimated = 1`), manteniendo intacta la verdad observada en `occupancy_pct`.
* **Trazabilidad SHA-256:** Cada entrenamiento calcula la huella digital SHA-256 de los ficheros de `data/gold/` y la registra en `models/lgbm_v1/metadata.json`.

### Predicciones de Producción (`data/predictions/`)
Generada de forma desacoplada por `scripts/predict_model.py` (o automáticamente desde `scripts/run_dispatch.py`):
* Almacena `predictions_lgbm.parquet` con el estado físico actual, las previsiones continuas a $+1\text{ h}$, $+2\text{ h}$ y $+3\text{ h}$ y las banderas binarias calibradas de vaciado/saturación.
* Constituye el contrato de entrada tanto para el agente LLM (`src/agent/`) como para el optimizador de rutas (`src/routing/`).

### Rutas Operativas y Estado de Flota (`data/routes/` y `data/routes_test/`)
Generadas por `scripts/plan_routes.py` y `scripts/run_dispatch.py` (excluidas de Git mediante `data/routes*/` en `.gitignore`):
* **`YYYY-MM-DD/route_<YYYYMMDD_HHMM>_<id>.json`:** Contrato completo `RoutePlan` archivado en subcarpeta diaria con KPIs, $\tau_{\text{mode}}$, turno continuo de 8 horas y secuencia de paradas por furgoneta.
* **`YYYY-MM-DD/route_<YYYYMMDD_HHMM>_<id>.html`:** Mapa interactivo **Folium** calle a calle con capas gratuitas sin API key (**Mapa Claro Esri** y **Callejero IGN España**).
* **`fleet_state.json`:** Foto viva en raíz con la última estación, coordenadas y carga remanente de las 6 furgonetas (activas + reserva/taller) para encadenar ciclos consecutivos.
* **`data/routes_test/`:** Espacio aislado para pruebas y simulaciones locales (incluyendo su propio `fleet_history.jsonl` para no ensuciar `logs/fleet_history.jsonl`).

### Snapshots de Entrenamiento (`data/snapshots_train/`)
Generada automáticamente por `scripts/train_model.py` (salvo `--no-snapshot-data`), ignorada en `.gitignore`:
* Guarda bajo `<run_id>/` una copia exacta de `df_gold.parquet`, `dim_stations.parquet` y `dim_calendar.parquet` usados en cada entrenamiento, permitiendo auditar y reproducir cualquier modelo histórico registrado en `models/lgbm_v1/training_history.jsonl`.

### Instantánea Congelada (`data/gold_snapshot_ml_20261122/`)
* Carpeta reservada **exclusivamente para los cuadernos de `notebooks/`** (periodo auditado de 23 días: `31 oct – 22 nov`).
* Al mantenerse aislada de la carpeta viva `data/gold/`, evita que nuevas capturas alteren las métricas, gráficos y conclusiones documentadas en la memoria del TFM. Las instrucciones de descarga de sus ficheros se detallan en [`notebooks/README.md`](../notebooks/README.md).

---

## 🔄 4. Reproducibilidad y Control de Versiones

* **Regeneración de Silver y Gold:** Las carpetas `data/silver/` y `data/gold/` están excluidas en `.gitignore` y se reconstruyen desde la raíz del proyecto con:
  ```bash
  python scripts/main_BBDD.py
  ```
* **Regeneración de Predicciones:** Excluida en `.gitignore`; se genera bajo demanda con:
  ```bash
  python scripts/predict_model.py
  ```
* **Generación de Rutas y Despacho End-to-End:** Las carpetas `data/routes/` y `data/routes_test/` están excluidas en `.gitignore` y se generan bajo demanda con:
  ```bash
  python scripts/run_dispatch.py
  ```
* **Descarga o regeneración del Modo Demo:** La carpeta `data/demo/` está excluida en `.gitignore`. Puedes descargarla directamente desde [Google Drive](https://drive.google.com/drive/folders/14lUzigEd7Uj3w10gJnFT8jx2-6kZwKcL?usp=sharing) o regenerarla en local con:
  ```bash
  python scripts/build_demo_pack.py
  ```
* **Sincronización de capturas históricas:** Para incorporar los últimos archivos diarios acumulados por el *scheduler* automático en GitHub:
  ```bash
  git pull origin main
  ```