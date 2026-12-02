"""Configuración operativa de flota, base logística y umbrales para src/routing/."""

from __future__ import annotations

from pathlib import Path

# ==============================================================================
# RUTAS DEL PROYECTO
# ==============================================================================
ROOT_DIR: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = ROOT_DIR / "data"
RAW_DIR: Path = DATA_DIR / "raw"
GOLD_DIR: Path = DATA_DIR / "gold"
PREDICTIONS_DIR: Path = DATA_DIR / "predictions"
ROUTES_OUTPUT_DIR: Path = DATA_DIR / "routes"

DEFAULT_PREDICTIONS_PATH: Path = PREDICTIONS_DIR / "predictions_lgbm.parquet"
DEFAULT_DIM_STATIONS_PATH: Path = GOLD_DIR / "dim_stations.parquet"
DEFAULT_DISTANCES_PATH: Path = GOLD_DIR / "dim_station_distances.parquet"
DEFAULT_GRAPH_PATH: Path = RAW_DIR / "zaragoza_drive.graphml"

TIMEZONE: str = "Europe/Madrid"

# ==============================================================================
# BASE LOGÍSTICA (GARAJE DE RELEVO DE FLOTA)
# ==============================================================================
DEPOT_NAME: str = "Base Logística Cogullada"
DEPOT_ADDRESS: str = "Carretera de Cogullada, 20, naves 5-6, Zaragoza"
DEPOT_LAT: float = 41.6716
DEPOT_LON: float = -0.8655

# Factor de velocidad urbana consistente con src/etl/config.py
URBAN_SPEED_FACTOR: float = 0.70
# Respaldo Haversine si no existe zaragoza_drive.graphml en disco
FALLBACK_SPEED_KMH: float = 22.0
FALLBACK_TORTUOSITY_FACTOR: float = 1.30

# ==============================================================================
# PARÁMETROS REALES DE LA FLOTA (BIZI ZARAGOZA)
# ==============================================================================
NUM_VEHICLES: int = 6
VEHICLE_CAPACITY: int = 22
INITIAL_LOAD: int = 11  # 50% de capacidad al salir de base
MAX_ROUTE_DURATION_MIN: int = 90  # Techo estricto para la ruta entre paradas
SERVICE_TIME_MIN: int = 6  # Maniobra + carga/descarga por parada
SOLVER_TIME_LIMIT_SEC: int = 15
GLOBAL_SPAN_COST_COEFFICIENT: int = 10  # Equidad entre operarios

VEHICLE_IDS: list[str] = [f"VAN_{i:02d}" for i in range(1, NUM_VEHICLES + 1)]

# ==============================================================================
# UMBRALES DE DEMANDA Y CALIBRACIÓN
# ==============================================================================
OCCUPANCY_LOW_THRESHOLD: float = 0.20
OCCUPANCY_HIGH_THRESHOLD: float = 0.80
TARGET_OCCUPANCY: float = 0.50
MIN_BIKES_MOVE: int = 3

# Umbrales calibrados de alerta de saturación por horizonte (src/modeling/features.py)
SATURATION_ALERT_THRESHOLDS: dict[int, float] = {
    1: 0.74,
    2: 0.70,
    3: 0.65,
}