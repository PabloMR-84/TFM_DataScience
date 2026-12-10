"""Exportación de planes de ruta (JSON, fleet_state.json) y mapa interactivo Folium."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from routing.config import DEPOT_ADDRESS, DEPOT_LAT, DEPOT_LON, DEPOT_NAME
from routing.schemas import RoutePlan, VehicleState

logger = logging.getLogger(__name__)

VAN_COLORS: list[str] = [
    "#1f77b4",  # VAN_01 - Azul
    "#d62728",  # VAN_02 - Rojo
    "#2ca02c",  # VAN_03 - Verde
    "#9467bd",  # VAN_04 - Morado
    "#ff7f0e",  # VAN_05 - Naranja
    "#eab308",  # VAN_06 - Amarillo
]

VAN_COLOR_DOTS: list[str] = ["🔵", "🔴", "🟢", "🟣", "🟠", "🟡"]


def save_route_plan_json(plan: RoutePlan, output_path: Path) -> Path:
    """Guarda el contrato RoutePlan completo en formato JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        plan.model_dump_json(indent=2),
        encoding="utf-8",
    )
    logger.info("Plan de rutas guardado en %s", output_path)
    return output_path


def save_fleet_state_json(fleet_state: list[VehicleState], output_path: Path) -> Path:
    """Persiste el estado final de las 6 furgonetas para encadenar futuros ciclos."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [v.model_dump() for v in fleet_state]
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Estado final de flota guardado en %s", output_path)
    return output_path


def load_fleet_state_json(input_path: Path) -> list[VehicleState]:
    """Carga un estado previo de flota desde JSON."""
    if not input_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de estado de flota: {input_path}")
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    return [VehicleState.model_validate(item) for item in raw]


def _get_street_polyline(
    G,
    ox_module,
    nx_module,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> list[tuple[float, float]]:
    """Devuelve la polilínea calle a calle sobre el grafo OSMnx o línea recta si falla."""
    try:
        orig_node = ox_module.distance.nearest_nodes(G, X=lon1, Y=lat1)
        dest_node = ox_module.distance.nearest_nodes(G, X=lon2, Y=lat2)
        node_path = nx_module.shortest_path(G, orig_node, dest_node, weight="length")
        return [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in node_path]
    except Exception:
        return [(lat1, lon1), (lat2, lon2)]


def export_routes_map_html(
    plan: RoutePlan,
    output_path: Path,
    graph_path: Optional[Path] = None,
    initial_fleet_state: Optional[list[VehicleState]] = None,
    day_type_effective: Optional[str] = None,
) -> Path:
    """Genera un mapa interactivo Folium con aproximación (discontinua) y ruta (continua)."""
    import folium

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fmap = folium.Map(location=[41.6488, -0.8891], zoom_start=13, tiles=None)

    # Mapa base claro (resalta las rutas, sin API key y compatible con file:// y Streamlit)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Esri",
        name="Mapa Claro (Esri)",
        control=True,
    ).add_to(fmap)

    # Callejero oficial de España (capa alternativa seleccionable en el panel derecho)
    folium.TileLayer(
        tiles="https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0&Format=image/jpeg&TileMatrix={z}&TileCol={x}&TileRow={y}",
        attr="IGN España",
        name="Callejero (IGN España)",
        control=True,
        show=False,
    ).add_to(fmap)

    # Cargar grafo OSMnx si existe para trazado calle a calle
    G = None
    ox_module = None
    nx_module = None
    if graph_path is not None and graph_path.exists():
        try:
            import networkx as nx
            import osmnx as ox

            G = ox.load_graphml(graph_path)
            ox_module = ox
            nx_module = nx
        except Exception as exc:
            logger.warning("No se pudo cargar %s para el mapa (%s). Se usarán líneas directas.", graph_path, exc)

    # Marcador de la Base Logística de Cogullada
    folium.Marker(
        location=[DEPOT_LAT, DEPOT_LON],
        popup=f"<b>{DEPOT_NAME}</b><br>{DEPOT_ADDRESS}",
        tooltip=DEPOT_NAME,
        icon=folium.Icon(color="black", icon="home", prefix="fa"),
    ).add_to(fmap)

    init_map = {v.vehicle_id: v for v in (initial_fleet_state or [])}

    # Cargar nombres de operarios si existe data/fleet/fleet_operators.json
    van_labels: dict[str, str] = {}
    operators_file = Path(__file__).resolve().parents[2] / "data" / "fleet" / "fleet_operators.json"
    if operators_file.exists():
        try:
            import pandas as _pd
            ts_obj = _pd.Timestamp(plan.timestamp_objetivo)
            day_type = (
                day_type_effective
                if day_type_effective in ("WEEKDAY", "WEEKEND")
                else ("WEEKEND" if ts_obj.dayofweek >= 5 else "WEEKDAY")
            )
            hour = int(ts_obj.hour)
            raw_ops = json.loads(operators_file.read_text(encoding="utf-8")).get(day_type, {})
            active_shifts = []
            if day_type == "WEEKDAY":
                if hour >= 22 or hour < 6: active_shifts.append("Noche")
                if 6 <= hour < 14: active_shifts.append("Mañana Base")
                if 7 <= hour < 15: active_shifts.append("Refuerzo Mañana")
                if 14 <= hour < 22: active_shifts.append("Tarde")
            else:
                if 0 <= hour < 8: active_shifts.append("Noche")
                if 8 <= hour < 16: active_shifts.append("Mañana")
                if 13 <= hour < 21: active_shifts.append("Refuerzo Ocio")
                if 16 <= hour < 24: active_shifts.append("Tarde-Noche")
            for sh in active_shifts:
                for vid, name in raw_ops.get(sh, {}).items():
                    if str(name).strip():
                        short_num = vid.replace("VAN_", "")
                        van_labels[vid] = f"{short_num} · {str(name).strip()}"
        except Exception:
            pass

    for idx, route in enumerate(plan.routes):
        color = VAN_COLORS[idx % len(VAN_COLORS)]
        dot = VAN_COLOR_DOTS[idx % len(VAN_COLOR_DOTS)]
        short_default = f"{route.vehicle_id.replace('VAN_', '')} · Refuerzo / Sin titular"
        van_title = van_labels.get(route.vehicle_id, short_default)
        layer_name = (
            f"{dot} {van_title} | {len(route.stops)} paradas | "
            f"Traslado: {route.approach_time_min:.0f}m + Ruta: {route.route_duration_min:.0f}m"
        )
        fg = folium.FeatureGroup(name=layer_name, show=True)

        if not route.stops:
            fg.add_to(fmap)
            continue

        # 1. Tramo de aproximación (línea discontinua) desde el origen real hasta la parada #1
        init_veh = init_map.get(route.vehicle_id)
        start_lat = DEPOT_LAT if route.start_location_type == "DEPOT" else (init_veh.latitude if init_veh else None)
        start_lon = DEPOT_LON if route.start_location_type == "DEPOT" else (init_veh.longitude if init_veh else None)

        first_stop = route.stops[0]
        if start_lat is not None and start_lon is not None:
            pts_app = (
                _get_street_polyline(G, ox_module, nx_module, start_lat, start_lon, first_stop.latitude, first_stop.longitude)
                if G is not None
                else [(start_lat, start_lon), (first_stop.latitude, first_stop.longitude)]
            )
            folium.PolyLine(
                locations=pts_app,
                color=color,
                weight=3.0,
                opacity=0.65,
                dash_array="8, 8",
                tooltip=f"{route.vehicle_id} — Aproximación ({route.approach_time_min:.1f} min, {route.approach_distance_km:.2f} km)",
            ).add_to(fg)

        # 2. Tramos operativos entre paradas (línea continua, <= 90 min)
        for s_idx, stop in enumerate(route.stops):
            if s_idx > 0:
                prev = route.stops[s_idx - 1]
                pts_seg = (
                    _get_street_polyline(G, ox_module, nx_module, prev.latitude, prev.longitude, stop.latitude, stop.longitude)
                    if G is not None
                    else [(prev.latitude, prev.longitude), (stop.latitude, stop.longitude)]
                )
                folium.PolyLine(
                    locations=pts_seg,
                    color=color,
                    weight=4.5,
                    opacity=0.90,
                ).add_to(fg)

            # Marcador de parada
            badge = "RETIRAR" if stop.action == "PICKUP" else "REPONER"
            popup_html = (
                f"<b>{route.vehicle_id} — Parada #{stop.stop_order}</b><br>"
                f"Estación: [{stop.station_id}] {stop.station_name}<br>"
                f"Acción: <b>{badge} {stop.bikes_quantity} bicis</b><br>"
                f"Carga furgoneta tras parada: {stop.expected_van_load}/22<br>"
                f"Tiempo acumulado ruta: {stop.cumulative_route_time_min:.1f} min"
            )
            folium.CircleMarker(
                location=[stop.latitude, stop.longitude],
                radius=7,
                color=color,
                fill=True,
                fill_color="#ffffff" if stop.action == "DROPOFF" else color,
                fill_opacity=0.95,
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"{route.vehicle_id} #{stop.stop_order}: {badge} {stop.bikes_quantity} ({stop.station_name})",
            ).add_to(fg)

        # 3. Tramo de regreso a base (si return_to_base=True)
        if plan.return_to_base:
            last_stop = route.stops[-1]
            pts_ret = (
                _get_street_polyline(G, ox_module, nx_module, last_stop.latitude, last_stop.longitude, DEPOT_LAT, DEPOT_LON)
                if G is not None
                else [(last_stop.latitude, last_stop.longitude), (DEPOT_LAT, DEPOT_LON)]
            )
            folium.PolyLine(
                locations=pts_ret,
                color=color,
                weight=3.0,
                opacity=0.55,
                dash_array="4, 8",
                tooltip=f"{route.vehicle_id} — Regreso a base ({route.return_time_min:.1f} min)",
            ).add_to(fg)

        fg.add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)
    fmap.save(str(output_path))
    logger.info("Mapa interactivo Folium guardado en %s", output_path)
    return output_path