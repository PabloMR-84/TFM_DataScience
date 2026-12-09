# 🖥️ Panel Operativo Interactivo (`app/`)

Este directorio aloja el frontal web interactivo de **SmartRebalance ZGZ**, desarrollado en **Streamlit** con visualizaciones en **Plotly** y mapas calle a calle en **Folium** (capas gratuitas **Esri World Light Gray** y **Callejero IGN España**).

El panel está diseñado con **acceso separado por roles (Operario / Administrador)** y se conecta directamente a los paquetes internos de producción (`src/orchestration/` y `src/routing/`) sin recurrir a `subprocess`, garantizando ejecuciones seguras (`auto_confirm=True`), persistencia de sesión tras recargas (`F5`) mediante tokens firmados con HMAC en `st.query_params` y estado en memoria con `st.session_state`.

---

## 🗂️ Estructura del Directorio

```text
app/
├── __init__.py                 # Inicialización del paquete app
├── streamlit_app.py            # Punto de entrada: CSS unificado (.kpi-card), tema, enrutamiento por rol y pestañas
├── login_view.py               # Pantalla inicial de acceso (Operario con PIN / Administrador con contraseña)
├── sidebar.py                  # Barra lateral común (controles de despliegue restringidos a Administrador)
├── admin_portal.py             # Portal independiente de administrador (4 pestañas: Mapa, Flota, Turnos y Auditoría)
├── backend.py                  # Capa puente hacia src/, autenticación, festivos, plantilla, historial MLOps y caché
├── views/
│   ├── __init__.py             # Inicialización del subpaquete views
│   ├── dispatch_view.py        # Pestaña 1: KPIs, detalle técnico (admin), mapa Folium con centrado y hoja personal
│   ├── fleet_view.py           # Pestaña 2: Estado de flota, turnos de 8 h, unidades en reserva y hojas de ruta (Parada 0)
│   ├── shifts_view.py          # Pestaña 3: Cuadrante interactivo (operario) y gestión semanal/24 h de plantilla (admin)
│   └── audit_view.py           # Pestaña 4 (Admin): Auditoría operativa, LLMOps y trazabilidad MLOps en 3 sub-vistas
└── README.md                   # Documentación del panel operativo
```

---

## 🧩 Detalle de Módulos

### 1. `streamlit_app.py`, `login_view.py`, `sidebar.py` y `admin_portal.py`
* **Sistema visual y persistencia (`login_view.py` + `streamlit_app.py`):** Pantalla centrada con dos pestañas (**🚐 Acceso operario** con desplegable de plantilla y clave personal `OPERATOR_PINS`, y **🔐 Acceso administrador** validado contra `ADMIN_PASSWORD`), con envío directo al pulsar **Enter** y persistencia en `st.query_params["session"]` mediante token firmado con HMAC. Define la clase CSS global `.kpi-card` para homogeneizar las tarjetas de indicadores en todas las vistas.
* **Barra lateral operativa (`sidebar.py`):**
  * **Común a ambos perfiles:** Conmutador superior de tema (con `st.popover` informativo de *próximamente* en modo oscuro), indicador del estado vivo de la flota (`fleet_state.json` vs. *Base Cogullada*) y bloque de **🚪 Cerrar sesión** fijado al borde inferior mediante CSS Flexbox sin scroll innecesario.
  * **Exclusivo de Administrador:** Cuadro prototipo de **Incidencias o avisos en Zaragoza** (con *tooltip* explicativo de alcance y reinicio automático tras cada despliegue exitoso), botón **🔄 Generar nuevo despliegue** (ETL rápido, inferencia LightGBM, agente $\tau$ y OR-Tools) y botón **🗑️ Borrar caché de rutas** (reinicio desde Cogullada).
* **Portal de Administrador (`admin_portal.py`):** Módulo aislado para el perfil administrador organizado en 4 pestañas (**🗺️ Mapa de rutas**, **🚐 Flota y hojas de ruta**, **📅 Turnos y plantilla** y **📊 Auditoría y MLOps**), con descargas directas (`.html`/`.json`), notificaciones `st.toast` tras cada despliegue y cruce automático con `logs/agent_decisions.jsonl` (`find_matching_agent_decision`).

### 2. `backend.py` (Capa Puente con `src/`)
Aísla la interfaz de usuario de los detalles internos del dominio:
* **Credenciales y autenticación (`configure_runtime_secrets`, `verify_operator_pin`, `verify_admin_password`, `create_session_token`, `verify_session_token`):** Carga `.env` y `.streamlit/secrets.toml` (`GEMINI_API_KEY`, `BIZI_API_KEY` y `ADMIN_PASSWORD`), valida accesos y firma tokens de sesión.
* **Ejecución y archivo diario (`execute_dispatch_from_ui`, `load_latest_plan_artifacts`, `clear_routes_cache`):** Invoca `run_dispatch_cycle(auto_confirm=True)` y gestiona los artefactos organizados por subcarpetas diarias `YYYY-MM-DD/` dentro de `data/routes/` (y `data/routes_test/`).
* **Auditoría operativa, LLMOps y MLOps (`load_fleet_history`, `load_agent_decisions`, `find_matching_agent_decision`, `load_model_metadata`, `load_training_history`):** Lectura en vivo de `fleet_history.jsonl`, `logs/agent_decisions.jsonl`, `models/lgbm_v1/metadata.json` y `models/lgbm_v1/training_history.jsonl`.
* **Plantilla, festivos y turnos (`_resolve_effective_day_type`, `resolve_van_operators`, `get_shift_overview`, `format_unit_name`, `load_weekly_roster_data`):** Consulta `data/gold/dim_calendar.parquet` para respetar días festivos al resolver turnos continuos de 8 horas, traduce visualmente `VAN_01` $\rightarrow$ `Unidad 01`, etiqueta cada unidad con su conductor activo desde `data/fleet/fleet_operators.json` y alimenta el cuadrante semanal de 40 horas.

