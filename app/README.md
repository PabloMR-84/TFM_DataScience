# 🖥️ Panel Operativo Interactivo (`app/`)

Este directorio aloja el frontal web interactivo de **SmartRebalance ZGZ**, desarrollado en **Streamlit** con visualizaciones en **Plotly** y mapas calle a calle en **Folium** (capas gratuitas **Esri World Light Gray** y **Callejero IGN España**).

El panel está diseñado con **acceso separado por roles (Operario / Administrador)** y se conecta directamente a los paquetes internos de producción (`src/orchestration/` y `src/routing/`) sin recurrir a `subprocess`, garantizando ejecuciones seguras (`auto_confirm=True`), persistencia de sesión tras recargas (`F5`) mediante tokens firmados con HMAC en `st.query_params` y estado en memoria con `st.session_state`.

---

## 🗂️ Estructura del Directorio

```text
app/
├── __init__.py                 # Inicialización del paquete app
├── streamlit_app.py            # Punto de entrada: tema claro/oscuro, CSS, enrutamiento por rol y pestañas
├── login_view.py               # Pantalla inicial de acceso (Operario con PIN / Administrador con contraseña)
├── sidebar.py                  # Barra lateral común (controles de despliegue restringidos a Administrador)
├── admin_portal.py             # Portal independiente de administrador con trazabilidad del agente LLM
├── backend.py                  # Capa puente hacia src/, autenticación, festivos, plantilla y caché
├── views/
│   ├── __init__.py             # Inicialización del subpaquete views
│   ├── dispatch_view.py        # Pestaña 1: KPIs, mapa Folium, hoja personal (operario) y detalle técnico (admin)
│   ├── fleet_view.py           # Pestaña 2: Estado de flota, turnos de 8 h, unidades en reserva y hojas de ruta
│   ├── shifts_view.py          # Pestaña 3 (Operario): Mi cuadrante (24 h) y Toda la plantilla (modal ampliable)
│   └── audit_view.py           # Vista de auditoría: histórico de ciclos (fleet_history), LLMOps y Model Card
└── README.md                   # Documentación del panel operativo
```

---

## 🧩 Detalle de Módulos

### 1. `streamlit_app.py`, `login_view.py`, `sidebar.py` y `admin_portal.py`
* **Acceso inicial y persistencia (`login_view.py` + `streamlit_app.py`):** Pantalla centrada con dos pestañas (**🚐 Acceso operario** con desplegable de plantilla y clave personal `OPERATOR_PINS`, y **🔐 Acceso administrador** validado contra `ADMIN_PASSWORD`), con envío directo al pulsar **Enter**. La sesión se persiste en `st.query_params["session"]` mediante un token firmado con HMAC para no perderla al refrescar la página.
* **Barra lateral operativa (`sidebar.py`):**
  * **Común a ambos perfiles:** Conmutador monocromático de **tema claro/oscuro**, indicador del estado vivo de la flota (`fleet_state.json` vs. *Base Cogullada*) y bloque de **🚪 Cerrar sesión** fijado al borde inferior mediante CSS Flexbox sin scroll innecesario.
  * **Exclusivo de Administrador:** Cuadro prototipo de **Incidencias o avisos en Zaragoza** (con *tooltip* explicativo de alcance y reinicio automático al mensaje por defecto tras cada despliegue exitoso), botón **🔄 Generar nuevo despliegue** (ETL rápido, inferencia LightGBM, agente $\tau$ y OR-Tools) y botón **🗑️ Borrar caché de rutas** (reinicio desde Cogullada).
* **Portal de Administrador (`admin_portal.py`):** Módulo aislado para el perfil administrador con visibilidad completa de la flota, descargas directas (`.html`/`.json`), notificaciones `st.toast` tras cada despliegue y cruce automático con `logs/agent_decisions.jsonl` (`find_matching_agent_decision`) para mostrar la explicabilidad del agente en el mapa.

