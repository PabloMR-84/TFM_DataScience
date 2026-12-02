"""Gestión de la matriz viaria real de Zaragoza y conexiones con el garaje de Cogullada."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import networkx as nx
import numpy as np
import pandas as pd

from routing.config import (
    DEPOT_LAT,
    DEPOT_LON,
    FALLBACK_SPEED_KMH,
    FALLBACK_TORTUOSITY_FACTOR,
    URBAN_SPEED_FACTOR,
)

logger = logging.getLogger(__name__)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia geodésica en metros entre dos coordenadas (lat, lon)."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _fallback_road_metrics(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Estima (distance_m, duration_sec) con Haversine + tortuosidad urbana."""
    dist_m = _haversine_m(lat1, lon1, lat2, lon2) * FALLBACK_TORTUOSITY_FACTOR
    speed_mps = (FALLBACK_SPEED_KMH * 1000.0) / 3600.0
    dur_sec = dist_m / speed_mps
    return dist_m, dur_sec


@dataclass
class RoadNetwork:
    """Contenedor en memoria de distancias y tiempos reales entre estaciones y base logística."""

    station_ids: list[int]
    station_to_idx: dict[int, int]
    dist_matrix_m: np.ndarray        # (N, N)
    time_matrix_sec: np.ndarray      # (N, N)
    depot_to_station_m: np.ndarray   # (N,)
    depot_to_station_sec: np.ndarray # (N,)
    station_to_depot_m: np.ndarray   # (N,)
    station_to_depot_sec: np.ndarray # (N,)
    depot_source: str                # "osmnx" o "haversine_fallback"

    def get_station_pair(self, origin_id: int, dest_id: int) -> tuple[float, float]:
        """Devuelve (distance_m, duration_sec) entre dos estaciones Bizi."""
        i = self.station_to_idx[origin_id]
        j = self.station_to_idx[dest_id]
        return float(self.dist_matrix_m[i, j]), float(self.time_matrix_sec[i, j])

    def get_depot_to_station(self, station_id: int) -> tuple[float, float]:
        """Devuelve (distance_m, duration_sec) desde el garaje de Cogullada a una estación."""
        idx = self.station_to_idx[station_id]
        return float(self.depot_to_station_m[idx]), float(self.depot_to_station_sec[idx])

    def get_station_to_depot(self, station_id: int) -> tuple[float, float]:
        """Devuelve (distance_m, duration_sec) desde una estación al garaje de Cogullada."""
        idx = self.station_to_idx[station_id]
        return float(self.station_to_depot_m[idx]), float(self.station_to_depot_sec[idx])


