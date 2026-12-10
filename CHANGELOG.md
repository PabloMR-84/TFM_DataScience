# Changelog

Todos los cambios notables en este proyecto serán documentados en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/),
y este proyecto adhiere a [Semantic Versioning](https://semver.org/lang/es/).


## [Unreleased]

## [0.6.5] - 2026-12-10

### Added
- **Modo Demo interactivo sin credenciales (`app/demo_portal.py`, `scripts/build_demo_pack.py`, `app/login_view.py`, `app/backend.py`):**
  - Incorporación de la pestaña **🎬 Modo Demo** (configurable mediante `ENABLE_DEMO_MODE`) para explorar las vistas de **Administrador** y **Operario** sobre 12 simulaciones precalculadas en `data/demo/` (jornada laborable y festivo, con cambios de turno, encadenamiento e incidencias urbanas con nota aclaratoria sobre el alcance de $\tau_{\text{mode}}$).
  - Generador reproducible `scripts/build_demo_pack.py` y cargadores dedicados en `app/backend.py` (`is_demo_mode_enabled`, `load_demo_manifest`, `load_demo_scenario_artifacts`, `load_demo_agent_decisions`).
- **Navegación persistente ante recargas (`F5`) (`app/sidebar.py`, `app/admin_portal.py`, `app/streamlit_app.py`, `app/demo_portal.py`):** Creación de `render_persistent_tabs()` mediante `st.segmented_control` y `st.query_params["tab"]` en todos los portales, además de persistencia en URL de `role`, `day` y `scen` en el Modo Demo y limpieza completa al cerrar sesión.
- **Modo oscuro completo y paleta corporativa Bizi Zaragoza (`app/streamlit_app.py`, `app/sidebar.py`, `app/demo_portal.py`, `app/login_view.py`, `.streamlit/config.toml`):**
  - Activación del selector de tema claro/oscuro (`☀`/`☾`) en la barra lateral y en la esquina superior izquierda de la pantalla de login con estilo unificado.
  - Diseño de tema claro corporativo **Teal Bizi** (`#0F766E`, sidebar `#EEF6F5` con borde `#D3E6E3`) y tema oscuro pizarra-petróleo (`#0B1114` / `#111B20` / `#152026` con acento `#2DD4BF`), cubriendo tarjetas `.kpi-card`, pestañas segmentadas, alertas, desplegables, campos de contraseña, bloques `st.code`, modales `@st.dialog`, tablas `st.dataframe` y gráficos Plotly (`theme=None`).

### Changed
- **Refinamiento visual y homogeneización de vistas (`app/views/dispatch_view.py`, `app/views/fleet_view.py`, `app/views/shifts_view.py`, `app/views/audit_view.py`, `app/streamlit_app.py`):**
  - Sustitución de los 4 `st.metric` de **Mi hoja de ruta** por tarjetas `.kpi-card` homogéneas e incremento del espaciado inferior global (`.block-container`).
  - Compactación de la píldora de unidades en reserva (`Base: U04, U05, U06`) con *tooltip* completo en `fleet_view.py`.
  - Extensión del código de color por rol operativo a *Toda la plantilla* del operario, limpieza de la columna `Unidad` en el cronograma de 24 h y orden cronológico + etiquetas dinámicas de base en tarjetas de relevo nocturno (`22:00–06:00`) en `shifts_view.py`.
  - Ajuste de márgenes de eje Y (`l=56`, `title_standoff=10`), leyendas horizontales y separadores visuales (`<hr>`) en `audit_view.py`.
  - Texto justificado con partición silábica en español (`lang="es"`, `hyphens: auto`) en la descripción del Modo Demo y avisos de incidencia.
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `README.md`, `app/README.md`, `data/README.md`, `.gitignore`, `CHANGELOG.md`):** Actualización a versión `0.6.5`, exclusión de `data/demo/` en `.gitignore` y sincronización de la documentación.

## [0.6.4] - 2026-12-09

### Added
- **Cuarta pestaña de Auditoría operativa, LLMOps y MLOps en el Portal de Administrador (`app/views/audit_view.py`, `app/admin_portal.py`, `app/backend.py`):**
  - Integración de **📊 Auditoría y MLOps** en `app/admin_portal.py` y nuevo cargador `load_training_history()` en `app/backend.py` para `models/lgbm_v1/training_history.jsonl`.
  - Rediseño modular de `app/views/audit_view.py` en 3 sub-vistas mediante `st.segmented_control` (**📈 Histórico operativo**, **🤖 Auditoría LLMOps** y **🧠 Modelo y MLOps**), con tarjetas `.kpi-card` protegidas contra desbordamiento, gráficos Plotly rediseñados (ejes horizontales, leyenda inferior, franjas de régimen y media global en leyenda), banda de trazabilidad con huella `SHA-256` desplegable (`ⓘ`), tablas con recorte limpio (`…`), modales `@st.dialog` (**⛶ Ampliar tabla**) con expansión `:hover` (`ⓘ`) para textos largos/hashes íntegros y exportación `.csv`.
- **Control nativo de centrado en el mapa Folium (`app/views/dispatch_view.py`):** Inyección de un botón de centrado (`⌖`) acoplado a la barra de zoom (`+`/`-`) de Leaflet para ambos perfiles (Administrador y Operario), reencuadrando automáticamente las polilíneas activas con `fitBounds`.
- **Parada `0` (Salida) en hojas de ruta detalladas (`app/views/fleet_view.py`):** Incorporación de una fila inicial atenuada en la tabla HTML por unidad para visibilizar el punto de origen encadenado o salida desde Base Cogullada y su carga inicial sin alterar la exportación `.csv`.

