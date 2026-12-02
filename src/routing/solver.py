"""Motor prescriptivo CVRPPD en Google OR-Tools con orígenes reales y aproximación desacoplada."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import pandas as pd
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from routing.config import (
    DEPOT_ADDRESS,
    DEPOT_LAT,
    DEPOT_LON,
    GLOBAL_SPAN_COST_COEFFICIENT,
    INITIAL_LOAD,
    MAX_ROUTE_DURATION_MIN,
    NUM_VEHICLES,
    SERVICE_TIME_MIN,
    SOLVER_TIME_LIMIT_SEC,
    VEHICLE_CAPACITY,
    VEHICLE_IDS,
)
from routing.network import RoadNetwork
from routing.schemas import (
    RoutePlan,
    RoutePlanKPIs,
    RouteStop,
    VehicleRoute,
    VehicleState,
)

logger = logging.getLogger(__name__)


def build_default_depot_fleet_state(
    num_vehicles: int = NUM_VEHICLES,
    initial_load: int = INITIAL_LOAD,
) -> list[VehicleState]:
    """Crea el estado inicial estándar: todas las furgonetas en el garaje de Cogullada."""
    return [
        VehicleState(
            vehicle_id=VEHICLE_IDS[i] if i < len(VEHICLE_IDS) else f"VAN_{i + 1:02d}",
            location_type="DEPOT",
            station_id=None,
            latitude=DEPOT_LAT,
            longitude=DEPOT_LON,
            current_load=initial_load,
        )
        for i in range(num_vehicles)
    ]


def build_virtual_fleet_state(
    num_vehicles: int = NUM_VEHICLES,
    initial_load: int = INITIAL_LOAD,
) -> list[VehicleState]:
    """Crea el estado inicial en modo benchmark (depósito virtual a coste 0)."""
    return [
        VehicleState(
            vehicle_id=VEHICLE_IDS[i] if i < len(VEHICLE_IDS) else f"VAN_{i + 1:02d}",
            location_type="VIRTUAL",
            station_id=None,
            latitude=None,
            longitude=None,
            current_load=initial_load,
        )
        for i in range(num_vehicles)
    ]


def solve_cvrppd(
    candidates_df: pd.DataFrame,
    network: RoadNetwork,
    fleet_state: list[VehicleState],
    timestamp_objetivo: pd.Timestamp,
    tau_mode: float,
    regimen: Literal["REACTIVO", "HIBRIDO", "PREDICTIVO"],
    horizonte_prioritario: str,
    start_mode: Literal["depot", "fleet_state", "virtual"] = "depot",
    return_to_base: bool = False,
    max_route_duration_min: int = MAX_ROUTE_DURATION_MIN,
    service_time_min: int = SERVICE_TIME_MIN,
    time_limit_sec: int = SOLVER_TIME_LIMIT_SEC,
) -> RoutePlan:
    """Resuelve el CVRPPD para 1 ciclo operativo y devuelve el contrato RoutePlan completo."""
    t0 = time.time()
    num_vehicles = len(fleet_state)
    n_candidates = len(candidates_df)
    service_sec = int(service_time_min * 60)
    max_route_sec = int(max_route_duration_min * 60)

    # Caso borde: sin estaciones candidatas
    if n_candidates == 0:
        return _build_empty_plan(
            fleet_state=fleet_state,
            timestamp_objetivo=timestamp_objetivo,
            tau_mode=tau_mode,
            regimen=regimen,
            horizonte_prioritario=horizonte_prioritario,
            start_mode=start_mode,
            return_to_base=return_to_base,
            runtime_sec=time.time() - t0,
        )

    # --------------------------------------------------------------------------
    # 1. DISEÑO DE NODOS DEL GRAFO OR-TOOLS
    #    [0 .. n_candidates-1]                 -> Estaciones candidatas
    #    [n_candidates .. n_candidates+K-1]    -> Nodos de inicio (1 por furgoneta)
    #    [n_candidates+K .. n_candidates+2K-1] -> Nodos de fin (1 por furgoneta)
    # --------------------------------------------------------------------------
    start_nodes = [n_candidates + v for v in range(num_vehicles)]
    end_nodes = [n_candidates + num_vehicles + v for v in range(num_vehicles)]
    total_nodes = n_candidates + 2 * num_vehicles

    start_node_to_veh = {node: v for v, node in enumerate(start_nodes)}
    end_node_to_veh = {node: v for v, node in enumerate(end_nodes)}

    cand_station_ids = candidates_df["station_id"].astype(int).tolist()
    cand_demands = candidates_df["net_demand"].astype(int).tolist()
    cand_penalties = candidates_df["drop_penalty"].astype(int).tolist()

    def _travel_metrics(from_node: int, to_node: int) -> tuple[float, float]:
        """Devuelve (distance_m, travel_sec) entre dos nodos del modelo OR-Tools."""
        if from_node == to_node:
            return 0.0, 0.0

        # Salida desde nodo de inicio de vehículo
        if from_node in start_node_to_veh:
            if to_node >= n_candidates:
                return 0.0, 0.0  # Vehículo sin paradas (start -> end)
            veh = fleet_state[start_node_to_veh[from_node]]
            dest_sid = cand_station_ids[to_node]
            if veh.location_type == "DEPOT":
                return network.get_depot_to_station(dest_sid)
            if veh.location_type == "STATION" and veh.station_id is not None:
                return network.get_station_pair(veh.station_id, dest_sid)
            return 0.0, 0.0  # VIRTUAL

        # Llegada a nodo de fin de vehículo
        if to_node in end_node_to_veh:
            if from_node >= n_candidates or not return_to_base:
                return 0.0, 0.0
            orig_sid = cand_station_ids[from_node]
            return network.get_station_to_depot(orig_sid)

        # Tramo entre dos estaciones candidatas
        if from_node < n_candidates and to_node < n_candidates:
            return network.get_station_pair(cand_station_ids[from_node], cand_station_ids[to_node])

        return 0.0, 0.0

    # --------------------------------------------------------------------------
    # 2. CONFIGURACIÓN DEL ROUTING MODEL
    # --------------------------------------------------------------------------
    manager = pywrapcp.RoutingIndexManager(total_nodes, num_vehicles, start_nodes, end_nodes)
    routing = pywrapcp.RoutingModel(manager)

    # A) Callback de COSTE (función objetivo):
    #    Incluye aproximación real (start -> parada #1) + conducción entre paradas + servicio + regreso si aplica.
    def cost_callback(from_index: int, to_index: int) -> int:
        u = manager.IndexToNode(from_index)
        v = manager.IndexToNode(to_index)
        _, travel_sec = _travel_metrics(u, v)
        svc = service_sec if u < n_candidates else 0
        return int(round(travel_sec)) + svc

    cost_cb_idx = routing.RegisterTransitCallback(cost_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(cost_cb_idx)

    # B) Callback de TIEMPO OPERATIVO (techo estricto de 90 min):
    #    Desacopla la aproximación inicial (start -> parada #1 = 0) y el regreso a base (parada_N -> end = 0)
    #    para que los 90 minutos cubran estrictamente la ruta operativa entre paradas.
    def route_time_callback(from_index: int, to_index: int) -> int:
        u = manager.IndexToNode(from_index)
        v = manager.IndexToNode(to_index)
        if u in start_node_to_veh:
            return 0  # Aproximación fuera del techo de 90 min
        if v in end_node_to_veh:
            return service_sec if u < n_candidates else 0  # Incluye servicio de la última parada
        _, travel_sec = _travel_metrics(u, v)
        return int(round(travel_sec)) + service_sec

    time_cb_idx = routing.RegisterTransitCallback(route_time_callback)
    routing.AddDimension(
        time_cb_idx,
        0,              # Sin tiempos de espera muertos
        max_route_sec,  # Techo estricto de 90 min para la ruta
        True,           # Empezar en 0 al llegar a la primera parada
        "RouteTime",
    )
    time_dimension = routing.GetDimensionOrDie("RouteTime")
    time_dimension.SetGlobalSpanCostCoefficient(GLOBAL_SPAN_COST_COEFFICIENT)

    # C) Dimensión de CAPACIDAD (0 <= carga <= 22, arrancando en la carga real de cada furgoneta)
    def demand_callback(from_index: int) -> int:
        node = manager.IndexToNode(from_index)
        return cand_demands[node] if node < n_candidates else 0

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        [VEHICLE_CAPACITY] * num_vehicles,
        False,  # Permite fijar carga inicial distinta de 0 por vehículo
        "Capacity",
    )
    cap_dimension = routing.GetDimensionOrDie("Capacity")
    for v_idx, veh in enumerate(fleet_state):
        start_idx = routing.Start(v_idx)
        cap_dimension.CumulVar(start_idx).SetRange(veh.current_load, veh.current_load)

    # D) Nodos opcionales con Drop Penalty proporcional a criticidad y volumen
    for node_idx in range(n_candidates):
        routing.AddDisjunction([manager.NodeToIndex(node_idx)], cand_penalties[node_idx])

    # --------------------------------------------------------------------------
    # 3. PARÁMETROS DE BÚSQUEDA (PATH_CHEAPEST_ARC + GUIDED_LOCAL_SEARCH)
    # --------------------------------------------------------------------------
    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search_params.time_limit.FromSeconds(int(time_limit_sec))

    solution = routing.SolveWithParameters(search_params)
    runtime_sec = round(time.time() - t0, 3)

    if solution is None:
        logger.error("OR-Tools no encontró solución factible (status=%s).", routing.status())
        return _build_empty_plan(
            fleet_state=fleet_state,
            timestamp_objetivo=timestamp_objetivo,
            tau_mode=tau_mode,
            regimen=regimen,
            horizonte_prioritario=horizonte_prioritario,
            start_mode=start_mode,
            return_to_base=return_to_base,
            runtime_sec=runtime_sec,
            solver_status=f"NO_SOLUTION (code={routing.status()})",
        )

    # --------------------------------------------------------------------------
    # 4. EXTRACCIÓN DE RUTAS, KPIs Y ESTADO FINAL DE FLOTA
    # --------------------------------------------------------------------------
    routes: list[VehicleRoute] = []
    final_fleet_state: list[VehicleState] = []

    total_stops = 0
    total_bikes_moved = 0
    total_pickups = 0
    total_dropoffs = 0
    total_approach_km = 0.0
    total_route_km = 0.0
    total_return_km = 0.0
    active_vehicles = 0

    for v_idx, veh in enumerate(fleet_state):
        index = routing.Start(v_idx)
        next_index = solution.Value(routing.NextVar(index))

        stops: list[RouteStop] = []
        approach_sec = 0.0
        approach_m = 0.0
        route_sec_acc = 0.0
        route_m_acc = 0.0
        return_sec = 0.0
        return_m = 0.0

        current_load = veh.current_load
        prev_node = manager.IndexToNode(index)
        stop_order = 0
        last_station_row = None

        while not routing.IsEnd(next_index):
            curr_node = manager.IndexToNode(next_index)
            dist_m, travel_sec = _travel_metrics(prev_node, curr_node)
            row = candidates_df.iloc[curr_node]
            stop_order += 1

            if stop_order == 1:
                approach_sec = travel_sec
                approach_m = dist_m
                route_sec_acc = float(service_sec)
            else:
                route_m_acc += dist_m
                route_sec_acc += travel_sec + float(service_sec)

            delta = int(row["net_demand"])
            qty = abs(delta)
            current_load += delta
            action: Literal["PICKUP", "DROPOFF"] = "PICKUP" if delta > 0 else "DROPOFF"

            eta_ts = timestamp_objetivo + timedelta(seconds=approach_sec + route_sec_acc - service_sec)

            stops.append(
                RouteStop(
                    stop_order=stop_order,
                    station_id=int(row["station_id"]),
                    station_name=str(row["name"]),
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                    action=action,
                    bikes_quantity=qty,
                    bikes_delta=delta,
                    expected_van_load=current_load,
                    travel_time_from_prev_min=round(travel_sec / 60.0, 2),
                    distance_from_prev_km=round(dist_m / 1000.0, 3),
                    service_time_min=float(service_time_min),
                    cumulative_route_time_min=round(route_sec_acc / 60.0, 2),
                    eta=eta_ts.isoformat(),
                )
            )

            total_stops += 1
            total_bikes_moved += qty
            if action == "PICKUP":
                total_pickups += qty
            else:
                total_dropoffs += qty

            last_station_row = row
            prev_node = curr_node
            index = next_index
            next_index = solution.Value(routing.NextVar(index))

        # Tramo de regreso a base si return_to_base=True y la furgoneta tuvo paradas
        if stop_order > 0 and return_to_base:
            end_node = manager.IndexToNode(next_index)
            return_m, return_sec = _travel_metrics(prev_node, end_node)

        if stop_order > 0:
            active_vehicles += 1

        # Estado final de la furgoneta (preparado para encadenar futuros ciclos)
        if return_to_base or stop_order == 0:
            end_loc_type = "DEPOT" if return_to_base else veh.location_type
            end_sid = None if return_to_base else veh.station_id
            end_lat = DEPOT_LAT if return_to_base else veh.latitude
            end_lon = DEPOT_LON if return_to_base else veh.longitude
        else:
            end_loc_type = "STATION"
            end_sid = int(last_station_row["station_id"])
            end_lat = float(last_station_row["latitude"])
            end_lon = float(last_station_row["longitude"])

        approach_min = round(approach_sec / 60.0, 2)
        route_min = round(route_sec_acc / 60.0, 2)
        return_min = round(return_sec / 60.0, 2)
        approach_km = round(approach_m / 1000.0, 3)
        route_km = round(route_m_acc / 1000.0, 3)
        ret_km = round(return_m / 1000.0, 3)

        total_approach_km += approach_km
        total_route_km += route_km
        total_return_km += ret_km

        routes.append(
            VehicleRoute(
                vehicle_id=veh.vehicle_id,
                start_location_type=veh.location_type,
                start_station_id=veh.station_id,
                end_location_type=end_loc_type,
                end_station_id=end_sid,
                initial_load=veh.current_load,
                final_load=current_load,
                approach_time_min=approach_min,
                approach_distance_km=approach_km,
                route_duration_min=route_min,
                route_distance_km=route_km,
                return_time_min=return_min,
                return_distance_km=ret_km,
                total_shift_block_min=round(approach_min + route_min + return_min, 2),
                total_bikes_moved=sum(s.bikes_quantity for s in stops),
                stops=stops,
            )
        )

        final_fleet_state.append(
            VehicleState(
                vehicle_id=veh.vehicle_id,
                location_type=end_loc_type,
                station_id=end_sid,
                latitude=end_lat,
                longitude=end_lon,
                current_load=current_load,
            )
        )

    active_durations = [r.route_duration_min for r in routes if r.stops]
    active_approaches = [r.approach_time_min for r in routes if r.stops]

    kpis = RoutePlanKPIs(
        active_vehicles=active_vehicles,
        total_stops=total_stops,
        total_bikes_moved=total_bikes_moved,
        total_pickups=total_pickups,
        total_dropoffs=total_dropoffs,
        total_approach_distance_km=round(total_approach_km, 3),
        total_route_distance_km=round(total_route_km, 3),
        total_distance_km=round(total_approach_km + total_route_km + total_return_km, 3),
        max_route_duration_min=round(max(active_durations), 2) if active_durations else 0.0,
        avg_route_duration_min=round(sum(active_durations) / len(active_durations), 2) if active_durations else 0.0,
        avg_approach_time_min=round(sum(active_approaches) / len(active_approaches), 2) if active_approaches else 0.0,
        stations_candidates=n_candidates,
        stations_served=total_stops,
        stations_unserved=n_candidates - total_stops,
    )

    plan_id = f"route_{timestamp_objetivo.strftime('%Y%m%d_%H%M')}_{uuid.uuid4().hex[:6]}"
    return RoutePlan(
        plan_id=plan_id,
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        timestamp_objetivo=timestamp_objetivo.isoformat(),
        tau_mode=round(float(tau_mode), 4),
        regimen=regimen,
        horizonte_prioritario=horizonte_prioritario,
        start_mode=start_mode,
        return_to_base=return_to_base,
        depot_address=DEPOT_ADDRESS,
        solver_status="OPTIMAL_OR_FEASIBLE",
        solver_runtime_sec=runtime_sec,
        kpis=kpis,
        routes=routes,
        final_fleet_state=final_fleet_state,
    )


def _build_empty_plan(
    fleet_state: list[VehicleState],
    timestamp_objetivo: pd.Timestamp,
    tau_mode: float,
    regimen: Literal["REACTIVO", "HIBRIDO", "PREDICTIVO"],
    horizonte_prioritario: str,
    start_mode: Literal["depot", "fleet_state", "virtual"],
    return_to_base: bool,
    runtime_sec: float,
    solver_status: str = "NO_CANDIDATES",
) -> RoutePlan:
    """Genera un RoutePlan válido cuando no hay estaciones candidatas o no hay solución."""
    empty_routes = [
        VehicleRoute(
            vehicle_id=v.vehicle_id,
            start_location_type=v.location_type,
            start_station_id=v.station_id,
            end_location_type=v.location_type,
            end_station_id=v.station_id,
            initial_load=v.current_load,
            final_load=v.current_load,
            approach_time_min=0.0,
            approach_distance_km=0.0,
            route_duration_min=0.0,
            route_distance_km=0.0,
            return_time_min=0.0,
            return_distance_km=0.0,
            total_shift_block_min=0.0,
            total_bikes_moved=0,
            stops=[],
        )
        for v in fleet_state
    ]
    kpis = RoutePlanKPIs(
        active_vehicles=0,
        total_stops=0,
        total_bikes_moved=0,
        total_pickups=0,
        total_dropoffs=0,
        total_approach_distance_km=0.0,
        total_route_distance_km=0.0,
        total_distance_km=0.0,
        max_route_duration_min=0.0,
        avg_route_duration_min=0.0,
        avg_approach_time_min=0.0,
        stations_candidates=0,
        stations_served=0,
        stations_unserved=0,
    )
    return RoutePlan(
        plan_id=f"route_{timestamp_objetivo.strftime('%Y%m%d_%H%M')}_empty",
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        timestamp_objetivo=timestamp_objetivo.isoformat(),
        tau_mode=round(float(tau_mode), 4),
        regimen=regimen,
        horizonte_prioritario=horizonte_prioritario,
        start_mode=start_mode,
        return_to_base=return_to_base,
        depot_address=DEPOT_ADDRESS,
        solver_status=solver_status,
        solver_runtime_sec=round(runtime_sec, 3),
        kpis=kpis,
        routes=empty_routes,
        final_fleet_state=fleet_state,
    )