### 2. `backend.py` (Capa Puente con `src/`)
Aísla la interfaz de usuario de los detalles internos del dominio:
* **Credenciales y autenticación (`configure_runtime_secrets`, `verify_operator_pin`, `verify_admin_password`, `create_session_token`, `verify_session_token`):** Carga `.env` y `.streamlit/secrets.toml` (`GEMINI_API_KEY`, `BIZI_API_KEY` y `ADMIN_PASSWORD`), valida accesos y firma tokens de sesión.
* **Ejecución y archivo diario (`execute_dispatch_from_ui`, `load_latest_plan_artifacts`, `clear_routes_cache`):** Invoca `run_dispatch_cycle(auto_confirm=True)` y gestiona los artefactos organizados por subcarpetas diarias `YYYY-MM-DD/` dentro de `data/routes/` (y `data/routes_test/`).
* **Plantilla, festivos y turnos (`_resolve_effective_day_type`, `resolve_van_operators`, `get_shift_overview`, `format_unit_name`, `load_weekly_roster_data`):** Consulta `data/gold/dim_calendar.parquet` para respetar días festivos al resolver turnos continuos de 8 horas, traduce visualmente `VAN_01` $\rightarrow$ `Unidad 01`, etiqueta cada unidad con su conductor activo desde `data/fleet/fleet_operators.json` y alimenta el cuadrante semanal de 40 horas.

### 3. Vistas Operativas (`app/views/`)
* **`dispatch_view.py` (🗺️ Mapa de rutas):**
  * 4 KPIs compactos superiores (corte operativo, bicis a mover `↑ recogidas / ↓ entregas`, paradas totales y duración máxima $\le 90\text{ min}$) y mapa Folium con leyenda colapsada, punto de color por unidad, botón **Seleccionar todo / Ocultar todas** y enfoque automático en la ruta del operario conectado.
  * **En modo Operario:** Muestra debajo del mapa **📋 Mi hoja de ruta** en tabla HTML limpia (sin botón de descarga).
  * **En modo Administrador:** Incorpora descargas rápidas (`.html`/`.json`) y un desplegable **Detalle técnico · $\tau_{\text{mode}}$** enriquecido con 4 indicadores (**Fuente decisión**, **Balance Reactivo/Predictivo**, **Origen flota** y **Solver OR-Tools** con tiempo de cálculo) junto con la justificación y factores clave del agente LLM.
* **`fleet_view.py` (🚐 Flota y hojas de ruta):**
  * Cabecera unificada con 4 tarjetas KPI en español (**Laborable** / **Festivo** / **Fin de semana**, franja horaria, unidades activas y unidades en reserva en base).
  * Tabla resumen compacta con las 6 unidades (`Unidad 01`–`Unidad 06`, incluyendo las unidades en reserva) y gráfico apilado Plotly (**Traslado inicial** vs. **Ruta operativa**).
  * **Hojas de ruta detalladas:** Selector de unidad alineado con la descarga `.csv`, 4 tarjetas KPI sin recortes (`Recorrido`, `Carga`, `Ruta operativa` con `Traslado` y `Bicis movidas` en formato `↑ / ↓`), tabla HTML limpia con píldoras de color (**Recogida** / **Entrega**) y gráfico de evolución de carga ($0 \le L \le 22$) coloreado según el color real de la unidad en el mapa (`VAN_COLORS`).
* **`shifts_view.py` (📅 Turnos y cuadrante):**
  * Dos vistas principales alineadas: **👤 Mi cuadrante** (navegación estilo tarjeta con **Resumen general** + `Lun–Dom`, línea temporal de 24 horas de la unidad asignada y cadena de relevos) y **📋 Toda la plantilla**.
  * **Toda la plantilla** incluye dos sub-vistas: **Resumen general semanal** (con filtros y botón **⛶ Ampliar tabla** que abre un modal `@st.dialog` al 92 % del ancho) y **Horario por día (`00:00 – 24:00`)** con visualización de operarios titulares y de cobertura (correturnos).
* **`audit_view.py` (📊 Auditoría y LLMOps):** Evolución de ciclos encadenados (`fleet_history.jsonl`), auditoría del agente (`logs/agent_decisions.jsonl`) y trazabilidad del modelo LightGBM activo (`models/lgbm_v1/metadata.json`).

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