### Changed
- **Sistema unificado de tarjetas KPI (`.kpi-card`) (`app/streamlit_app.py`, `app/views/dispatch_view.py`, `app/views/fleet_view.py`, `app/views/shifts_view.py`):** Estandarización mediante clase CSS global (borde fino, altura mínima uniforme y alineación vertical centrada) en todas las vistas, manteniendo el despliegue `:hover` (`ⓘ`) en *Guardia / Reserva*.
- **Refinamiento visual y usabilidad en Mapa, Flota y Turnos (`app/views/dispatch_view.py`, `app/views/fleet_view.py`, `app/views/shifts_view.py`):**
  - Reubicación del desplegable **Detalle técnico · $\tau_{\text{mode}}$** entre las tarjetas KPI y el mapa Folium en modo Administrador.
  - Incorporación del día de la semana y fecha `DD-MM-YYYY` en la primera tarjeta KPI de Flota y aplicación de estilo condicional en la tabla resumen (`_style_fleet_summary`).
  - Simplificación de encabezados del cronograma 24 h (`Unidad 01 · 24/24 h en calle`), incorporación de divisores verticales discontinuos naranjas en cada relevo de operario y código de color por rol operativo en el cuadrante semanal (`_style_admin_weekly_summary`).
- **Aviso contextual de modo oscuro en barra lateral (`app/sidebar.py`):** Sustitución del cambio de tema en el botón `☾` por un `st.popover` anclado que informa de su disponibilidad próxima manteniendo el tema claro activo.
- **Empaquetado y documentación (`pyproject.toml`, `app/README.md`, `CHANGELOG.md`):** Actualización a versión `0.6.4` y sincronización de la documentación del frontal web.

## [0.6.3] - 2026-12-09

### Added
- **Hoja de ruta integrada y nuevo cuadrante interactivo para operarios (`app/views/dispatch_view.py`, `app/views/shifts_view.py`, `app/streamlit_app.py`):**
  - Incorporación de la tabla paso a paso (**Mi hoja de ruta**) en HTML directamente bajo el mapa Folium para el operario autenticado, con columnas estandarizadas (`Parada`, `Recogida`/`Entrega`, `Hora llegada`).
  - Rediseño completo de **📅 Turnos y cuadrante** con navegación unificada (**👤 Mi cuadrante** y **📋 Toda la plantilla**), barra de 8 botones estilo tarjeta (`Resumen general` + `Lun–Dom`), línea temporal de `24 h` de la unidad, tarjetas de coordinación de relevos y sub-vista de **Horario por día (`00:00 – 24:00`)** diferenciando compañeros (verde) y usuario activo (naranja).
- **Desplegable técnico enriquecido con explicabilidad del Agente τ (`app/views/dispatch_view.py`, `app/admin_portal.py`):** Conexión de `find_matching_agent_decision()` en el portal de administrador para mostrar en **Mapa de rutas** la fuente de decisión (**Agente τ (LLM)** / respaldo / manual), el reparto porcentual reactivo vs. predictivo, el origen de flota, el estado y tiempo de cómputo del solver OR-Tools (`solver_runtime_sec`), la justificación textual y los factores clave.

### Changed
- **Salida en vacío desde Base Cogullada (`src/routing/config.py`):** Ajuste de `INITIAL_LOAD` de `11` a `0` para que las furgonetas inicien jornada vacías desde Cogullada y realicen primero recogidas antes de reponer.
- **Separación estricta de roles y mejora de barra lateral (`app/sidebar.py`, `app/admin_portal.py`):** Restricción del campo de incidencias urbanas, el botón **🔄 Generar nuevo despliegue** y **🗑️ Borrar caché de rutas** al perfil **Administrador**, con reinicio automático del aviso al mensaje por defecto tras cada despliegue exitoso, *tooltip* explicativo del alcance del prototipo y anclaje inferior del bloque de cierre de sesión sin *scroll* innecesario.
- **Rediseño visual y unificación terminológica de flota (`app/views/fleet_view.py`, `app/backend.py`, `src/routing/export.py`):**
  - Traducción visual unificada a `Unidad 01` – `Unidad 06` (`format_unit_name()`) y textos 100 % en español (*Laborable* / *Festivo* / *Fin de semana*, *furgonetas*).
  - Sustitución de `Aprox.` por **Traslado** en tarjetas KPI, tablas, gráfico apilado y leyenda del mapa Folium para evitar ambigüedad con *"aproximadamente"*.
  - Compactación de la tabla resumen integrando también las unidades en reserva (`Base Cogullada`), alineación del selector de unidad con la descarga `.csv`, tabla HTML con píldoras de color en `Acción` y curva de carga coloreada con `VAN_COLORS` del mapa.
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `app/README.md`, `src/README.md`, `data/README.md`, `.gitignore`):** Actualización a versión `0.6.3`, sincronización de la documentación modular (incluyendo `data/fleet/fleet_operators.json` y subcarpetas diarias `YYYY-MM-DD/`) y mejora de estructura y comentarios en `.gitignore`.

### Fixed
- **Resolución de días festivos en turnos y leyenda del mapa (`app/backend.py`, `src/routing/export.py`, `src/routing/cli.py`):** Incorporación de `_resolve_effective_day_type()` sobre `dim_calendar.parquet` en `get_shift_overview()` y propagación de `day_type_effective` a `export_routes_map_html()` para evitar que un festivo entre semana muestre dotación de `WEEKDAY` o deje unidades sin operario titular (añadiendo además respaldo explícito `Refuerzo / Sin titular`).
- **Tope físico de 6 unidades en cuadrante de cobertura (`app/views/shifts_view.py`):** Etiquetado como **Guardia / Reserva en base** de los operarios de cobertura que no cubren vacante de vehículo ese día, excluyéndolos del contador de unidades simultáneas en calle.
- **Arranque del punto de entrada (`app/streamlit_app.py`):** Corrección de la indentación del bloque `if __name__ == "__main__":` para garantizar la invocación de `main()`.

## [0.6.2] - 2026-12-08

### Added
- **Pipeline de reentrenamiento y promoción *Champion vs. Challenger* (`src/modeling/retrain.py`, `scripts/retrain_model.py`, `pyproject.toml`):** Implementación del flujo *end-to-end* (`run_retrain_and_promote()`, *entry point* CLI `smartrebalance-retrain`) que sincroniza históricos desde GitHub, regenera las capas Silver/Gold de forma desatendida, entrena un modelo **Challenger** aislado en `models/lgbm_candidate/`, evalúa el **Champion** vigente (`models/lgbm_v1/`) sobre el mismo `df_test` reciente y lo promueve únicamente si mejora el **MAE ponderado** (`+1h`: 50 %, `+2h`: 35 %, `+3h`: 15 %) por encima de `--min-improvement` (`0,0005`), archivando el modelo previo en `models/archive/` y auditando el veredicto en `training_history.jsonl`.

