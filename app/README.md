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
├── sidebar.py                  # Barra lateral común: selector de tema, incidencias, despacho, caché y logout
├── admin_portal.py             # Portal independiente de administrador (base modular ampliable)
├── backend.py                  # Capa puente hacia src/, autenticación, tokens HMAC, plantilla y caché
├── views/
│   ├── __init__.py             # Inicialización del subpaquete views
│   ├── dispatch_view.py        # Pestaña 1: KPIs compactos del RoutePlan y mapa Folium filtrado por operario
│   ├── fleet_view.py           # Pestaña 2: Turnos continuos de 8 h, operarios asignados y hojas de ruta
│   ├── shifts_view.py          # Pestaña 3 (Operario): Cuadrante semanal personal y de toda la plantilla (40 h)
│   └── audit_view.py           # Vista de auditoría: histórico de ciclos (fleet_history), LLMOps y Model Card
└── README.md                   # Documentación del panel operativo
```

---

## 🧩 Detalle de Módulos

### 1. `streamlit_app.py`, `login_view.py`, `sidebar.py` y `admin_portal.py`
* **Acceso inicial y persistencia (`login_view.py` + `streamlit_app.py`):** Pantalla centrada con dos pestañas (**🚐 Acceso operario** con desplegable de plantilla y clave personal `OPERATOR_PINS`, y **🔐 Acceso administrador** validado contra `ADMIN_PASSWORD`), con envío directo al pulsar **Enter**. La sesión se persiste en `st.query_params["session"]` mediante un token firmado con HMAC para no perderla al refrescar la página.
* **Barra lateral operativa (`sidebar.py`):** Conmutador monocromático de **tema claro/oscuro**, indicador del estado vivo de la flota (`fleet_state.json` vs. *Base Cogullada*), campo de incidencias urbanas para el agente LLM, botón **🔄 Generar nuevo despacho** (sincroniza histórico de GitHub, regenera Gold en modo rápido, ejecuta inferencia LightGBM y calcula rutas sobre el corte más reciente), botón **🗑️ Borrar caché de rutas** (elimina `route_*.json`, `route_*.html` y `fleet_state.json` para reiniciar desde Cogullada) y botón **🚪 Cerrar sesión**.
* **Portal de Administrador (`admin_portal.py`):** Módulo aislado para el perfil administrador con visibilidad completa de la flota, descargas directas (`.html`/`.json`) y detalle técnico de $\tau_{\text{mode}}$.

### 2. `backend.py` (Capa Puente con `src/`)
Aísla la interfaz de usuario de los detalles internos del dominio:
* **Credenciales y autenticación (`configure_runtime_secrets`, `verify_operator_pin`, `verify_admin_password`, `create_session_token`, `verify_session_token`):** Carga `.env` y `.streamlit/secrets.toml` (`GEMINI_API_KEY`, `BIZI_API_KEY` y `ADMIN_PASSWORD`), valida accesos y firma tokens de sesión.
* **Ejecución y archivo diario (`execute_dispatch_from_ui`, `load_latest_plan_artifacts`, `clear_routes_cache`):** Invoca `run_dispatch_cycle(auto_confirm=True)` y gestiona los artefactos organizados por subcarpetas diarias `YYYY-MM-DD/` dentro de `data/routes/` (y `data/routes_test/`).
* **Plantilla y turnos (`resolve_van_operators`, `get_shift_overview`, `load_weekly_roster_data`):** Cruza `data/fleet/fleet_operators.json` con los turnos continuos de 8 horas para etiquetar cada furgoneta con su conductor activo y alimentar el cuadrante semanal de 40 horas.

### 3. Vistas Operativas (`app/views/`)
* **`dispatch_view.py` (🗺️ Mapa de rutas):** 4 KPIs compactos superiores (corte operativo, bicis a mover `↑ recogidas / ↓ entregas`, paradas totales y duración máxima $\le 90\text{ min}$) y mapa Folium con leyenda colapsada, punto de color por furgoneta, botón **Seleccionar todo / Ocultar todas** y enfoque automático en la ruta del operario conectado.
* **`fleet_view.py` (🚐 Flota y hojas de ruta):** Resumen del turno continuo de 8 horas, aviso de unidades en reserva/taller, tabla operativa con columna **Operario**, gráfico apilado Plotly (`Aproximación` vs. `Ruta operativa`), hojas de ruta detalladas por furgoneta con evolución de carga ($0 \le L \le 22$) y exportación a `.csv`.
* **`shifts_view.py` (📅 Turnos y cuadrante):** Tarjeta personal del operario conectado (franja asignada, furgoneta L–V / S–D, jornada de 40 h y tira visual de los 7 días de la semana) junto con la tabla completa de la plantilla filtrable por día o por nombre/turno.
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