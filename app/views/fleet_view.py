"""Vista 2: Turnos continuos de 8 h, unidades en reserva y hojas de ruta por furgoneta."""

from __future__ import annotations

from typing import Optional

import pandas as pd
import plotly.express as px
import streamlit as st

from app.backend import get_shift_overview
from routing.config import NUM_VEHICLES, VEHICLE_CAPACITY
from routing.schemas import RoutePlan


def _format_location(loc_type: str, station_id: Optional[int]) -> str:
    if loc_type == "DEPOT":
        return "Base Cogullada"
    if loc_type == "STATION" and station_id is not None:
        return f"Estación #{station_id}"
    return loc_type


def render_fleet_view(plan: Optional[RoutePlan]) -> None:
    """Renderiza el estado de turnos de 8 h, furgonetas en reserva y hojas de ruta."""
    if plan is None:
        st.info("Ejecuta o carga un ciclo de despacho para consultar la flota y las hojas de ruta.")
        return

    shift_info = get_shift_overview(plan)
    van_labels = shift_info.get("van_labels", {})

    # 1. Bloque de calendario de turnos continuos de 8 horas
    st.subheader("Calendario de turnos continuos (8 h sin turnos partidos)")
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Tipo de día", shift_info["day_type"])
    s2.metric("Franja horaria", f"{shift_info['hour']:02d}:00 h")
    s3.metric(
        "Furgonetas activas",
        f"{len(shift_info['active_vehicle_ids'])} / {NUM_VEHICLES}",
        f"Programadas: {shift_info['active_vans_scheduled']}",
    )
    s4.metric("Furgonetas en reserva", f"{len(shift_info['standby_vehicle_ids'])}")

    if shift_info["active_shifts"]:
        st.caption(
            "**Turnos activos en esta franja:** " + " · ".join(shift_info["active_shifts"])
        )

    # Visibilización explícita de furgonetas fuera de turno (standby_vans)
    if shift_info["standby_vehicle_ids"]:
        standby_names = [van_labels.get(vid, vid) for vid in shift_info["standby_vehicle_ids"]]
        st.warning(
            f"**Unidades fuera de turno ({', '.join(standby_names)}):** "
            f"{shift_info['standby_label']}"
        )
    else:
        st.success("Flota completa desplegada en calle (6/6 furgonetas activas en hora punta).")

    st.divider()

    # 2. Tabla resumen y gráfico comparativo por furgoneta activa
    if not plan.routes:
        st.info("No hay furgonetas con rutas asignadas en este plan.")
        return

    summary_rows = []
    for r in plan.routes:
        raw_label = van_labels.get(r.vehicle_id, r.vehicle_id)
        operator_name = raw_label.split(" · ", 1)[1] if " · " in raw_label else "Sin asignar"
        summary_rows.append(
            {
                "Furgoneta": r.vehicle_id,
                "Operario": operator_name,
                "Origen": _format_location(r.start_location_type, r.start_station_id),
                "Destino final": _format_location(r.end_location_type, r.end_station_id),
                "Paradas": len(r.stops),
                "Bicis movidas": r.total_bikes_moved,
                "Carga (ini → fin)": f"{r.initial_load} → {r.final_load} / {VEHICLE_CAPACITY}",
                "Aprox. (min)": round(r.approach_time_min, 1),
                "Ruta (min)": round(r.route_duration_min, 1),
                "Bloque total (min)": round(r.total_shift_block_min, 1),
                "Distancia (km)": round(r.approach_distance_km + r.route_distance_km + r.return_distance_km, 2),
            }
        )
    df_summary = pd.DataFrame(summary_rows)

    st.markdown("### Resumen operativo por furgoneta activa")
    st.dataframe(df_summary, use_container_width=True, hide_index=True)

    # Gráfico Plotly de desglose de tiempos por furgoneta (aproximación vs. ruta operativa)
    fig_time = px.bar(
        df_summary,
        x="Furgoneta",
        y=["Aprox. (min)", "Ruta (min)"],
        barmode="stack",
        title="Desglose temporal por furgoneta (Aproximación vs. Ruta operativa)",
        labels={"value": "Minutos", "variable": "Tramo"},
        color_discrete_map={"Aprox. (min)": "#9CA3AF", "Ruta (min)": "#D62728"},
    )
    fig_time.add_hline(
        y=90,
        line_dash="dash",
        line_color="#1F2937",
        annotation_text="Techo ruta operativa (90 min)",
        annotation_position="top right",
    )
    fig_time.update_layout(height=340, margin=dict(l=20, r=20, t=45, b=20))
    st.plotly_chart(fig_time, use_container_width=True)

    st.divider()

    # 3. Hojas de ruta detalladas por furgoneta
    st.markdown("### Hojas de ruta detalladas")
    van_options = [r.vehicle_id for r in plan.routes]
    selected_van = st.selectbox(
        "Seleccionar furgoneta",
        options=van_options,
        format_func=lambda vid: van_labels.get(vid, vid),
    )

    route = next(r for r in plan.routes if r.vehicle_id == selected_van)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Origen → Fin", f"{_format_location(route.start_location_type, route.start_station_id)}")
    m2.metric("Carga inicial → final", f"{route.initial_load} → {route.final_load} bicis")
    m3.metric("Ruta operativa", f"{route.route_duration_min:.1f} min", f"Aprox: {route.approach_time_min:.1f} min")
    m4.metric("Bicis movidas", f"{route.total_bikes_moved}", f"{len(route.stops)} paradas")

    if not route.stops:
        st.info(f"{route.vehicle_id} no tiene paradas asignadas en este ciclo.")
        return

    stops_rows = []
    for s in route.stops:
        eta_short = s.eta[11:16] if s.eta and len(s.eta) >= 16 else (s.eta or "-")
        stops_rows.append(
            {
                "#": s.stop_order,
                "ID Est.": s.station_id,
                "Estación": s.station_name,
                "Acción": "RECOGIDA (+)" if s.action == "PICKUP" else "ENTREGA (-)",
                "Bicis": s.bikes_quantity,
                "Δ Carga": f"{s.bikes_delta:+d}",
                "Carga tras parada": f"{s.expected_van_load}/{VEHICLE_CAPACITY}",
                "Conducción (min)": round(s.travel_time_from_prev_min, 1),
                "Dist. (km)": round(s.distance_from_prev_km, 2),
                "Acum. ruta (min)": round(s.cumulative_route_time_min, 1),
                "ETA": eta_short,
            }
        )
    df_stops = pd.DataFrame(stops_rows)
    st.dataframe(df_stops, use_container_width=True, hide_index=True)

    # Perfil de carga a lo largo de las paradas (verificación visual 0 <= L <= 22)
    load_points = [{"Paso": "Inicio", "Carga": route.initial_load}] + [
        {"Paso": f"#{s.stop_order} ({s.action[0]})", "Carga": s.expected_van_load}
        for s in route.stops
    ]
    fig_load = px.line(
        pd.DataFrame(load_points),
        x="Paso",
        y="Carga",
        markers=True,
        title=f"Evolución de carga en tránsito · {route.vehicle_id} (capacidad máx. {VEHICLE_CAPACITY})",
    )
    fig_load.update_yaxes(range=[0, VEHICLE_CAPACITY + 2])
    fig_load.add_hline(y=VEHICLE_CAPACITY, line_dash="dot", line_color="#D62728")
    fig_load.update_layout(height=280, margin=dict(l=20, r=20, t=40, b=20))
    st.plotly_chart(fig_load, use_container_width=True)

    # Descarga de la hoja de ruta en CSV
    csv_bytes = df_stops.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=f"Descargar hoja de ruta {route.vehicle_id} (.csv)",
        data=csv_bytes,
        file_name=f"{plan.plan_id}_{route.vehicle_id}.csv",
        mime="text/csv",
    )