### Changed
- **Reentrenamiento y promoción del modelo campeón con 39 días (`models/lgbm_v1/metadata.json`, `models/lgbm_v1/training_history.jsonl`):** Ejecución del flujo *Champion vs. Challenger* sobre `1.410.636` filas (`31 oct – 08 dic 2026`), superando al modelo anterior en los tres horizontes (`Test MAE = 0,0893 / 0,1159 / 0,1281` vs. `0,0903 / 0,1170 / 0,1302`; mejora ponderada de `+0,00120`; `F1 Sat. Calib. = 0,5598 / 0,4569 / 0,4060` con umbrales `73 % / 68 % / 67 %`) y promoviéndolo automáticamente a producción.
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `models/README.md`, `scripts/README.md`, `src/README.md`, `.gitignore`):** Actualización a versión `0.6.2`, documentación de `retrain.py`, del CLI `smartrebalance-retrain` y de la *Model Card* actualizada a 39 días, y exclusión de `models/lgbm_candidate/` y `models/archive/` en `.gitignore`.

### Fixed
- **Exclusión de registros `UNAVAILABLE` con `NaN` en características (`src/modeling/features.py`):** Incorporación del filtro `occupancy_pct.notna()` en `prepare_observed_base()` para descartar capturas sin dato ni patrón basal (`0,06 %` de Gold) antes de calcular retardos o métricas Naive, evitando `ValueError: Input contains NaN`.
- **Compatibilidad de limpieza en Windows / Google Drive (`src/modeling/retrain.py`):** Sustitución de `shutil.rmtree()` por `_clear_directory_files()` al vaciar `models/lgbm_candidate/` para evitar bloqueos `PermissionError: [WinError 5]` en carpetas sincronizadas.

## [0.6.1] - 2026-12-08

### Added
- **Control de acceso por roles y persistencia de sesión (`app/login_view.py`, `app/admin_portal.py`, `app/backend.py`, `app/streamlit_app.py`):** Pantalla inicial de acceso con dos perfiles (**Operario** mediante desplegable de plantilla + PIN individual y **Administrador** validado contra `ADMIN_PASSWORD` en `.env`/`.streamlit/secrets.toml`), envío con tecla **Enter** y persistencia de sesión ante recargas (`F5`) mediante tokens firmados con HMAC en `st.query_params`.
- **Gestión de plantilla y cuadrante semanal de 40 h (`data/fleet/fleet_operators.json`, `app/views/shifts_view.py`):** Definición de la plantilla de 18 operarios asignados a turnos continuos de 8 h (`WEEKDAY` / `WEEKEND`) respetando las 40 horas semanales y el descanso mínimo entre turnos, junto con la nueva pestaña **📅 Turnos y cuadrante** (resumen personal con tira semanal y tabla filtrable de toda la plantilla).
- **Barra lateral modular, tema claro/oscuro y borrado de caché (`app/sidebar.py`, `app/backend.py`):** Extracción de la barra lateral a un módulo dedicado con selector monocromático de tema claro/oscuro, botón **🗑️ Borrar caché de rutas** (`clear_routes_cache()` para resetear la salida a Base Cogullada sin borrar `fleet_history.jsonl`) y botón **🚪 Cerrar sesión**.

### Changed
- **Organización diaria de rutas generadas (`src/routing/cli.py`, `app/backend.py`):** Los artefactos `route_*.json` y `route_*.html` se guardan ahora agrupados en subcarpetas diarias `YYYY-MM-DD/` dentro de `data/routes/` y `data/routes_test/`, manteniendo `fleet_state.json` y `fleet_history.jsonl` en la raíz del directorio de salida y actualizando la carga/limpieza con búsqueda recursiva (`rglob`).
- **Mejoras visuales en KPIs, mapa Folium y vista de flota (`app/views/dispatch_view.py`, `app/views/fleet_view.py`, `src/routing/export.py`, `.streamlit/config.toml`):** Rediseño compacto de los 4 KPIs superiores, incorporación de la columna **Operario** en la tabla de flota y selector de hojas de ruta, leyenda Folium colapsada con indicador de color (`🔵 01 · Nombre`), botón **Seleccionar todo / Ocultar todas**, enfoque automático en la ruta del operario conectado y estabilización del *scroll* horizontal (`scrollbar-gutter: stable`).
- **Optimización de inferencia batch (`src/modeling/predict.py`):** Recorte automático a una ventana deslizante de los últimos 30 días en `run_batch_inference()` para acelerar la construcción de características sin pérdida de precisión en los retardos (`24h`/`7d`) ni en el perfil histórico causal.
- **Empaquetado y documentación (`pyproject.toml`, `README.md`, `app/README.md`, `CHANGELOG.md`):** Actualización a versión `0.6.1` y sincronización de la documentación con la arquitectura de roles, plantilla semanal y archivo diario de rutas.

## [0.6.0] - 2026-12-03