### 3. Vistas Operativas (`app/views/`)
* **`dispatch_view.py` (🗺️ Mapa de rutas):**
  * 4 tarjetas `.kpi-card` superiores (corte operativo, bicis a mover `↑ recogidas / ↓ entregas`, paradas totales y duración máxima $\le 90\text{ min}$) y mapa Folium con leyenda colapsada, punto de color por unidad, botón **Seleccionar todo / Ocultar todas**, control nativo de centrado (`⌖`) acoplado a la barra de zoom (`+`/`-`) y enfoque automático en la ruta del operario conectado.
  * **En modo Operario:** Muestra debajo del mapa **📋 Mi hoja de ruta** en tabla HTML limpia (sin botón de descarga).
  * **En modo Administrador:** Sitúa el desplegable **Detalle técnico · $\tau_{\text{mode}}$** entre las tarjetas KPI y el mapa (fuente de decisión, balance reactivo/predictivo, origen de flota, estado y tiempo del solver OR-Tools, justificación y factores clave del agente LLM) e incorpora descargas rápidas (`.html`/`.json`).
* **`fleet_view.py` (🚐 Flota y hojas de ruta):**
  * Cabecera unificada con 4 tarjetas `.kpi-card` (**Laborable** / **Festivo** / **Fin de semana** con día y fecha `DD-MM-YYYY`, franja horaria, unidades activas y unidades en reserva).
  * Tabla resumen compacta con estilo condicional (`_style_fleet_summary`) para las 6 unidades (`Unidad 01`–`Unidad 06`, destacando discretamente las unidades en reserva) y gráfico apilado Plotly (**Traslado inicial** vs. **Ruta operativa**).
  * **Hojas de ruta detalladas:** Selector de unidad alineado con la descarga `.csv`, 4 tarjetas KPI, tabla HTML con fila inicial atenuada **Parada `0` (Salida)** y píldoras de color (**Recogida** / **Entrega**), y curva de carga ($0 \le L \le 22$) coloreada según `VAN_COLORS`.
* **`shifts_view.py` (📅 Turnos y plantilla):**
  * **En modo Operario:** Dos vistas (**👤 Mi cuadrante** con tira `Lun–Dom`, línea temporal de 24 h y cadena de relevos, y **📋 Toda la plantilla**).
  * **En modo Administrador:** 3 sub-vistas (**📊 Resumen semanal** con código de color por rol y modal `⛶ Ampliar tabla`, **🕒 Horario por día (`00:00 – 24:00`)** y **🚐 Cobertura por unidad (24 h)** con divisores naranjas discontinuos en cada relevo de operario), junto con tarjetas `.kpi-card` con expansión `:hover` (`ⓘ`) en *Guardia / Reserva*.
* **`audit_view.py` (📊 Auditoría y MLOps — Administrador):**
  * Panel unificado con selector `st.segmented_control` en 3 sub-vistas:
    1. **📈 Histórico operativo (`fleet_history.jsonl`):** 4 tarjetas `.kpi-card`, gráficos Plotly de volumen por ciclo y evolución de eficiencia con línea de media global, tabla cronológica con recorte limpio (`…`), modal `⛶ Ampliar tabla` con expansión `:hover` (`ⓘ`) en `Plan ID`/`Incidencia` y exportación `.csv`.
    2. **🤖 Auditoría LLMOps (`logs/agent_decisions.jsonl`):** 4 tarjetas `.kpi-card` (decisiones, $\tau_{\text{mode}}$ medio, latencia y tasa de *fallback*), trayectoria dinámica de $\tau_{\text{mode}}$ con franjas de régimen, gráfico *donut* con reparto en leyenda, tabla auditable con modal `⛶ Ampliar tabla` con despliegue `:hover` (`ⓘ`) en textos largos y exportación `.csv`.
    3. **🧠 Modelo y MLOps (`metadata.json` + `training_history.jsonl`):** 4 tarjetas `.kpi-card` (WMAE en Test, MAE `+1h`, Dataset Gold y último entrenamiento), banda de trazabilidad con `Run ID` y `SHA-256` desplegable al pasar el ratón (`ⓘ`), tabla de métricas y umbrales calibrados, historial de promociones *Champion vs. Challenger* con modal `⛶ Ampliar tabla` (SHA-256 íntegros) e inspector JSON.

---

## ▶️ Requisitos y Arranque

Desde la raíz del proyecto (`TFM/`) con el entorno virtual activado:

```bash
# 1. Instalar las dependencias del frontal web (Streamlit + Plotly)
pip install -e ".[app]"

# 2. Arrancar el servidor local en http://localhost:8501
streamlit run app/streamlit_app.py
```

> **Configuración visual y secretos:** El tema base se versiona en `.streamlit/config.toml`. Las claves (`BIZI_API_KEY`, `GEMINI_API_KEY` y `ADMIN_PASSWORD`) se leen automáticamente desde `.env` (raíz del proyecto) o desde `.streamlit/secrets.toml` (ambos excluidos en `.gitignore`).