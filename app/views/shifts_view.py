"""Vista de cuadrante y turnos semanales para los operarios de SmartRebalance ZGZ."""
from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from app.backend import load_weekly_roster_data

DAY_ORDER = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
DAY_LABELS = {
    "MON": "Lun",
    "TUE": "Mar",
    "WED": "Mié",
    "THU": "Jue",
    "FRI": "Vie",
    "SAT": "Sáb",
    "SUN": "Dom",
}


def _find_assigned_van(
    operator_name: str,
    day_cfg: dict[str, dict[str, str]],
) -> str:
    """Devuelve 'VAN_01 (Turno)' si el operario tiene vehículo asignado en ese bloque."""
    assignments: list[str] = []
    for shift_name, van_map in day_cfg.items():
        if not isinstance(van_map, dict):
            continue
        for vid, name in van_map.items():
            if str(name).strip().lower() == operator_name.strip().lower():
                assignments.append(f"{vid} ({shift_name})")
    return ", ".join(assignments) if assignments else "—"


def render_shifts_view(current_operator: Optional[str] = None) -> None:
    """Renderiza el cuadrante semanal del operario autenticado y de toda la plantilla."""
    data = load_weekly_roster_data()
    roster: dict[str, dict] = data.get("WEEKLY_ROSTER_40H", {})
    weekday_cfg: dict[str, dict[str, str]] = data.get("WEEKDAY", {})
    weekend_cfg: dict[str, dict[str, str]] = data.get("WEEKEND", {})

    if not roster:
        st.warning("No hay datos de cuadrante disponibles en `data/fleet/fleet_operators.json`.")
        return

    # 1. Tarjeta destacada con el turno del operario conectado
    if current_operator and current_operator in roster:
        my_info = roster[current_operator]
        my_days = my_info.get("days", [])
        my_shift = my_info.get("shift", "Sin especificar")
        my_hours = my_info.get("hours", 40)
        van_lv = _find_assigned_van(current_operator, weekday_cfg)
        van_fs = _find_assigned_van(current_operator, weekend_cfg)

        st.markdown(f"### 👤 Mi cuadrante semanal · {current_operator}")
        c1, c2, c3, c4 = st.columns([1.6, 1.2, 1.2, 0.8])
        c1.metric("Franja asignada", my_shift)
        c2.metric("Furgoneta L–V", van_lv)
        c3.metric("Furgoneta S–D", van_fs)
        c4.metric("Jornada", f"{my_hours} h")

        # Tira visual de los 7 días de la semana (Trabaja vs. Libre)
        day_cols = st.columns(7)
        for idx, d_code in enumerate(DAY_ORDER):
            works = d_code in my_days
            bg = "rgba(27, 127, 58, 0.14)" if works else "rgba(156, 163, 175, 0.14)"
            fg = "#1B7F3A" if works else "#6B7280"
            status_txt = "Turno 8h" if works else "Libre"
            day_cols[idx].markdown(
                f"""
                <div style="text-align:center; padding:0.45rem 0.25rem; border-radius:8px; background:{bg}; border:1px solid {fg}33;">
                    <div style="font-weight:700; font-size:0.85rem; color:{fg};">{DAY_LABELS[d_code]}</div>
                    <div style="font-size:0.78rem; margin-top:0.15rem; color:{fg};">{status_txt}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.divider()

    # 2. Cuadrante completo de la plantilla (compañeros)
    st.markdown("### 📋 Cuadrante semanal de la plantilla")

    f1, f2 = st.columns([1.2, 2.0])
    selected_day = f1.selectbox(
        "Filtrar por día",
        options=["ALL"] + DAY_ORDER,
        format_func=lambda d: "Toda la semana" if d == "ALL" else f"{DAY_LABELS[d]} ({d})",
        key="shifts_filter_day",
    )
    search_name = f2.text_input(
        "Buscar compañero o turno",
        placeholder="Ej. Elena, Noche, Tarde, Mañana…",
        key="shifts_search_text",
    ).strip().lower()

    rows = []
    for name in sorted(roster.keys()):
        info = roster[name]
        days_list = info.get("days", [])
        shift_label = str(info.get("shift", ""))

        if selected_day != "ALL" and selected_day not in days_list:
            continue
        if search_name and search_name not in name.lower() and search_name not in shift_label.lower():
            continue

        row: dict[str, str | int] = {
            "Operario": f"⭐ {name} (Tú)" if current_operator and name == current_operator else name,
            "Turno": shift_label,
            "L–V": _find_assigned_van(name, weekday_cfg),
            "S–D": _find_assigned_van(name, weekend_cfg),
        }
        for d_code in DAY_ORDER:
            row[DAY_LABELS[d_code]] = "✅ 8h" if d_code in days_list else "—"
        row["Horas"] = int(info.get("hours", 40))
        rows.append(row)

    if not rows:
        st.info("Ningún operario coincide con los filtros seleccionados.")
    else:
        df_roster = pd.DataFrame(rows)
        st.dataframe(df_roster, use_container_width=True, hide_index=True)