### Added
- **Panel operativo interactivo en Streamlit (`app/` y `.streamlit/config.toml`):** Desarrollo del centro de control web para el jefe de turno conectado directamente a `src/orchestration/` y `src/routing/` sin `subprocess`, con estado persistido en `st.session_state` y ejecución segura (`auto_confirm=True`):
  - `app/backend.py`: Capa puente para carga de secretos (`.env` y `.streamlit/secrets.toml`), invocación de `run_dispatch_cycle()`, resolución de turnos continuos de 8 horas (`resolve_shift_fleet_plan`, `split_fleet_by_shift`) y lectura en vivo de `fleet_history.jsonl`, `logs/agent_decisions.jsonl` y `models/lgbm_v1/metadata.json`.
  - `app/streamlit_app.py`: Layout principal y barra lateral de control del jefe de turno (conmutador de entorno `data/routes_test/` vs. `data/routes/`, selector de *timestamp* objetivo, detección automática de `fleet_state.json`, controles de continuidad/turnos/cascada, atajos `skip_etl` y `skip_predict`, y regulación de $\tau_{\text{mode}}$ mediante agente LLM o *override* manual).
  - `app/views/dispatch_view.py`: Tarjetas KPI del `RoutePlan`, ficha explicable de decisión de $\tau_{\text{mode}}$ (`LLM_AGENT` / `FALLBACK` / `MANUAL`), mapa interactivo Folium (Esri + IGN) embebido y descargas directas de `.json` y `.html`.
  - `app/views/fleet_view.py`: Resumen del turno continuo de 8 horas, visibilización explícita de furgonetas en reserva/mantenimiento (`standby_vans`), gráfico apilado en **Plotly** de tiempos (`Aproximación` vs. `Ruta operativa`), hojas de ruta por furgoneta con perfil de carga (`0–22`) y exportación a `.csv`.
  - `app/views/audit_view.py`: Panel de auditoría operativa (`fleet_history.jsonl`), trazabilidad LLMOps (`logs/agent_decisions.jsonl` con evolución de $\tau_{\text{mode}}$, regímenes, latencia y tasa de *fallback* en **Plotly**) y ficha de trazabilidad del modelo LightGBM activo.
  - `app/README.md` y `.streamlit/config.toml`: Documentación modular del frontal web y tema visual corporativo.

### Changed
- **Empaquetado, dependencias y documentación (`pyproject.toml`, `requirements.txt`, `README.md`):** Actualización a versión `0.6.0`, incorporación del grupo de dependencias opcionales `[app]` (`streamlit>=1.38.0`, `plotly>=5.24.0`), sincronización de `requirements.txt` y actualización de `README.md` con la estructura de `app/` y `.streamlit/`, instalación de `.[app]` e instrucciones de arranque del panel web.

## [0.5.0] - 2026-12-03

### Added
- **Orquestador operativo end-to-end (`src/orchestration/dispatch.py`, `src/orchestration/__init__.py`, `scripts/run_dispatch.py`):** Despacho unificado de flota en bloque (`smartrebalance-dispatch`) que encadena ETL rápido (con caché de APIs y matriz viaria), inferencia *batch* LightGBM (`72h`), detección automática de origen (`depot` vs. `fleet_state.json`), regulación autónoma con el agente LLM, optimización CVRPPD con OR-Tools y registro acumulativo de trazabilidad en `fleet_history.jsonl`. Incluye aislamiento de pruebas (`--output-dir`, `--clean-output`, `--reset-depot`, `--skip-etl`, `--skip-predict`, `--full-fleet`, `--no-cascade`).
- **Calendario de turnos continuos de 8 horas (`src/routing/shifts.py`):** Implementación de `SHIFT_SCHEDULES`, `resolve_shift_fleet_plan()` y `split_fleet_by_shift()` con inicios escalonados sin turnos partidos, calibrado sobre 33 días reales de Zaragoza (`WEEKDAY`: 13 turnos continuos / 104 h-furgoneta, `-27,8 %` vs. 6 vans fijas 24 h; `WEEKEND`: 10 turnos continuos / 80 h-furgoneta, `-44,4 %`), manteniendo la persistencia de las 6 furgonetas en `fleet_state.json` (activas en turno + reserva/taller).
- **Política adaptativa en cascada de 3 niveles (`src/routing/demand.py`, `src/routing/config.py`):** Extensión de `build_station_demands()` con jerarquía estricta de `drop_penalty` en OR-Tools:
  - *Nivel 1 (Tier 1 Crítico):* Estaciones bajo `20 %` o sobre el umbral calibrado de saturación.
  - *Nivel 2 (Tier 2 Donantes Suaves):* Activación automática ante sequía de estaciones saturadas (ej. tardes laborables `13:00–20:00`), habilitando recogida controlada en estaciones `>= 55 %` sin riesgo de vaciado (`pred >= 45 %`, mínimo 5 bicis remanentes) para evitar furgonetas ociosas.
  - *Nivel 3 (Modo Valle):* Ajuste fino con horizonte `+2h/+3h` y banda `[0.35, 0.65]` cuando existen menos de 30 estaciones críticas Tier 1.

### Changed
- **Integración de turnos y cascada en el motor de rutas (`src/routing/cli.py`, `src/routing/__init__.py`):** Activación por defecto del calendario de turnos continuos de 8 h (`use_shift_schedule=True`) y de la política en cascada (`enable_cascade=True`), con *flags* de anulación `--full-fleet` y `--no-cascade`, y exportación pública de utilidades de turnos para consumo directo desde el futuro frontal en Streamlit.
- **Mapas base Folium sin bloqueo 403 ni API key (`src/routing/export.py`):** Sustitución de OpenStreetMap/CartoDB por **Esri World Light Gray** (por defecto, alto contraste para las rutas) y **Callejero IGN España** (capa alternativa seleccionable), compatibles tanto con apertura local (`file://`) como con Streamlit.
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `requirements.txt`, `README.md`, `src/README.md`, `scripts/README.md`, `data/README.md`, `.gitignore`):** Actualización a versión `0.5.0`, registro del *entry point* CLI `smartrebalance-dispatch`, consolidación del manual operativo de `run_dispatch.py` dentro de `scripts/README.md`, documentación de la arquitectura en cascada y matriz de turnos de 8 h en `src/README.md`, sincronización de `README.md` y `data/README.md`, y protección de `data/routes*/` y `.streamlit/secrets.toml` en `.gitignore`.

## [0.4.3] - 2026-12-03

### Added
- **CLI y orquestación empaquetada del pipeline ETL (`src/etl/cli.py`, `pyproject.toml`):** Migración de la secuencia ETL (Bronze → Silver → Gold) desde `scripts/main_BBDD.py` a `src/etl/cli.py`, exponiendo `run_etl_pipeline()` para invocación programática desde otros scripts u orquestadores y el *entry point* CLI `smartrebalance-etl` con soporte para ejecución interactiva o desatendida (`--auto-confirm`, `--force-download`/`--no-force-download`, `--sync-github`/`--no-sync-github`, `--remote-branch`, `--rebuild-routing-matrix`/`--no-rebuild-routing-matrix` y `--force-download-graph`).

