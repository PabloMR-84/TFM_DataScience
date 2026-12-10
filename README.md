# TFM_DataScience — SmartRebalance ZGZ

**SmartRebalance ZGZ** es un sistema analítico, predictivo y prescriptivo para la gestión proactiva de la red de bicicletas públicas **Bizi Zaragoza** (276 estaciones). El proyecto integra un pipeline de datos con arquitectura Medallón (*Bronze -> Silver -> Gold*) y red viaria real (OSMnx), modelos de Machine Learning multi-horizonte (`+1h`, `+2h` y `+3h`) con trazabilidad SHA-256 y calibración dinámica de umbrales de saturación, un agente LLM autónomo para regular el parámetro operativo $\tau_{\text{mode}}$, un motor prescriptivo de optimización de rutas **CVRPPD** en **Google OR-Tools** (política adaptativa en cascada de 3 niveles y calendario de turnos continuos de 8 horas sin turnos partidos), un orquestador operativo *end-to-end* para el despacho en bloque de la flota (hasta 6 furgonetas de 22 plazas en operación 24 horas) y un **panel operativo interactivo en Streamlit** con acceso separado por roles (**Operario**, **Administrador** y **Modo Demo**), tema claro/oscuro corporativo Bizi Zaragoza, cuadrante semanal de plantilla y mapas calle a calle.

---

## Estructura del Proyecto

El repositorio sigue una arquitectura modular estándar (*src-layout*) que separa la ingesta, la lógica empaquetada, los scripts ejecutables, el frontal web, los artefactos entrenados y la experimentación. Cada carpeta principal incluye su propio `README.md` con el detalle técnico de su contenido:

```text
TFM/
├── .github/workflows/    # Automatización de captura periódica cada 10 min (GitHub Actions)
├── .streamlit/           # Tema visual Bizi (config.toml) y secretos locales (secrets.toml, ignorado en Git)
├── app/                  # Frontal operativo en Streamlit (Operario, Admin, Modo Demo, tema claro/oscuro, views/)
├── assets/               # Imágenes y recursos visuales para la documentación
├── data/                 # Capas Medallón (raw, silver, gold), plantilla (fleet/), demo/, predicciones y rutas
├── docs/                 # Documentación técnica y memoria de entregas del TFM
├── logs/                 # Trazabilidad JSONL: LLMOps (agent_decisions) y flota (fleet_history)
├── models/               # Modelos entrenados (locales) y metadatos versionados (metadata.json + SHA-256)
├── notebooks/            # Cuadernos de experimentación, evaluación, SHAP, agente LLM y rutas
├── scripts/              # Orquestadores ejecutables (ETL, train, predict, route, dispatch y build_demo_pack)
├── src/                  # Código fuente empaquetado (etl/, modeling/, agent/, routing/, orchestration/)
├── .env                  # Variables de entorno locales (BIZI_API_KEY, GEMINI_API_KEY, ADMIN_PASSWORD)
├── .gitignore            # Exclusiones de control de versiones (binarios, datos vivos, caché, logs)
├── CHANGELOG.md          # Registro cronológico de versiones y cambios
├── CONTRIBUTING.md       # Guía y convenciones de contribución al repositorio
├── extract.py            # Script ligero de captura automatizada (GitHub Actions)
├── LICENSE               # Licencia del repositorio
├── pyproject.toml        # Empaquetado, dependencias y entry points CLI
├── README.md             # Documentación general, instalación y puesta en marcha
└── requirements.txt      # Listado de dependencias del entorno
```

> **Documentación detallada por módulo:** Consulta los `README.md` específicos dentro de `app/`, `data/`, `notebooks/`, `scripts/`, `src/` y `models/` para ver esquemas de datos, matriz de turnos de 8 horas, política en cascada, contratos de entrada/salida y referencia completa de comandos CLI.

---

## Requisitos e Instalación

### 1. Requisitos previos

* **Python 3.10** o superior.
* **Git** para la gestión del repositorio.

### 2. Creación del entorno virtual e instalación de dependencias

Desde la raíz del proyecto (`TFM/`), crea y activa un entorno virtual e instala el proyecto en **modo editable** (`-e .`) para registrar los cinco paquetes internos (`etl`, `modeling`, `agent`, `routing`, `orchestration`) y los comandos CLI definidos en `pyproject.toml`:

