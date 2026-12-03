"""Paquete prescriptivo de optimización de rutas CVRPPD para SmartRebalance ZGZ."""

from routing.cli import run_single_cycle
from routing.demand import build_station_demands, load_saturation_thresholds
from routing.network import RoadNetwork, load_road_network
from routing.schemas import RoutePlan, RoutePlanKPIs, RouteStop, VehicleRoute, VehicleState
from routing.solver import build_default_depot_fleet_state, build_virtual_fleet_state, solve_cvrppd
from routing.shifts import SHIFT_SCHEDULES, resolve_shift_fleet_plan, split_fleet_by_shift

__all__ = [
    "RoadNetwork",
    "RoutePlan",
    "RoutePlanKPIs",
    "RouteStop",
    "VehicleRoute",
    "VehicleState",
    "build_default_depot_fleet_state",
    "build_station_demands",
    "build_virtual_fleet_state",
    "load_road_network",
    "load_saturation_thresholds",
    "run_single_cycle",
    "solve_cvrppd",
]