### Changed
- **Estandarización del lanzador ETL (`scripts/main_BBDD.py`):** Simplificación a envoltorio ligero (`from etl.cli import main`) alineado con `scripts/plan_routes.py`, `scripts/train_model.py` y `scripts/predict_model.py`.
- **Rutas relativas portables en trazabilidad de entrenamiento (`src/modeling/train.py`):** Incorporación de `_to_portable_path()` para serializar `gold_dir` y `data_snapshot_dir` con rutas relativas al repositorio en formato POSIX (`data/gold`, `data/snapshots_train/<run_id>`) dentro de `metadata.json` y `training_history.jsonl`, evitando exponer rutas locales absolutas.
- **Documentación modular (`src/README.md`, `scripts/README.md`):** Actualización de la estructura de `src/etl/`, del comando `smartrebalance-etl` con su tabla de argumentos CLI y de los parámetros de *snapshots* de `train_model.py`.

## [0.4.2] - 2026-12-02

### Added
- **Congelado automático de *snapshots* de entrenamiento (`src/modeling/train.py`, `src/modeling/__init__.py`):** Incorporación de `save_data_snapshot()` (activa por defecto) para copiar los tres `.parquet` de entrada (`df_gold.parquet`, `dim_stations.parquet`, `dim_calendar.parquet`) en `data/snapshots_train/<run_id>/`, garantizando reproducibilidad bit a bit frente a `data_sha256` sin mezclar datos dentro de `models/`. Añade los parámetros CLI `--no-snapshot-data` y `--snapshots-dir`, y registra `data_snapshot_dir` en `metadata.json` y `training_history.jsonl`.
- **Paquete de producción del motor prescriptivo de rutas (`src/routing/` y `scripts/plan_routes.py`):** Implementación modular y desacoplada del optimizador **CVRPPD** en **Google OR-Tools** para la flota real de Bizi Zaragoza (`6` furgonetas, `22` plazas, techo estricto de `90 min` entre paradas y `6 min` de maniobra) con base logística en **Carretera de Cogullada, 20, naves 5-6**:
  - `src/routing/config.py`: Parámetros operativos de flota, coordenadas de la base logística de Cogullada, rutas por defecto y umbrales de respaldo.
  - `src/routing/schemas.py`: Contratos estructurados validados con Pydantic (`VehicleState`, `RouteStop`, `VehicleRoute`, `RoutePlanKPIs` y `RoutePlan`).
  - `src/routing/network.py`: Carga de la matriz viaria (`dim_station_distances.parquet`) y conexión real desde/hacia el garaje de Cogullada mediante Dijkstra sobre `zaragoza_drive.graphml` (con respaldo Haversine).
  - `src/routing/demand.py`: Lectura dinámica de los umbrales calibrados de saturación desde `models/lgbm_v1/metadata.json`, exclusión de estaciones *offline*, cálculo de ocupación efectiva según $\tau_{\text{mode}}$ y horizonte prioritario, criticidad histórica causal y `drop_penalty`.
  - `src/routing/solver.py`: Resolución CVRPPD (`solve_cvrppd`) con orígenes reales heterogéneos (`depot`, `fleet_state` o `virtual`), doble *callback* en OR-Tools para optimizar el trayecto inicial de aproximación desacoplándolo del techo de `90 min`, carga inicial por vehículo y regreso a base opcional (`return_to_base`).
  - `src/routing/export.py`: Persistencia en `data/routes/` del plan completo (`route_*.json`), estado final de flota (`fleet_state.json`, preparado para encadenar ciclos en el futuro orquestador) y mapa interactivo **Folium** (`route_*.html`) diferenciando aproximación (línea discontinua) y ruta operativa (línea continua).
  - `src/routing/cli.py`, `src/routing/__init__.py` y `scripts/plan_routes.py`: Punto de entrada CLI (`smartrebalance-route`), conexión con `src/agent/` (o *override* manual `--tau-mode`) y orquestador ejecutable para un ciclo completo.
- **Adenda operativa en el cuaderno de rutas (`notebooks/optimizacion_rutas.ipynb`):** Incorporación de la Sección 7 detallando el alcance del depósito virtual en la demo (`90 min` como tiempo efectivo entre paradas) y el diseño del experimento de continuidad operativa desde base común para la defensa de producto.

### Changed
- **Ampliación del tope de estimadores y reentrenamiento con 32 días (`src/modeling/train.py`, `models/lgbm_v1/metadata.json`, `models/lgbm_v1/training_history.jsonl`):** Aumento de `MAX_N_ESTIMATORS` de `1000` a `2000` (manteniendo `early_stopping=50`) con registro de `max_n_estimators` en `metadata.json`. Reentrenamiento del modelo campeón sobre `1.142.364` filas (`31 oct – 01 dic 2026`, `run_id: 20261201T185038Z`, `best_iteration`: `1232 / 1341 / 1995`), alcanzando en Test `MAE = 0,0929 / 0,1162 / 0,1281` y mejorando especialmente $+3\text{ h}$ (`R² = 0,5427`, `F1 Sat. Calib. = 0,4280`, `F1 Sat. Base 80%`: `0,2047` → `0,2375`).
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `src/README.md`, `scripts/README.md`, `models/README.md`, `.gitignore`):** Actualización a versión `0.4.2`, promoción de `ortools` y `folium` a dependencias principales (`dependencies`), registro del *entry point* CLI `smartrebalance-route = "routing.cli:main"` en `[project.scripts]`, documentación de la arquitectura de `src/routing/` y de `scripts/plan_routes.py`, sincronización de la *Model Card* de `models/README.md` (32 días, `MAX_N_ESTIMATORS = 2000`, embargo de `190 min` y *snapshots* locales) y exclusión de `data/routes/` y `data/snapshots_train/` en `.gitignore`.

### Fixed
- **Sincronización segura del histórico desde GitHub (`src/etl/io.py`):** Sustitución de `git checkout` por `git restore --source origin/main --worktree` en `sync_historical_from_github()` para actualizar los `.parquet` de `data/raw/historical/` únicamente en el directorio de trabajo local sin añadirlos automáticamente al área de *staging* de Git.

## [0.4.1] - 2026-11-30