def _compute_depot_vectors_osmnx(
    df_stations: pd.DataFrame,
    station_ids: list[int],
    graph_path: Path,
    depot_lat: float,
    depot_lon: float,
    speed_factor: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Calcula con Dijkstra sobre zaragoza_drive.graphml los tiempos/distancias desde y hacia el garaje."""
    import osmnx as ox

    logger.info("Cargando grafo viario OSMnx desde %s para conectar el garaje...", graph_path)
    G = ox.load_graphml(graph_path)

    # Asegurar componente fuertemente conexo y pesos de tiempo real
    largest_scc = max(nx.strongly_connected_components(G), key=len)
    G = G.subgraph(largest_scc).copy()
    G = ox.add_edge_speeds(G)
    G = ox.add_edge_travel_times(G)

    for _, _, _, data in G.edges(keys=True, data=True):
        base_tt = float(data.get("travel_time", 1.0))
        data["urban_travel_time"] = base_tt / speed_factor

    # Mapear coordenadas de garaje y estaciones a nodos del grafo
    st_indexed = df_stations.set_index("station_id").loc[station_ids]
    lats = st_indexed["latitude"].to_numpy(dtype=float)
    lons = st_indexed["longitude"].to_numpy(dtype=float)

    depot_node = int(ox.distance.nearest_nodes(G, X=depot_lon, Y=depot_lat))
    station_nodes = ox.distance.nearest_nodes(G, X=lons, Y=lats)

    # Dijkstra desde el garaje hacia todas las estaciones (salida de turno)
    dist_from_depot = nx.single_source_dijkstra_path_length(G, depot_node, weight="length")
    time_from_depot = nx.single_source_dijkstra_path_length(G, depot_node, weight="urban_travel_time")

    # Dijkstra sobre grafo invertido para el regreso hacia el garaje
    G_rev = G.reverse(copy=False)
    dist_to_depot = nx.single_source_dijkstra_path_length(G_rev, depot_node, weight="length")
    time_to_depot = nx.single_source_dijkstra_path_length(G_rev, depot_node, weight="urban_travel_time")

    n = len(station_ids)
    d2s_m = np.zeros(n, dtype=float)
    d2s_sec = np.zeros(n, dtype=float)
    s2d_m = np.zeros(n, dtype=float)
    s2d_sec = np.zeros(n, dtype=float)

    for idx, (node, lat, lon) in enumerate(zip(station_nodes, lats, lons)):
        node_int = int(node)
        if node_int in dist_from_depot and node_int in time_from_depot:
            d2s_m[idx] = float(dist_from_depot[node_int])
            d2s_sec[idx] = float(time_from_depot[node_int])
        else:
            d2s_m[idx], d2s_sec[idx] = _fallback_road_metrics(depot_lat, depot_lon, lat, lon)

        if node_int in dist_to_depot and node_int in time_to_depot:
            s2d_m[idx] = float(dist_to_depot[node_int])
            s2d_sec[idx] = float(time_to_depot[node_int])
        else:
            s2d_m[idx], s2d_sec[idx] = _fallback_road_metrics(lat, lon, depot_lat, depot_lon)

    return d2s_m, d2s_sec, s2d_m, s2d_sec


def load_road_network(
    distances_path: Path,
    dim_stations_path: Path,
    graph_path: Optional[Path] = None,
    depot_lat: float = DEPOT_LAT,
    depot_lon: float = DEPOT_LON,
    speed_factor: float = URBAN_SPEED_FACTOR,
) -> RoadNetwork:
    """Carga la matriz OD de estaciones (Gold) y conecta las rutas desde/hacia el garaje."""
    if not distances_path.exists():
        raise FileNotFoundError(f"No se encontró la matriz viaria: {distances_path}")
    if not dim_stations_path.exists():
        raise FileNotFoundError(f"No se encontró dim_stations: {dim_stations_path}")

    df_dist = pd.read_parquet(distances_path)
    df_stations = pd.read_parquet(dim_stations_path)

    station_ids = sorted(df_stations["station_id"].astype(int).unique().tolist())
    station_to_idx = {sid: i for i, sid in enumerate(station_ids)}
    n = len(station_ids)

    dist_pivot = (
        df_dist.pivot(index="origin_id", columns="destination_id", values="distance_m")
        .reindex(index=station_ids, columns=station_ids)
        .fillna(0.0)
    )
    time_pivot = (
        df_dist.pivot(index="origin_id", columns="destination_id", values="duration_sec")
        .reindex(index=station_ids, columns=station_ids)
        .fillna(0.0)
    )

    dist_matrix_m = dist_pivot.to_numpy(dtype=float)
    time_matrix_sec = time_pivot.to_numpy(dtype=float)

    # Conectar garaje de Cogullada con las 276 estaciones
    depot_source = "haversine_fallback"
    if graph_path is not None and graph_path.exists():
        try:
            d2s_m, d2s_sec, s2d_m, s2d_sec = _compute_depot_vectors_osmnx(
                df_stations=df_stations,
                station_ids=station_ids,
                graph_path=graph_path,
                depot_lat=depot_lat,
                depot_lon=depot_lon,
                speed_factor=speed_factor,
            )
            depot_source = "osmnx"
        except Exception as exc:
            logger.warning("Fallo calculando rutas de garaje con OSMnx (%s). Usando fallback Haversine.", exc)

    if depot_source == "haversine_fallback":
        st_indexed = df_stations.set_index("station_id").loc[station_ids]
        d2s_m = np.zeros(n, dtype=float)
        d2s_sec = np.zeros(n, dtype=float)
        for idx, row in enumerate(st_indexed.itertuples()):
            d2s_m[idx], d2s_sec[idx] = _fallback_road_metrics(
                depot_lat, depot_lon, float(row.latitude), float(row.longitude)
            )
        s2d_m = d2s_m.copy()
        s2d_sec = d2s_sec.copy()

    logger.info(
        "Red viaria cargada: %d estaciones | conexión garaje: %s (media aproximación: %.1f min).",
        n,
        depot_source,
        float(np.mean(d2s_sec)) / 60.0,
    )

    return RoadNetwork(
        station_ids=station_ids,
        station_to_idx=station_to_idx,
        dist_matrix_m=dist_matrix_m,
        time_matrix_sec=time_matrix_sec,
        depot_to_station_m=d2s_m,
        depot_to_station_sec=d2s_sec,
        station_to_depot_m=s2d_m,
        station_to_depot_sec=s2d_sec,
        depot_source=depot_source,
    )