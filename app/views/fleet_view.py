"""Vista 2: Turnos continuos de 8 h, unidades en reserva y hojas de ruta por unidad."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import pandas as pd
import plotly.express as px
import streamlit as st

from app.backend import format_unit_name, get_shift_overview
from routing.config import NUM_VEHICLES, VEHICLE_CAPACITY
from routing.export import VAN_COLORS
from routing.schemas import RoutePlan


def _format_location(loc_type: str, station_id: Optional[int], short: bool = False) -> str:
    if loc_type == "DEPOT":
        return "Base" if short else "Base Cogullada"
    if loc_type == "STATION" and station_id is not None:
        return f"Est. #{station_id}" if short else f"Estación #{station_id}"
    return loc_type


def _render_kpi_card(
    label: str,
    value: str,
    pill: str,
    pill_bg: str = "rgba(13, 148, 136, 0.12)",
    pill_fg: str = "#0F766E",
    pill_title: str = "",
) -> None:
    title_attr = f' title="{pill_title}"' if pill_title else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-card-label">{label}</div>
            <div class="kpi-card-value">{value}</div>
            <div class="kpi-card-pill-wrap">
                <span class="kpi-card-pill"{title_attr} style="background-color: {pill_bg}; color: {pill_fg};">
                    {pill}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _style_fleet_summary(df_summary: pd.DataFrame):
    """Aplica jerarquía tipográfica y matices discretos al resumen operativo por unidad."""

    def _style_row(row: pd.Series) -> list[str]:
        is_reserve = "En reserva" in str(row.get("Operario", ""))
        styles: list[str] = []
        for col in row.index:
            val = str(row[col])
            if is_reserve:
                if col == "Unidad":
                    styles.append(
                        "background-color: rgba(180, 83, 9, 0.08); color: #B45309; font-weight: 600;"
                    )
                elif col == "Operario":
                    styles.append(
                        "background-color: rgba(180, 83, 9, 0.08); color: #B45309; font-weight: 500;"
                    )
                elif val == "—":
                    styles.append("background-color: rgba(180, 83, 9, 0.05); color: #9CA3AF;")
                else:
                    styles.append("background-color: rgba(180, 83, 9, 0.08); opacity: 0.85;")
            else:
                if col == "Unidad":
                    styles.append("font-weight: 600;")
                elif col == "Bicis":
                    styles.append("color: #0F766E; font-weight: 600;")
                elif col == "Total (m)":
                    styles.append("font-weight: 600;")
                elif col in ("Traslado (m)", "Ruta (m)", "Carga"):
                    styles.append("opacity: 0.80;")
                else:
                    styles.append("")
        return styles

    return df_summary.style.apply(_style_row, axis=1)


def render_fleet_view(plan: Optional[RoutePlan]) -> None:
    """Renderiza el estado de turnos de 8 h, unidades en reserva y hojas de ruta."""
    if plan is None:
        st.info("Ejecuta o carga un ciclo de despacho para consultar la flota y las hojas de ruta.")
        return

    shift_info = get_shift_overview(plan)
    van_labels = shift_info.get("van_labels", {})

    # 1. Bloque superior: estado de la flota y turnos activos
    st.subheader("Estado de la flota y turnos activos")

    weekdays_es = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    try:
        dt_obj = datetime.fromisoformat(plan.timestamp_objetivo)
        fecha_pill = f"{weekdays_es[dt_obj.weekday()]} · {dt_obj.strftime('%d-%m-%Y')}"
    except ValueError:
        parts = plan.timestamp_objetivo[:10].split("-")
        fecha_pill = (
            f"{parts[2]}-{parts[1]}-{parts[0]}"
            if len(parts) == 3
            else plan.timestamp_objetivo[:10]
        )

    is_holiday = bool(shift_info.get("is_holiday", False))
    day_type_raw = shift_info["day_type"]
    if is_holiday:
        day_label = "Festivo"
    elif day_type_raw == "WEEKEND":
        day_label = "Fin de semana"
    else:
        day_label = "Laborable"
    day_pill = fecha_pill

    active_count = len(shift_info["active_vehicle_ids"])
    scheduled_count = int(shift_info["active_vans_scheduled"])
    standby_ids = shift_info["standby_vehicle_ids"]
    standby_count = len(standby_ids)

    shifts_es = [
        s.replace(" vans)", " furgonetas)").replace(" van)", " furgoneta)")
        for s in shift_info["active_shifts"]
    ]
    shifts_short = " · ".join(s.split(" (")[0] for s in shifts_es) if shifts_es else "Sin turno"

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        _render_kpi_card("Tipo de día", day_label, day_pill)
    with s2:
        _render_kpi_card("Franja horaria", f"{shift_info['hour']:02d}:00 h", shifts_short)
    with s3:
        _render_kpi_card(
            "Unidades activas",
            f"{active_count} / {NUM_VEHICLES}",
            f"Programadas: {scheduled_count}",
        )
    with s4:
        if standby_count > 0:
            standby_codes = ", ".join(
                f"U{vid.replace('VAN_', '', 1)}" if vid.startswith("VAN_") else vid
                for vid in standby_ids
            )
            standby_full = ", ".join(format_unit_name(vid) for vid in standby_ids)
            _render_kpi_card(
                "Unidades en reserva",
                f"{standby_count}",
                f"Base: {standby_codes}",
                pill_bg="rgba(180, 83, 9, 0.12)",
                pill_fg="#B45309",
                pill_title=f"{standby_full} · En base",
            )
        else:
            _render_kpi_card("Unidades en reserva", "0", "Flota completa en calle")

    if shifts_es:
        st.markdown("<div style='height:0.45rem;'></div>", unsafe_allow_html=True)
        st.caption("**Turnos continuos de 8 h activos:** " + " · ".join(shifts_es))

    st.markdown(
        '<hr style="margin: 0.75rem 0 1rem 0; border: none; border-top: 1px solid rgba(156,163,175,0.3);" />',
        unsafe_allow_html=True,
    )

    # 2. Tabla resumen compacta (activas + unidades en reserva) y gráfico
    if not plan.routes:
        st.info("No hay unidades con rutas asignadas en este plan.")
        return

    summary_rows = []
    chart_rows = []
    for r in plan.routes:
        raw_label = van_labels.get(r.vehicle_id, r.vehicle_id)
        operator_name = raw_label.split(" · ", 1)[1] if " · " in raw_label else "Sin asignar"
        unit_name = format_unit_name(r.vehicle_id)
        origen = _format_location(r.start_location_type, r.start_station_id, short=True)
        destino = _format_location(r.end_location_type, r.end_station_id, short=True)
        dist_km = round(r.approach_distance_km + r.route_distance_km + r.return_distance_km, 1)

        summary_rows.append(
            {
                "Unidad": unit_name,
                "Operario": operator_name,
                "Recorrido": f"{origen} → {destino}",
                "Paradas": str(len(r.stops)),
                "Bicis": str(r.total_bikes_moved),
                "Carga": f"{r.initial_load} → {r.final_load}/{VEHICLE_CAPACITY}",
                "Traslado (m)": f"{r.approach_time_min:.1f}",
                "Ruta (m)": f"{r.route_duration_min:.1f}",
                "Total (m)": f"{r.total_shift_block_min:.1f}",
                "Dist. (km)": f"{dist_km:.1f}",
            }
        )
        chart_rows.append(
            {
                "Unidad": unit_name,
                "Traslado (min)": round(r.approach_time_min, 1),
                "Ruta (min)": round(r.route_duration_min, 1),
            }
        )

    # Añadir las unidades en reserva al final de la tabla para visión completa de las 6 unidades
    for vid in standby_ids:
        summary_rows.append(
            {
                "Unidad": format_unit_name(vid),
                "Operario": "En reserva (Base)",
                "Recorrido": "Base Cogullada",
                "Paradas": "—",
                "Bicis": "—",
                "Carga": "—",
                "Traslado (m)": "—",
                "Ruta (m)": "—",
                "Total (m)": "—",
                "Dist. (km)": "—",
            }
        )

    st.markdown("### Resumen operativo por unidad")
    df_fleet_summary = pd.DataFrame(summary_rows)
    st.dataframe(_style_fleet_summary(df_fleet_summary), use_container_width=True, hide_index=True)

    # Gráfico Plotly de desglose de tiempos solo para unidades activas
    fig_time = px.bar(
        pd.DataFrame(chart_rows),
        x="Unidad",
        y=["Traslado (min)", "Ruta (min)"],
        barmode="stack",
        title="Desglose temporal por unidad activa (Traslado inicial vs. Ruta operativa)",
        labels={"value": "Minutos", "variable": "Tramo"},
        color_discrete_map={"Traslado (min)": "#9CA3AF", "Ruta (min)": "#D62728"},
    )
    is_dark = st.session_state.get("ui_theme") == "dark"
    chart_font_color = "#E2E8F0" if is_dark else "#1F2937"
    chart_grid_color = "rgba(148, 163, 184, 0.16)" if is_dark else "rgba(156, 163, 175, 0.22)"

    fig_time.add_hline(
        y=90,
        line_dash="dash",
        line_color="#94A3B8" if is_dark else "#1F2937",
        annotation_text="Límite ruta operativa (90 min)",
        annotation_position="top right",
        annotation_font_color=chart_font_color,
    )
    fig_time.update_layout(
        height=330,
        margin=dict(l=20, r=20, t=45, b=20),
        paper_bgcolor="#111B20" if is_dark else "rgba(0,0,0,0)",
        plot_bgcolor="#111B20" if is_dark else "rgba(0,0,0,0)",
        font=dict(color=chart_font_color),
        title=dict(font=dict(color=chart_font_color)),
        legend=dict(font=dict(color=chart_font_color)),
        xaxis=dict(gridcolor=chart_grid_color, tickfont=dict(color=chart_font_color), title_font=dict(color=chart_font_color)),
        yaxis=dict(gridcolor=chart_grid_color, tickfont=dict(color=chart_font_color), title_font=dict(color=chart_font_color)),
    )
    st.plotly_chart(fig_time, use_container_width=True, theme=None)

    st.markdown(
        '<hr style="margin: 0.75rem 0 1rem 0; border: none; border-top: 1px solid rgba(156,163,175,0.3);" />',
        unsafe_allow_html=True,
    )

    # 3. Hojas de ruta detalladas por unidad
    st.markdown("### Hojas de ruta detalladas")
    van_options = [r.vehicle_id for r in plan.routes]

    sel_col, dl_col = st.columns([2.4, 1], vertical_alignment="bottom")
    with sel_col:
        selected_van = st.selectbox(
            "Seleccionar unidad",
            options=van_options,
            format_func=lambda vid: format_unit_name(van_labels.get(vid, vid)),
        )

    route_idx = van_options.index(selected_van)
    van_color = VAN_COLORS[route_idx % len(VAN_COLORS)]
    route = next(r for r in plan.routes if r.vehicle_id == selected_van)
    unit_display = format_unit_name(route.vehicle_id)

    # Preparar filas de paradas (para CSV y tabla HTML)
    stops_rows = []
    for s in route.stops:
        eta_short = s.eta[11:16] if s.eta and len(s.eta) >= 16 else (s.eta or "-")
        stops_rows.append(
            {
                "Parada": s.stop_order,
                "Estación": f"{s.station_name} (#{s.station_id})",
                "Acción": "Recogida" if s.action == "PICKUP" else "Entrega",
                "Bicis": s.bikes_quantity,
                "Carga tras parada": f"{s.expected_van_load}/{VEHICLE_CAPACITY}",
                "Conducción (min)": f"{s.travel_time_from_prev_min:.1f}",
                "Dist. (km)": f"{s.distance_from_prev_km:.2f}",
                "Acum. (min)": f"{s.cumulative_route_time_min:.1f}",
                "Hora llegada": eta_short,
            }
        )

    with dl_col:
        if stops_rows:
            csv_bytes = pd.DataFrame(stops_rows).to_csv(index=False).encode("utf-8")
            st.download_button(
                label=f"📥 Descargar {unit_display} (.csv)",
                data=csv_bytes,
                file_name=f"{plan.plan_id}_{route.vehicle_id}.csv",
                mime="text/csv",
                use_container_width=True,
            )

    # 4 tarjetas KPI unificadas sin recortes ni flechas grises
    orig_code = (
        "Base"
        if route.start_location_type == "DEPOT"
        else f"#{route.start_station_id}" if route.start_station_id is not None else route.start_location_type
    )
    dest_code = (
        "Base"
        if route.end_location_type == "DEPOT"
        else f"#{route.end_station_id}" if route.end_station_id is not None else route.end_location_type
    )
    total_pickups = sum(s.bikes_quantity for s in route.stops if s.action == "PICKUP")
    total_dropoffs = sum(s.bikes_quantity for s in route.stops if s.action == "DROPOFF")
    bikes_value_html = (
        f'<span style="color: #16A34A; font-weight: 500;">↑{total_pickups}</span>'
        f'<span style="opacity: 0.45; font-weight: 300;"> / </span>'
        f'<span style="color: #2563EB; font-weight: 500;">↓{total_dropoffs}</span>'
    )

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        _render_kpi_card("Recorrido", f"{orig_code} → {dest_code}", "Inicio → Fin")
    with m2:
        _render_kpi_card(
            "Carga (ini → fin)",
            f"{route.initial_load} → {route.final_load} / {VEHICLE_CAPACITY}",
            f"Capacidad máx. {VEHICLE_CAPACITY} bicis",
        )
    with m3:
        _render_kpi_card(
            "Ruta operativa",
            f"{route.route_duration_min:.1f} min",
            f"Traslado: {route.approach_time_min:.1f} min",
        )
    with m4:
        _render_kpi_card(
            "Bicis movidas",
            bikes_value_html,
            f"{route.total_bikes_moved} bicis · {len(route.stops)} paradas",
        )

    if not stops_rows:
        st.info(f"{unit_display} no tiene paradas asignadas en este ciclo.")
        return

    # Tabla HTML limpia (sin scroll vertical, decimales homogéneos y píldoras en Acción)
    origin_label = _format_location(
        route.start_location_type, route.start_station_id, short=False
    )
    origin_badge = (
        '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
        'font-size:0.8rem; font-weight:600; background:rgba(156,163,175,0.18); color:#6B7280;">'
        'Salida</span>'
    )
    origin_row = {
        "Parada": "0",
        "Estación": origin_label,
        "Acción": origin_badge,
        "Bicis": "—",
        "Carga tras parada": f"{route.initial_load}/{VEHICLE_CAPACITY}",
        "Conducción (min)": "—",
        "Dist. (km)": "—",
        "Acum. (min)": "—",
        "Hora llegada": "—",
    }

    headers_html = "".join(
        f'<th style="text-align:left; padding:10px 12px; font-size:0.84rem; '
        f'border-bottom:1px solid rgba(156,163,175,0.35); opacity:0.8;">{col}</th>'
        for col in stops_rows[0].keys()
    )
    body_rows = [
        '<tr style="background:rgba(156,163,175,0.05); opacity:0.75;">'
        + "".join(
            f'<td style="padding:9px 12px; font-size:0.88rem; '
            f'border-bottom:1px solid rgba(156,163,175,0.2);">{val}</td>'
            for val in origin_row.values()
        )
        + "</tr>"
    ]
    for row in stops_rows:
        cells = []
        for col, val in row.items():
            if col == "Acción":
                if val == "Recogida":
                    badge = (
                        '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                        'font-size:0.8rem; font-weight:600; background:rgba(22,163,74,0.14); color:#16A34A;">'
                        'Recogida</span>'
                    )
                else:
                    badge = (
                        '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                        'font-size:0.8rem; font-weight:600; background:rgba(37,99,235,0.14); color:#2563EB;">'
                        'Entrega</span>'
                    )
                cells.append(
                    f'<td style="padding:9px 12px; font-size:0.88rem; '
                    f'border-bottom:1px solid rgba(156,163,175,0.2);">{badge}</td>'
                )
            else:
                cells.append(
                    f'<td style="padding:9px 12px; font-size:0.88rem; '
                    f'border-bottom:1px solid rgba(156,163,175,0.2);">{val}</td>'
                )
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    st.markdown(
        f"""
        <div style="overflow-x:auto; border:1px solid rgba(156,163,175,0.3); border-radius:10px; margin-top:0.5rem;">
            <table style="width:100%; border-collapse:collapse;">
                <thead><tr>{headers_html}</tr></thead>
                <tbody>{"".join(body_rows)}</tbody>
            </table>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Perfil de carga con el color de la unidad en el mapa, etiquetas y hover con estación
    load_points = [
        {
            "Paso": "Inicio",
            "Carga": route.initial_load,
            "Estación": _format_location(route.start_location_type, route.start_station_id),
        }
    ] + [
        {
            "Paso": f"P{s.stop_order} ({'Rec' if s.action == 'PICKUP' else 'Ent'})",
            "Carga": s.expected_van_load,
            "Estación": f"{s.station_name} (#{s.station_id})",
        }
        for s in route.stops
    ]
    df_load = pd.DataFrame(load_points)
    fig_load = px.line(
        df_load,
        x="Paso",
        y="Carga",
        text="Carga",
        custom_data=["Estación"],
        markers=True,
        title=f"Evolución de carga en tránsito · {unit_display} (capacidad máx. {VEHICLE_CAPACITY})",
    )
    fig_load.update_traces(
        line=dict(color=van_color, width=3),
        marker=dict(size=8, color=van_color),
        textposition="top center",
        hovertemplate=(
            "<b>%{x}</b><br>"
            "Estación: %{customdata[0]}<br>"
            f"Carga: %{{y}} / {VEHICLE_CAPACITY} bicis<extra></extra>"
        ),
    )
    fig_load.update_yaxes(range=[0, VEHICLE_CAPACITY + 4])
    fig_load.add_hline(
        y=VEHICLE_CAPACITY,
        line_dash="dot",
        line_color="#F87171" if is_dark else "#D62728",
        annotation_text=f"Capacidad máx. ({VEHICLE_CAPACITY})",
        annotation_position="top right",
        annotation_font_color=chart_font_color,
    )
    fig_load.update_layout(
        height=300,
        margin=dict(l=20, r=20, t=45, b=20),
        paper_bgcolor="#111B20" if is_dark else "rgba(0,0,0,0)",
        plot_bgcolor="#111B20" if is_dark else "rgba(0,0,0,0)",
        font=dict(color=chart_font_color),
        title=dict(font=dict(color=chart_font_color)),
        xaxis=dict(gridcolor=chart_grid_color, tickfont=dict(color=chart_font_color), title_font=dict(color=chart_font_color)),
        yaxis=dict(gridcolor=chart_grid_color, tickfont=dict(color=chart_font_color), title_font=dict(color=chart_font_color)),
    )
    st.plotly_chart(fig_load, use_container_width=True, theme=None)