### Added
- **Prototipado y validación del motor de optimización de rutas (`notebooks/optimizacion_rutas.ipynb`):** Formulación y resolución del problema CVRPPD con nodos opcionales (*Drop Penalty*) mediante Google OR-Tools sobre la matriz viaria real de Zaragoza (`dim_station_distances.parquet`) y las restricciones reales de flota (`6` furgonetas, `22` plazas, ciclos cerrados de `90 min`). Incluye auditoría de estaciones *offline*, criticidad histórica causal *anti-leakage*, análisis de sensibilidad de $\tau_{\text{mode}}$ con simulación contrafactual a `+1h`/`+2h`, integración *end-to-end* con `src/agent/` (detección autónoma de rachas de cierzo $> 50\text{ km/h}$) y visualización calle a calle en Folium.
- **Ingesta con caché del grafo viario de Zaragoza (`src/etl/io.py`):** Incorporación de `get_road_network_raw()` (descarga y caché local en `data/raw/zaragoza_drive.graphml` mediante OSMnx) y `resolve_routing_matrix_mode()` para decidir de forma interactiva o programática si se recalcula la matriz origen-destino con Dijkstra.
- **Prototipado y validación del agente autónomo de $\tau_{\text{mode}}$ (`notebooks/agente_tau.ipynb`):** Diseño y validación experimental del agente LLM encargado de regular $\tau_{\text{mode}} \in [0, 1]$ (cubriendo el punto ciego meteorológico de LightGBM y colapsos críticos de red), incluyendo contrato estructurado con Pydantic, inyección de escenarios sintéticos (`SIMULATION_OVERRIDE`) y batería de pruebas reales y de resiliencia (caída de Open-Meteo y caída total del LLM).
- **Paquete de producción del agente LLM (`src/agent/` y `scripts/test_agente.py`):** Implementación modular y desacoplada del agente autónomo con LangGraph y Google Gemini (`gemini-3.5-flash-lite` con respaldo `gemini-3.5-flash`):
  - `src/agent/schemas.py`: Contrato estructurado `DecisionTau`, diccionario de códigos meteorológicos `WMO_CODES` y `SYSTEM_PROMPT_TAU`.
  - `src/agent/tools.py`: Herramientas `@tool` (`consultar_estado_red_bizi` sobre el Parquet de predicciones y `consultar_meteorologia_zaragoza` sobre Open-Meteo Forecast/Archive).
  - `src/agent/graph.py`: Grafo `StateGraph` (`build_tau_agent()`, `decidir_tau()`), red de seguridad determinista (`calcular_fallback_determinista()`) y registro LLMOps en JSON Lines (`logs/agent_decisions.jsonl`).
  - `src/agent/cli.py` y `src/agent/__init__.py`: Punto de entrada CLI y exportaciones públicas del paquete.

### Changed
- **Integración completa de `dim_station_distances.parquet` en el orquestador ETL (`scripts/main_BBDD.py`, `src/etl/io.py`):** Conexión de `clean_road_network_nodes()` (Silver: `road_network_nodes_silver.parquet`) y `build_dim_station_distances()` (Gold: `dim_station_distances.parquet`), ampliando `confirm_and_reset_output_dirs()` con `preserve_files` (`ROUTING_CACHE_FILES`) para reutilizar la matriz viaria ya calculada en ejecuciones posteriores sin penalizar los tiempos diarios del pipeline.
- **Empaquetado, documentación y control de versiones (`pyproject.toml`, `requirements.txt`, `README.md`, `notebooks/README.md`, `src/README.md`, `.gitignore`):** Actualización a versión `0.4.1`, incorporación de dependencias del agente (`pydantic`, `langchain-core`, `langchain-google-genai`, `langgraph`) y del optimizador en `[notebooks]` (`ortools`, `folium`), registro del comando CLI `smartrebalance-agent`, actualización de guías de `notebooks/` y `src/` y blindaje de `.gitignore` (`logs/`, `*.log`, `*.graphml` y exclusión total del contenido de `data/gold_snapshot_ml_20261122/` salvo `.gitkeep`).

## [0.3.4] - 2026-11-30

### Added
- **Auditoría y prueba de sensibilidad del embargo (`notebooks/modelado_predictivo.ipynb`):** Incorporación de la Sección 13 (Adenda metodológica) para auditar el posible cruce de frontera derivado de la tolerancia de $+10\text{ min}$ de `merge_asof` en la construcción de *targets*, verificando `0` filas en riesgo sobre el *snapshot* de 23 días (`margen real ≈ 3 h 20 min`), invarianza total de las particiones (`Diferencia = 0` registros) y estabilidad íntegra de métricas en *Test*.

### Changed
- **Ampliación de la ventana de embargo a $3\text{ h } 10\text{ min}$ (`src/modeling/train.py`):** Aumento del margen entre particiones en `temporal_split_with_embargo()` de $3\text{ h}$ (`180 min`) a $3\text{ h } 10\text{ min}$ (`190 min`, parametrizado con `target_tolerance_minutes=FREQ_MINUTES`) y acoplamiento explícito con `tolerance_minutes=FREQ_MINUTES` en `add_multihorizon_targets()` para evitar fugas de datos en frontera en futuros reentrenamientos. Se registra además `embargo_minutes` en `dataset_summary` dentro de `metadata.json` y `training_history.jsonl`.


## [0.3.3] - 2026-11-25

