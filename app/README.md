# 🖥️ Panel Operativo Interactivo (`app/`)

Este directorio aloja el frontal web interactivo de **SmartRebalance ZGZ**, desarrollado en **Streamlit** con visualizaciones en **Plotly** y mapas calle a calle en **Folium** (capas gratuitas **Esri World Light Gray** y **Callejero IGN España**).

El panel está diseñado como un centro de control para el jefe de turno y se conecta directamente a los paquetes internos de producción (`src/orchestration/` y `src/routing/`) sin recurrir a `subprocess`, garantizando ejecuciones seguras (`auto_confirm=True`) y estado persistido en memoria mediante `st.session_state` para navegar entre pestañas sin recalcular rutas ni volver a invocar al LLM.

---

## 🗂️ Estructura del Directorio

```text
app/
├── __init__.py                 # Inicialización del paquete app
├── streamlit_app.py            # Punto de entrada: layout, barra lateral, session_state y pestañas
├── backend.py                  # Capa puente hacia src/orchestration, src/routing, logs/ y models/
├── views/
│   ├── __init__.py             # Inicialización del subpaquete views
│   ├── dispatch_view.py        # Pestaña 1: KPIs del RoutePlan, decisión del agente LLM y mapa Folium
│   ├── fleet_view.py           # Pestaña 2: Turnos continuos de 8 h, unidades en reserva y hojas de ruta
│   └── audit_view.py           # Pestaña 3: Histórico de ciclos (fleet_history), LLMOps y Model Card
└── README.md                   # Documentación del panel operativo
```

---

## 🧩 Detalle de Módulos

### 1. `streamlit_app.py` (Orquestador de Interfaz)
Define la configuración de página en modo ancho (`layout="wide"`), gestiona el ciclo de vida de `st.session_state` (cargando automáticamente el último `route_*.json` y `.html` del entorno seleccionado al iniciar) y construye la **barra lateral de control del jefe de turno** dividida en cuatro bloques:
1. **Entorno de ejecución:** Conmutador entre entorno aislado de pruebas (`data/routes_test/`) y producción (`data/routes/`), junto con el selector de instante objetivo (`timestamp` más reciente o selección histórica sobre `predictions_lgbm.parquet`).
2. **Continuidad de flota y turnos:** Detección automática de `fleet_state.json` (encadenamiento de ciclo vs. salida desde la Base Logística de Cogullada), opciones `reset_depot`, `return_to_base`, calendario de turnos continuos de 8 horas (`use_shift_schedule`), política adaptativa en cascada de 3 niveles (`enable_cascade`) y limpieza de carpeta (`clean_output`) con confirmación explícita en UI.
3. **Etapas del pipeline:** Conmutadores rápidos `skip_etl` y `skip_predict` para ejecuciones en ~10–15 s durante pruebas o demostraciones.
4. **Regulación de $\tau_{\text{mode}}$:** Selección entre el **Agente autónomo (Gemini + Open-Meteo)** con campo de contexto operativo/incidencias urbanas, o **Override manual** mediante deslizador ($\tau \in [0,00, 1,00]$) y selector de horizonte prioritario.

### 2. `backend.py` (Capa Puente con `src/`)
Aísla la interfaz de usuario de los detalles internos del dominio:
* **Gestión de credenciales (`configure_runtime_secrets`):** Carga `.env` y admite lectura desde `.streamlit/secrets.toml` para `GEMINI_API_KEY` y `BIZI_API_KEY`.
* **Ejecución controlada (`execute_dispatch_from_ui`):** Invoca `run_dispatch_cycle()` pasando siempre `auto_confirm=True` para evitar bloqueos por `input()` en el servidor web.
* **Turnos y trazabilidad (`get_shift_overview`, `load_fleet_history`, `load_agent_decisions`, `load_model_metadata`):** Resuelve la matriz de turnos de 8 h (`resolve_shift_fleet_plan`, `split_fleet_by_shift`), etiqueta explícitamente las furgonetas fuera de turno (`standby_vans`) y lee en vivo los registros JSONL y `models/lgbm_v1/metadata.json`.

### 3. Vistas Operativas (`app/views/`)
* **`dispatch_view.py` (🗺️ Despacho y Mapa):** Tarjetas KPI del `RoutePlan` (bicis movidas, paradas, distancia, eficiencia `bicis/km`, duración máxima $\le 90\text{ min}$), ficha explicable de regulación de $\tau_{\text{mode}}$ (régimen, fuente `LLM_AGENT`/`FALLBACK`/`MANUAL`, latencia, factores clave y justificación), mapa interactivo Folium embebido y descargas directas del `.json` y `.html`.
* **`fleet_view.py` (🚐 Flota y Turnos 8 h):** Resumen del turno activo, aviso explícito de las unidades fuera de turno (*"En reserva / Mantenimiento preventivo (retirada de averiadas / recarga en base)"*), tabla y gráfico Plotly apilado de tiempos (`Aproximación` vs. `Ruta operativa`), selector de furgoneta con tabla de paradas, perfil de carga en tránsito ($0 \le L \le 22$) y exportación de la hoja de ruta a `.csv`.
* **`audit_view.py` (📊 Auditoría y LLMOps):** Evolución de ciclos encadenados (`fleet_history.jsonl`), auditoría del agente (`logs/agent_decisions.jsonl`: evolución de $\tau_{\text{mode}}$, distribución de regímenes, latencia media y tasa de *fallback*) y ficha de trazabilidad del modelo LightGBM activo (`run_id`, SHA-256 de `df_gold.parquet` y umbrales calibrados de saturación).

---

## ▶️ Requisitos y Arranque

Desde la raíz del proyecto (`TFM/`) con el entorno virtual activado:

```bash
# 1. Instalar las dependencias del frontal web (Streamlit + Plotly)
pip install -e ".[app]"

# 2. Arrancar el servidor local en http://localhost:8501
streamlit run app/streamlit_app.py
```

> **Configuración visual y secretos:** El tema corporativo se versiona en `.streamlit/config.toml`. Las claves de API se leen automáticamente desde `.env` (raíz del proyecto) o, de forma opcional, desde `.streamlit/secrets.toml` (ambos excluidos en `.gitignore`).