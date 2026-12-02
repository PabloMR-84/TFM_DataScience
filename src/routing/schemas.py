"""Contratos de datos Pydantic para el motor de optimización de rutas."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from routing.config import VEHICLE_CAPACITY


class VehicleState(BaseModel):
    """Estado de posición y carga de una furgoneta al inicio o fin de un ciclo."""

    vehicle_id: str = Field(..., description="Identificador de la furgoneta (ej. VAN_01).")
    location_type: Literal["DEPOT", "STATION", "VIRTUAL"] = Field(
        ...,
        description="Tipo de ubicación actual de la furgoneta.",
    )
    station_id: Optional[int] = Field(
        default=None,
        description="ID de estación Bizi si location_type == 'STATION'.",
    )
    latitude: Optional[float] = Field(default=None, description="Latitud de la ubicación.")
    longitude: Optional[float] = Field(default=None, description="Longitud de la ubicación.")
    current_load: int = Field(
        ...,
        ge=0,
        le=VEHICLE_CAPACITY,
        description="Número de bicicletas cargadas actualmente en la furgoneta.",
    )


class RouteStop(BaseModel):
    """Parada ordenada dentro de la hoja de ruta de una furgoneta."""

    stop_order: int = Field(..., ge=1, description="Orden secuencial de la parada (1..N).")
    station_id: int = Field(..., description="ID de la estación Bizi.")
    station_name: str = Field(..., description="Nombre descriptivo de la estación.")
    latitude: float
    longitude: float
    action: Literal["PICKUP", "DROPOFF"] = Field(
        ...,
        description="PICKUP (retirar bicis de la estación) o DROPOFF (reponer bicis).",
    )
    bikes_quantity: int = Field(..., gt=0, description="Cantidad absoluta de bicicletas a mover.")
    bikes_delta: int = Field(
        ...,
        description="Cambio neto en la carga de la furgoneta (+PICKUP / -DROPOFF).",
    )
    expected_van_load: int = Field(
        ...,
        ge=0,
        le=VEHICLE_CAPACITY,
        description="Carga esperada en la furgoneta tras completar la parada.",
    )
    travel_time_from_prev_min: float = Field(
        ...,
        ge=0.0,
        description="Tiempo real de conducción desde el punto anterior (min).",
    )
    distance_from_prev_km: float = Field(
        ...,
        ge=0.0,
        description="Distancia real por carretera desde el punto anterior (km).",
    )
    service_time_min: float = Field(..., ge=0.0, description="Tiempo de maniobra y carga/descarga (min).")
    cumulative_route_time_min: float = Field(
        ...,
        ge=0.0,
        description="Tiempo acumulado de ruta operativa desde la llegada a la parada #1 (min).",
    )
    eta: Optional[str] = Field(default=None, description="Hora estimada de llegada (ISO 8601).")


class VehicleRoute(BaseModel):
    """Hoja de ruta completa para una furgoneta en un ciclo operativo."""

    vehicle_id: str
    start_location_type: Literal["DEPOT", "STATION", "VIRTUAL"]
    start_station_id: Optional[int] = None
    end_location_type: Literal["DEPOT", "STATION", "VIRTUAL"]
    end_station_id: Optional[int] = None
    initial_load: int = Field(..., ge=0, le=VEHICLE_CAPACITY)
    final_load: int = Field(..., ge=0, le=VEHICLE_CAPACITY)
    approach_time_min: float = Field(
        ...,
        ge=0.0,
        description="Tiempo de aproximación desde el origen hasta la parada #1 (fuera del techo de 90 min).",
    )
    approach_distance_km: float = Field(..., ge=0.0)
    route_duration_min: float = Field(
        ...,
        ge=0.0,
        description="Duración operativa efectiva entre la parada #1 y la última parada (<= 90 min).",
    )
    route_distance_km: float = Field(..., ge=0.0)
    return_time_min: float = Field(default=0.0, ge=0.0)
    return_distance_km: float = Field(default=0.0, ge=0.0)
    total_shift_block_min: float = Field(
        ...,
        ge=0.0,
        description="Tiempo total del bloque (aproximación + ruta + regreso).",
    )
    total_bikes_moved: int = Field(..., ge=0)
    stops: list[RouteStop] = Field(default_factory=list)


class RoutePlanKPIs(BaseModel):
    """Indicadores agregados del plan de rutas generado."""

    active_vehicles: int = Field(..., ge=0)
    total_stops: int = Field(..., ge=0)
    total_bikes_moved: int = Field(..., ge=0)
    total_pickups: int = Field(..., ge=0)
    total_dropoffs: int = Field(..., ge=0)
    total_approach_distance_km: float = Field(..., ge=0.0)
    total_route_distance_km: float = Field(..., ge=0.0)
    total_distance_km: float = Field(..., ge=0.0)
    max_route_duration_min: float = Field(..., ge=0.0)
    avg_route_duration_min: float = Field(..., ge=0.0)
    avg_approach_time_min: float = Field(..., ge=0.0)
    stations_candidates: int = Field(..., ge=0)
    stations_served: int = Field(..., ge=0)
    stations_unserved: int = Field(..., ge=0)


class RoutePlan(BaseModel):
    """Artefacto principal exportado por el motor prescriptivo para producto y orquestador."""

    plan_id: str
    generated_at_utc: str
    timestamp_objetivo: str
    tau_mode: float = Field(..., ge=0.0, le=1.0)
    regimen: Literal["REACTIVO", "HIBRIDO", "PREDICTIVO"]
    horizonte_prioritario: str
    start_mode: Literal["depot", "fleet_state", "virtual"]
    return_to_base: bool
    depot_address: str
    solver_status: str
    solver_runtime_sec: float = Field(..., ge=0.0)
    kpis: RoutePlanKPIs
    routes: list[VehicleRoute]
    final_fleet_state: list[VehicleState]