### Added
- **Estudio monográfico de saturación (`notebooks/EDA_prediccion_saturacion.ipynb`):** Análisis detallado del comportamiento del regresor campeón (`LightGBM Optuna`) ante episodios de llenado extremo ($> 80\%$), incluyendo rankings Top 10 Real vs. Predicho, auditoría visual y en minutos sobre Top 5 Real y Top 5 Predicho exclusivo, cuantificación del sesgo de subestimación (`-20,24 pp` / `-28,61 pp` / `-33,31 pp`), calibración *anti-leakage* de umbrales en Validación (*Threshold Tuning*) y contraste frente a un clasificador binario auxiliar (`LGBMClassifier`).
- **Calibración dinámica de umbrales de saturación y métricas ampliadas (`src/modeling/train.py`, `src/modeling/features.py`):** Incorporación de `calibrate_saturation_threshold()` para optimizar sobre `df_val` el umbral de alerta por horizonte (`0,74` en $+1\text{ h}$, `0,70` en $+2\text{ h}$, `0,65` en $+3\text{ h}$), constantes de respaldo `SATURATION_ALERT_THRESHOLDS` y registro de `precision_full`, `recall_full`, `f1_full` y `f1_full_base_80` en `models/lgbm_v1/metadata.json` (elevando `F1 Saturada` en Test a `0,4985` / `0,4018` / `0,3694`).
- **Historial acumulativo de entrenamientos (`models/lgbm_v1/training_history.jsonl` y `src/modeling/train.py`):** Registro automático en formato JSON Lines (`append_training_history()`) que conserva las huellas `data_sha256`, umbrales calibrados y métricas de ejecuciones previas sin perder trazabilidad al reentrenar sobre `models/lgbm_v1/`.
- **Banderas binarias de alerta en inferencia *batch* (`src/modeling/predict.py`):** Lectura automática de los umbrales calibrados desde `metadata.json` y exportación de las columnas `pred_empty_{h}h` y `pred_sat_{h}h` junto con las predicciones continuas `pred_lgbm_{h}h` en `data/predictions/predictions_lgbm.parquet`.
- **Auditoría global de lecturas *offline* (`notebooks/modelado_predictivo.ipynb` y `docs/entregas/02_datos_y_preparacion.md`):** Incorporación de la celda `1.3` para auditar episodios con `bikes_available == 0` y `anchors_free == 0`, dejando documentada su gestión futura en ETL/modelado sin alterar el *snapshot* congelado.

### Changed
- **Renombrado del orquestador de inferencia (`scripts/predict.py` → `scripts/predict_model.py`):** Estandarización de nomenclatura junto a `scripts/train_model.py` y actualización de las exportaciones públicas en `src/modeling/__init__.py`.
- **Actualización de entregables y documentación modular (`docs/entregas/03_machine_learning.md`, `README.md`, `models/README.md`, `notebooks/README.md`, `scripts/README.md`, `src/README.md`, `notebooks/modelado_predictivo.ipynb`):** Sincronización de la Entrega 03 al *snapshot* de 23 días (`gold_snapshot_ml_20261122`), referencias cruzadas al análisis de saturación, *Model Card* actualizada con métricas calibradas y documentación de `training_history.jsonl` y `scripts/predict_model.py`.
- **Empaquetado y control de versiones (`pyproject.toml`, `.gitignore`):** Actualización de versión a `0.3.3` y ajuste de comentario sobre el versionado de `metadata.json` y `training_history.jsonl`.


## [0.3.2] - 2026-11-22

### Added
- **Pipeline de modelado predictivo en producción (`src/modeling/`):** Implementación modular y desacoplada de ingeniería de características (`features.py`), entrenamiento multi-horizonte LightGBM con hiperparámetros optimizados (`train.py`) e inferencia *batch* (`predict.py`), con trazabilidad de datos mediante huella **SHA-256** registrada en `models/lgbm_v1/metadata.json`.
- **Orquestadores y *entry points* CLI (`scripts/train_model.py`, `scripts/predict.py`, `pyproject.toml`):** Scripts ejecutables desacoplados para entrenamiento e inferencia y comandos CLI registrados (`smartrebalance-train`, `smartrebalance-predict`).
- **Documentación modular y *Model Card* (`README.md`, `data/README.md`, `notebooks/README.md`, `models/README.md`, `scripts/README.md`, `src/README.md`):** Guía general simplificada en la raíz y documentación técnica detallada por carpeta, incluyendo la *Model Card* del modelo campeón.
- **Instantánea congelada extendida (`data/gold_snapshot_ml_20261122/`):** Nueva instantánea de 23 días (`31/10/2026` – `22/11/2026`, `782.736` registros reales) rastreada mediante `.gitkeep` para aislar la reproducibilidad de `notebooks/` frente a `data/gold/`.
- **Sincronización independiente del histórico Parquet desde GitHub (`src/etl/io.py` y `scripts/main_BBDD.py`):** Nueva función `sync_historical_from_github()` con confirmación separada (`[s/N]`) respecto a la descarga de la API (`[U/r]`) y soporte para ejecución desatendida (`auto_confirm`, `force_download`, `sync_github`).
- **Precomputación de red viaria urbana (`src/etl/config.py`, `src/etl/models_gold.py` y `pyproject.toml`):** Integración de grafo viario de Zaragoza mediante `osmnx` para generar `dim_station_distances.parquet` con distancias y tiempos reales entre estaciones.
- **Documentación de cobertura y cierre de Entrega 02 (`docs/entregas/02_datos_y_preparacion.md` y `data/README.md`):** Incorporación de la auditoría temporal de capturas (`coverage_report`), diagnóstico de tramos operativos, criterios de selección de jornadas e instrucciones de acceso local sin clave de API.

### Changed
- **Reevaluación experimental con 23 días (`notebooks/modelado_predictivo.ipynb`):** Reentrenamiento sobre `gold_snapshot_ml_20261122`, promoción de **LightGBM (Optuna)** como modelo campeón (`Test MAE = 0,0938 / 0,1190 / 0,1318`), incorporación de la decisión práctica de producto (`+1h` vs. `+2h/+3h`) y caso de estudio visual de estación saturada (`10.4`).
- **Empaquetado y control de versiones (`pyproject.toml`, `requirements.txt`, `.gitignore`):** Adición de dependencias de producción (`scikit-learn`, `lightgbm`, `joblib`), grupo opcional `[notebooks]` y exclusión de binarios de modelos (`*.joblib`, `*.pkl`) y `data/predictions/`, manteniendo versionado `metadata.json`.
- **Aligeramiento del esquema de `df_gold.parquet` (`src/etl/models_gold.py`):** Eliminación de atributos estáticos redundantes de estación (`name`, `latitude`, `longitude` y `capacity` tras calcular `occupancy_pct`), reduciendo el dataset analítico de 25 a 22 columnas.
- **Refinamiento de limpieza y modelado Gold (`src/etl/cleaning.py` y `src/etl/models_gold.py`):** Ajustes menores de consistencia tras la cuarta revisión de la Capa Gold.