```bash
# 1. Crear el entorno virtual
python -m venv .venv

# 2. Activar el entorno virtual
# En Windows (Git Bash / MINGW64):
source .venv/Scripts/activate
# En Windows (PowerShell):
# .venv\Scripts\Activate.ps1
# En Linux / macOS:
# source .venv/bin/activate

# 3. Instalar el paquete local y sus dependencias de producción en modo editable
pip install -e .

# 4. Instalar dependencias del panel operativo web (Streamlit + Plotly)
pip install -e ".[app]"

# (Opcional) Instalar también dependencias para ejecutar los notebooks (Optuna, SHAP, XGBoost, gráficos)
pip install -e ".[app,notebooks]"
```

*(Como alternativa, también puedes instalar el entorno completo mediante `pip install -r requirements.txt` seguido de `pip install -e .`).*

---

## Ejecución Rápida (Pipelines y Panel Web)

Todos los flujos están desacoplados y se ejecutan desde la raíz del proyecto (`TFM/`), tanto mediante `python scripts/...` como a través de sus *entry points* CLI o el panel web:

### 1. Pipeline ETL (*Bronze -> Silver -> Gold*)
Sincroniza el histórico, procesa las capas `data/silver/` y `data/gold/` y reutiliza la caché de la matriz viaria (`dim_station_distances.parquet`):
```bash
python scripts/main_BBDD.py
# o mediante CLI:
smartrebalance-etl
```

### 2. Entrenamiento del Modelo Predictivo (LightGBM `+1h`, `+2h`, `+3h`)
Lee `data/gold/`, calcula el hash **SHA-256**, entrena los modelos multi-horizonte, calibra en Validación (`df_val`) los umbrales óptimos de saturación y guarda artefactos, `metadata.json`, `training_history.jsonl` y el *snapshot* local en `data/snapshots_train/`:
```bash
python scripts/train_model.py
# o mediante CLI:
smartrebalance-train
```

### 3. Inferencia Batch (Predicciones y Alertas)
Carga los modelos serializados y umbrales calibrados sin reentrenar y exporta las predicciones y banderas de alerta a `data/predictions/predictions_lgbm.parquet`:
```bash
# Ventana reciente por defecto (últimas 72 horas, recomendada para criticidad causal)
python scripts/predict_model.py

# Solo el instante más reciente capturado
smartrebalance-predict --latest-only
```

### 4. Optimización Prescriptiva de Rutas (Ciclo Único)
Consulta al agente LLM (`src/agent/`) para fijar $\tau_{\text{mode}}$ (o acepta `--tau-mode` manual), aplica los turnos continuos de 8 horas y la política en cascada de 3 niveles, y genera rutas JSON + mapa interactivo Folium (Esri/IGN) agrupados por día (`YYYY-MM-DD/`):
```bash
python scripts/plan_routes.py
# Prueba rápida sin llamar al LLM:
smartrebalance-route --tau-mode 0.60
```

### 5. Despacho Operativo End-to-End en Bloque (v1)
Orquestador principal que encadena en un solo comando **ETL rápido -> Inferencia LightGBM -> Agente LLM -> OR-Tools** y gestiona automáticamente el estado vivo de la flota (`fleet_state.json`) y su trazabilidad acumulativa (`fleet_history.jsonl`):
```bash
# Operación normal en producción (data/routes/)
python scripts/run_dispatch.py
# o mediante CLI:
smartrebalance-dispatch

# Prueba limpia aislada en data/routes_test/ desde el garaje de Cogullada
python scripts/run_dispatch.py --output-dir data/routes_test --clean-output
```

### 6. Panel Operativo Interactivo (Streamlit)
Interfaz web con acceso separado por roles (**Operario** con PIN individual, **Administrador** con `ADMIN_PASSWORD` y **Modo Demo** sin credenciales sobre 12 simulaciones precalculadas en `data/demo/`), persistencia de sesión y pestañas ante recargas (`F5`), conmutador de tema claro/oscuro alineado con la paleta de **Bizi Zaragoza** y conexión directa a `src/orchestration/` y `src/routing/`:
```bash
streamlit run app/streamlit_app.py
```

