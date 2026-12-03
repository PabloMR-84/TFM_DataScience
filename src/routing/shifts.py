"""Planificación de turnos continuos de 8 horas (sin turnos partidos) para SmartRebalance ZGZ."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import pandas as pd

from routing.config import INITIAL_LOAD, NUM_VEHICLES
from routing.schemas import VehicleState
from routing.solver import build_default_depot_fleet_state


@dataclass(frozen=True)
class ContinuousShift:
    """Bloque continuo de 8 horas para un grupo de furgonetas."""

    name: str
    start_hour: int  # 0..23 inclusive
    end_hour: int    # 0..23 exclusive (si end_hour <= start_hour, cruza medianoche)
    vans: int

    def is_active_at(self, hour: int) -> bool:
        if self.start_hour < self.end_hour:
            return self.start_hour <= hour < self.end_hour
        return hour >= self.start_hour or hour < self.end_hour

    @property
    def label(self) -> str:
        return f"{self.name} ({self.start_hour:02d}:00-{self.end_hour:02d}:00, {self.vans} vans)"


# Matriz de turnos continuos de 8h calibrada con el perfil real de 33 días en Zaragoza
SHIFT_SCHEDULES: dict[Literal["WEEKDAY", "WEEKEND"], list[ContinuousShift]] = {
    # Laborables: 13 turnos continuos (104 h-furgoneta, -27.8% vs. 6 vans fijas 24h)
    # Cobertura resultante: 3 (22-06h) -> 4 (06-07h) -> 6 (07-15h) -> 4 (15-22h)
    "WEEKDAY": [
        ContinuousShift(name="Noche", start_hour=22, end_hour=6, vans=3),
        ContinuousShift(name="Mañana Base", start_hour=6, end_hour=14, vans=4),
        ContinuousShift(name="Refuerzo Mañana", start_hour=7, end_hour=15, vans=2),
        ContinuousShift(name="Tarde", start_hour=14, end_hour=22, vans=4),
    ],
    # Fin de semana y festivos: 10 turnos continuos (80 h-furgoneta, -44.4% vs. 6 vans fijas 24h)
    # Cobertura resultante: 2 (00-08h) -> 3 (08-13h) -> 5 (13-21h) -> 3 (21-00h)
    "WEEKEND": [
        ContinuousShift(name="Noche", start_hour=0, end_hour=8, vans=2),
        ContinuousShift(name="Mañana", start_hour=8, end_hour=16, vans=3),
        ContinuousShift(name="Refuerzo Ocio", start_hour=13, end_hour=21, vans=2),
        ContinuousShift(name="Tarde-Noche", start_hour=16, end_hour=0, vans=3),
    ],
}


def resolve_shift_fleet_plan(
    ts: pd.Timestamp,
    day_type_effective: Optional[str] = None,
    max_fleet: int = NUM_VEHICLES,
) -> dict:
    """Devuelve el número de furgonetas activas y en reserva según el horario continuo de 8h."""
    if day_type_effective in ("WEEKDAY", "WEEKEND"):
        day_type: Literal["WEEKDAY", "WEEKEND"] = day_type_effective
    else:
        day_type = "WEEKEND" if ts.dayofweek >= 5 else "WEEKDAY"

    hour = int(ts.hour)
    active_shifts = [s for s in SHIFT_SCHEDULES[day_type] if s.is_active_at(hour)]
    active_vans = min(sum(s.vans for s in active_shifts), max_fleet)
    standby_vans = max(max_fleet - active_vans, 0)

    return {
        "day_type": day_type,
        "hour": hour,
        "active_vans": active_vans,
        "standby_vans": standby_vans,
        "active_shifts": [s.label for s in active_shifts],
    }


def split_fleet_by_shift(
    fleet_state: list[VehicleState],
    active_vans: int,
) -> tuple[list[VehicleState], list[VehicleState]]:
    """Divide la flota en vehículos activos en turno y vehículos en reserva/taller.

    Si el fleet_state cargado tiene menos vehículos que active_vans (por ejemplo,
    al pasar de un turno de 3 vans a uno de 6 vans), completa las entrantes
    saliendo desde Cogullada con carga inicial estándar.
    """
    full_roster = list(fleet_state)
    if len(full_roster) < NUM_VEHICLES:
        existing_ids = {v.vehicle_id for v in full_roster}
        default_depot = build_default_depot_fleet_state(
            num_vehicles=NUM_VEHICLES,
            initial_load=INITIAL_LOAD,
        )
        for v in default_depot:
            if v.vehicle_id not in existing_ids:
                full_roster.append(v)

    active_fleet = full_roster[:active_vans]
    standby_fleet = full_roster[active_vans:]
    return active_fleet, standby_fleet