### Removed
- **Instantánea obsoleta (`data/gold_snapshot_ml_20261115/.gitkeep`):** Retirada tras su sustitución por el *snapshot* consolidado de 23 días (`gold_snapshot_ml_20261122/`).

### Fixed
- **Pipeline de extracción automática (`extract.py` y `.github/workflows/extract.yml`):** Incorporación de política de reintentos con *backoff* exponencial (`Retry`), actualización de cabecera `x-api-key`, escritura atómica de ficheros Parquet y sincronización segura de `git push`.
- **Rastreo de históricos en Git (`.gitignore`):** Adición de excepción explícita (`!data/raw/historical/*.parquet`) para permitir los *commits* automáticos del *collector* tras `v0.3.1`.


## [0.3.1] - 2026-11-19

### Added
- **Modelado predictivo multi-horizonte (`notebooks/modelo_predictivo.ipynb`):** Cuaderno experimental completo con ingeniería de características *anti-leakage*, partición cronológica con embargo de $3\text{ horas}$, comparativa frente a *baselines* (*Naive*, Perfil Histórico Causal y Ridge), selección de `LightGBMRegressor` ($+1\text{ h}, +2\text{ h}, +3\text{ h}$), ajuste bayesiano con Optuna, evaluación ciega en *Test* y explicabilidad global mediante SHAP.
- **Documentación de la Entrega 03 (`docs/entregas/entrega_03_machine_learning.md`):** Memoria técnica completa con planteamiento del problema, arquitectura de datos, métricas de validación/test, auditoría de errores y contrato de salida para el optimizador de rutas.
- **Reproducibilidad experimental (`data/gold_snapshot_ml_20261115/` y `notebooks/README.md`):** Estructura rastreada mediante `.gitkeep` para aislar la instantánea congelada de la Capa Gold (`31/10/2026` – `15/11/2026`) junto con la guía de descarga desde Google Drive.
- **Dependencias de Machine Learning (`requirements.txt`):** Incorporación de las librerías de entrenamiento, optimización y explicabilidad (`scikit-learn`, `lightgbm`, `xgboost`, `optuna`, `shap`, entre otras).
- **Empaquetado estándar MLOps (`pyproject.toml`):** Configuración del proyecto como paquete instalable en modo editable (`pip install -e .`) bajo el layout `src/`, permitiendo importaciones limpias (`from etl...`, `from modeling...`) desde scripts y notebooks.
- **Separación de dominios en `src/`:** Creación de los subpaquetes `src/etl/` (ingeniería de datos) y `src/modeling/` (preparado para la modularización futura de producción), junto con el directorio `scripts/` para los orquestadores.

### Changed
- **Documentación principal y control de versiones (`README.md` y `.gitignore`):** Actualización del esquema de directorios e instrucciones de instalación con `requirements.txt` en `README.md`, y blindaje de `.gitignore` frente a ficheros `.parquet`, `.csv` y archivos de sincronización (`desktop.ini`), manteniendo rastreada la carpeta del *snapshot* de ML.
- **Reorganización del pipeline ETL (`src/etl/` y `scripts/main_BBDD.py`):** Traslado de `config.py`, `io.py`, `cleaning.py`, `models_gold.py` y `utils.py` a `src/etl/`, reubicación de `main_BBDD.py` en `scripts/` y actualización de `ROOT_DIR` en `src/etl/config.py` (`parents[2]`).


## [0.2.1] - 2026-11-16

### Added
- **Confirmación y limpieza previa de salidas (`src/io.py`):** Nueva función `confirm_and_reset_output_dirs()` que solicita confirmación explícita al usuario (`[s/N]`) antes de ejecutar el pipeline y elimina los archivos residuales previos en `data/silver/` y `data/gold/` para garantizar regeneraciones limpias desde cero.
- **Cálculo unificado de disponibilidad temporal (`src/models_gold.py`):** Incorporación de `_compute_available_at()` para exigir que tanto el cierre de ventana (`window_end`) como la fecha de publicación (`generated_at`) sean anteriores o iguales al instante de captura (`timestamp`).
- **Metadatos de disponibilidad en Capa Gold:** Inclusión de `available_at` en `dim_patterns.parquet` y `history_available_at` en `dim_calendar.parquet` estandarizados en zona horaria `Europe/Madrid`.

### Changed
- **Prevención estricta de fuga temporal (*anti-data leakage*) en `src/models_gold.py`:**
  - **Rankings:** Eliminada la rama residual que cruzaba métricas por `station_id` sin filtro de fecha; ahora se aplica exclusivamente `merge_asof` hacia atrás sobre `available_at <= timestamp`, dejando en `NaN` las capturas previas a la descarga sin imputar ceros.
  - **Patrones horarios (`Dim_Patterns`):** Sustitución del cruce directo por `merge_asof` estricto por `(station_id, day_type, hour)` exigiendo `available_at <= timestamp` antes de calcular `occupancy_estimated`.
  - **Contexto diario de la ciudad (`Dim_Calendar` y `df_gold`):** Cruce temporal contra `available_at <= timestamp` para impedir que los agregados de una jornada $D$ estén disponibles antes del cierre completo del día.
- **Cierre de ventana diaria (`src/cleaning.py`):** `clean_history()` calcula explícitamente `window_end = date + 1 día` cuando no viene informado en el CSV original y conserva `generated_at`.
- **Orquestador limpio (`main_BBDD.py`):** Delegación de la gestión de borrado de archivos a `src/io.py` (expuesta en `src/__init__.py`) e integración de `df_history_silver` en `build_gold_dataset()`.

### Fixed
- **Compatibilidad de borrado en Windows / Google Drive (`src/io.py`):** Eliminación individual de ficheros internos (`Path.unlink()`) en lugar de destruir los directorios raíz con `shutil.rmtree()`, evitando bloqueos `PermissionError: [WinError 5]` en carpetas sincronizadas.
- **Parseo de marcas temporales (`src/utils.py`):** Ajuste en `safe_local_timestamp()` con formato `ISO8601` y *fallback* controlado para evitar advertencias de inferencia en consola.