> **Paquete del Modo Demo (`data/demo/`):** Para usar el Modo Demo sin necesidad de regenerar las simulaciones ni consumir cuota de API, descarga la carpeta `data/demo/` desde [Google Drive](https://drive.google.com/drive/folders/14lUzigEd7Uj3w10gJnFT8jx2-6kZwKcL?usp=sharing) y colócala en `data/demo/`. También puedes regenerarla en local ejecutando `python scripts/build_demo_pack.py`.

---

## Configuración de Credenciales y Entorno (`.env` y Streamlit)

El proyecto requiere claves de API locales para la descarga en vivo desde DatosBizi (`BIZI_API_KEY`), para la ejecución del agente autónomo de regulación de $\tau_{\text{mode}}$ basado en Google Gemini (`GEMINI_API_KEY`) y para el acceso al portal de administrador (`ADMIN_PASSWORD`).

### Pasos para obtener la clave de API de DatosBizi (`BIZI_API_KEY`):

Para realizar descargas en vivo de datasets extensos (como el histórico macro en CSV de `/api/history`) o ejecutar peticiones masivas, la API de DatosBizi requiere autenticación mediante una cabecera `x-api-key`.

1. **Acceder a la sección de desarrolladores:**  
   Abre el navegador y dirígete al apartado de la API: [datosbizi.com/developers#register-api](https://datosbizi.com/developers#register-api).

2. **Ir al bloque de generación de claves:**  
   Localiza este bloque en la web y haz clic en el botón **"Iniciar sesión para crear tu clave"**.

   ![Consigue tu clave de API](assets/get_api_key.png)

3. **Autenticación en la plataforma:**  
   Inicia sesión con tu cuenta de usuario o regístrate directamente utilizando tu correo electrónico o mediante inicio de sesión rápido con **Google** o **GitHub**.

4. **Crear la clave personal:**  
   Una vez iniciada la sesión, escribe el motivo o identificación del proyecto en el campo *"¿Para qué la vas a usar?"* (por ejemplo: `Mi integración` o `TFM SmartRebalance`) y presiona el botón **"Crear clave"**.

5. **Copiar la clave:**  
   Copia la API Key alfanumérica resultante que se mostrará en pantalla.

### Pasos para obtener la clave de API de Google Gemini (`GEMINI_API_KEY`):

El agente autónomo encargado de regular el parámetro $\tau_{\text{mode}}$ (`src/agent/` y `notebooks/agente_tau.ipynb`) utiliza los modelos de Google Gemini (`gemini-3.5-flash-lite` y `gemini-3.5-flash` como respaldo), por lo que requiere una clave de API de Google AI Studio.

1. **Acceder a Google AI Studio:**  
   Abre el navegador y dirígete al panel de claves de API: [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey).

2. **Autenticación con Google:**  
   Inicia sesión con tu cuenta de Google y acepta los términos del servicio si es tu primera vez en la plataforma.

3. **Generar la clave de API:**  
   Haz clic en el botón **"Create API key"** (*Crear clave de API*). Si el sistema te lo solicita, selecciona un proyecto existente de Google Cloud o elige la opción para crear uno nuevo automáticamente.

4. **Copiar la clave:**  
   Copia la clave alfanumérica generada que aparecerá en pantalla y guárdala en un lugar seguro.

### Configuración del archivo local `.env` (y opcional `.streamlit/secrets.toml`):

Crea o edita un archivo llamado `.env` ubicado en la raíz del proyecto (`TFM/.env`) y añade tus claves con la siguiente sintaxis:

```env
BIZI_API_KEY=tu_clave_datosbizi_aqui
GEMINI_API_KEY=tu_clave_gemini_aqui
ADMIN_PASSWORD=tu_clave_administrador_aqui
ENABLE_DEMO_MODE=true
```

Para el panel web de Streamlit, `app/backend.py` lee automáticamente `.env` y, opcionalmente, admite `.streamlit/secrets.toml` (en formato TOML con comillas dobles, también ignorado en `.gitignore`):

```toml
GEMINI_API_KEY = "tu_clave_gemini_aqui"
BIZI_API_KEY = "tu_clave_datosbizi_aqui"
ADMIN_PASSWORD = "tu_clave_administrador_aqui"
ENABLE_DEMO_MODE = true
```

> **Nota de Seguridad e Integridad:**
> * Tanto `.env` como `.streamlit/secrets.toml` se encuentran ignorados en `.gitignore` para evitar que las credenciales personales se suban al repositorio remoto.
> * Si ejecutas el pipeline ETL sin `BIZI_API_KEY`, el sistema utilizará el **modo de ejecución offline**, cargando los archivos locales previamente descargados en la carpeta `data/raw/` sin interrumpir el funcionamiento.
> * La clave `GEMINI_API_KEY` es necesaria para ejecutar el agente LLM de regulación de $\tau_{\text{mode}}$; en caso de fallo de conectividad o cuota durante la operación, el grafo cuenta con un **fallback determinista** para no bloquear el cálculo de rutas.