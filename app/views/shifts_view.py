"""Vista de cuadrante y turnos semanales para operarios y administrador de SmartRebalance ZGZ."""

from __future__ import annotations

from html import escape
from typing import Any, Optional

import pandas as pd
import streamlit as st

from app.backend import format_unit_name, load_weekly_roster_data
from routing.config import NUM_VEHICLES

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
DAY_FULL_LABELS = {
    "MON": "Lunes",
    "TUE": "Martes",
    "WED": "Miércoles",
    "THU": "Jueves",
    "FRI": "Viernes",
    "SAT": "Sábado",
    "SUN": "Domingo",
}

# Definición oficial de franjas continuas de 8 h (alineado con src/routing/shifts.py)
SHIFT_SPECS: dict[str, dict[str, dict[str, Any]]] = {
    "WEEKDAY": {
        "Noche": {"start": 22, "end": 6, "group": "Noche", "order": 0},
        "Mañana Base": {"start": 6, "end": 14, "group": "Mañana", "order": 1},
        "Refuerzo Mañana": {"start": 7, "end": 15, "group": "Refuerzo", "order": 2},
        "Tarde": {"start": 14, "end": 22, "group": "Tarde", "order": 3},
    },
    "WEEKEND": {
        "Noche": {"start": 0, "end": 8, "group": "Noche", "order": 0},
        "Mañana": {"start": 8, "end": 16, "group": "Mañana", "order": 1},
        "Refuerzo Ocio": {"start": 13, "end": 21, "group": "Refuerzo", "order": 2},
        "Tarde-Noche": {"start": 16, "end": 24, "group": "Tarde", "order": 3},
    },
}

SHIFT_GROUPS = ["Todos", "Mañana", "Refuerzo", "Tarde", "Noche"]

# Paleta de roles operativos para la vista de administrador
ROLE_COLORS = {
    "TITULAR": "#0F766E",    # Teal Bizi: titular de unidad
    "COVERAGE": "#2563EB",   # Azul: cobertura en unidad vacante
    "RESERVE": "#6B7280",    # Gris: guardia / reserva en base
}


def _format_unit_short(vehicle_id: Optional[str]) -> str:
    if not vehicle_id:
        return "Cob."
    return f"U{vehicle_id.replace('VAN_', '', 1)}" if vehicle_id.startswith("VAN_") else vehicle_id


def _format_time_range(start_h: int, end_h: int) -> tuple[str, str]:
    """Devuelve ('14:00–22:00', '14–22h') normalizando medianoche como 00:00."""
    end_disp = 0 if end_h == 24 else end_h
    return f"{start_h:02d}:00–{end_disp:02d}:00", f"{start_h:02d}–{end_disp:02d}h"


def _active_hours_set(start_h: int, end_h: int) -> set[int]:
    """Devuelve las horas [0..23] cubiertas dentro del día natural."""
    if start_h < end_h:
        return set(range(start_h, end_h))
    return set(range(0, end_h)) | set(range(start_h, 24))


def _infer_coverage_shift_name(shift_text: str, day_type: str) -> str:
    """Infiere el turno continuo de 8 h para operarios de cobertura según su etiqueta."""
    txt = shift_text.lower()
    if "noche" in txt:
        return "Noche"
    if "ref" in txt or "ocio" in txt:
        return "Refuerzo Mañana" if day_type == "WEEKDAY" else "Refuerzo Ocio"
    if "tarde" in txt:
        return "Tarde" if day_type == "WEEKDAY" else "Tarde-Noche"
    return "Mañana Base" if day_type == "WEEKDAY" else "Mañana"


def _entry_role(entry: dict[str, Any]) -> str:
    """Clasifica una entrada diaria en TITULAR, COVERAGE o RESERVE."""
    if not entry.get("is_coverage", False):
        return "TITULAR"
    if entry.get("unit_id"):
        return "COVERAGE"
    return "RESERVE"


def _entry_role_label(entry: dict[str, Any]) -> str:
    role = _entry_role(entry)
    if role == "TITULAR":
        return "Titular"
    if role == "COVERAGE":
        return "Cobertura en unidad"
    return "Guardia / Reserva en base"


def _render_kpi_card(
    label: str,
    value: str,
    pill: str,
    pill_bg: str = "rgba(13, 148, 136, 0.12)",
    pill_fg: str = "#0F766E",
    pill_full: Optional[str] = None,
    value_size: str = "1.9rem",
) -> None:
    """Tarjeta KPI compacta con expansión suave al pasar el ratón si hay texto extendido."""
    style_html = ""
    if pill_full:
        style_html = (
            "<style>"
            ".kpi-pill-expand{display:inline-flex;align-items:center;justify-content:center;gap:5px;max-width:100%;"
            "overflow:hidden;vertical-align:bottom;cursor:help;transition:all .15s ease;}"
            ".kpi-pill-expand span{color:inherit!important;}"
            ".kpi-pill-expand .pill-short{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}"
            ".kpi-pill-expand .pill-hint{flex:0 0 auto;font-size:.75rem;opacity:.8;}"
            ".kpi-pill-expand .pill-long{display:none;}"
            ".kpi-pill-expand:hover{display:inline-block;white-space:normal;overflow:visible;"
            "border-radius:10px!important;padding:.3rem .7rem!important;line-height:1.35;}"
            ".kpi-pill-expand:hover .pill-short,.kpi-pill-expand:hover .pill-hint{display:none;}"
            ".kpi-pill-expand:hover .pill-long{display:inline;}"
            "</style>"
        )
        pill_html = (
            f'<span class="kpi-pill-expand" style="background-color:{pill_bg};color:{pill_fg};'
            f'font-size:0.82rem;font-weight:500;padding:0.16rem 0.7rem;border-radius:999px;">'
            f'<span class="pill-short">{escape(pill)}</span>'
            f'<span class="pill-hint">ⓘ</span>'
            f'<span class="pill-long">{escape(pill_full)}</span>'
            f"</span>"
        )
    else:
        pill_html = (
            f'<span class="kpi-card-pill" style="background-color:{pill_bg};color:{pill_fg};">'
            f"{pill}</span>"
        )

    card_html = (
        f"{style_html}"
        f'<div class="kpi-card">'
        f'<div class="kpi-card-label">{label}</div>'
        f'<div class="kpi-card-value" style="font-size:{value_size};">{value}</div>'
        f'<div class="kpi-card-pill-wrap">{pill_html}</div>'
        f"</div>"
    )
    st.markdown(card_html, unsafe_allow_html=True)


def _build_weekly_schedule(
    roster: dict[str, dict[str, Any]],
    weekday_cfg: dict[str, dict[str, str]],
    weekend_cfg: dict[str, dict[str, str]],
) -> dict[str, dict[str, Optional[dict[str, Any]]]]:
    """
    Construye schedule[operario][day_code] con horario real, turno y unidad asignada.
    Incluye a los operarios de cobertura asignándoles su franja y la unidad vacante del día.
    """
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]] = {
        name: {d: None for d in DAY_ORDER} for name in roster
    }

    titular_lookup: dict[str, dict[str, tuple[str, str]]] = {"WEEKDAY": {}, "WEEKEND": {}}
    for day_type, cfg in (("WEEKDAY", weekday_cfg), ("WEEKEND", weekend_cfg)):
        for shift_name, van_map in cfg.items():
            if not isinstance(van_map, dict):
                continue
            for vid, op_name in van_map.items():
                clean_name = str(op_name).strip()
                if clean_name:
                    titular_lookup[day_type][clean_name.lower()] = (shift_name, vid)

    for d_code in DAY_ORDER:
        day_type = "WEEKEND" if d_code in ("SAT", "SUN") else "WEEKDAY"
        cfg = weekend_cfg if day_type == "WEEKEND" else weekday_cfg
        specs = SHIFT_SPECS[day_type]

        vacant_by_shift: dict[str, list[str]] = {}
        for shift_name, van_map in cfg.items():
            if not isinstance(van_map, dict):
                continue
            vacants: list[str] = []
            for vid, op_name in sorted(van_map.items()):
                op_info = roster.get(str(op_name).strip(), {})
                if d_code not in op_info.get("days", []):
                    vacants.append(vid)
            vacant_by_shift[shift_name] = vacants

        coverage_pending: list[tuple[str, str]] = []
        for name in sorted(roster.keys()):
            info = roster[name]
            if d_code not in info.get("days", []):
                continue

            titular_hit = titular_lookup[day_type].get(name.lower())
            if titular_hit:
                shift_name, vid = titular_hit
                spec = specs.get(shift_name, {"start": 6, "end": 14, "group": "Mañana", "order": 1})
                t_full, t_short = _format_time_range(spec["start"], spec["end"])
                schedule[name][d_code] = {
                    "operator": name,
                    "day": d_code,
                    "day_type": day_type,
                    "shift_name": shift_name,
                    "shift_group": spec["group"],
                    "order": spec["order"],
                    "start_hour": spec["start"],
                    "end_hour": spec["end"],
                    "time_range": t_full,
                    "time_short": t_short,
                    "hours_set": _active_hours_set(spec["start"], spec["end"]),
                    "unit_id": vid,
                    "unit_label": format_unit_name(vid),
                    "unit_short": _format_unit_short(vid),
                    "is_coverage": False,
                }
            else:
                inferred_shift = _infer_coverage_shift_name(str(info.get("shift", "")), day_type)
                coverage_pending.append((name, inferred_shift))

        for name, shift_name in coverage_pending:
            spec = specs.get(shift_name, {"start": 14, "end": 22, "group": "Tarde", "order": 3})
            t_full, t_short = _format_time_range(spec["start"], spec["end"])
            vacant_list = vacant_by_shift.get(shift_name, [])
            covered_vid = vacant_list.pop(0) if vacant_list else None
            unit_lbl = (
                f"{format_unit_name(covered_vid)} (Cob.)"
                if covered_vid
                else "Guardia / Reserva en base"
            )
            unit_sh = f"{_format_unit_short(covered_vid)}*" if covered_vid else "Reserva"
            schedule[name][d_code] = {
                "operator": name,
                "day": d_code,
                "day_type": day_type,
                "shift_name": f"{shift_name} (Cobertura)",
                "shift_group": spec["group"],
                "order": spec["order"],
                "start_hour": spec["start"],
                "end_hour": spec["end"],
                "time_range": t_full,
                "time_short": t_short,
                "hours_set": _active_hours_set(spec["start"], spec["end"]),
                "unit_id": covered_vid,
                "unit_label": unit_lbl,
                "unit_short": unit_sh,
                "is_coverage": True,
            }

    return schedule


def _render_day_nav_bar(state_key: str, prefix: str) -> str:
    """Barra de navegación de días con selección fija."""
    if state_key not in st.session_state or st.session_state[state_key] not in DAY_ORDER:
        st.session_state[state_key] = "MON"

    current_day = st.session_state[state_key]
    curr_idx = DAY_ORDER.index(current_day)

    def _set_day(target_day: str) -> None:
        st.session_state[state_key] = target_day

    cols = st.columns([0.55, 0.55, 1, 1, 1, 1, 1, 1, 1])
    prev_day = DAY_ORDER[(curr_idx - 1) % 7]
    next_day = DAY_ORDER[(curr_idx + 1) % 7]

    cols[0].button(
        "◀",
        key=f"{prefix}_prev",
        help="Día anterior",
        use_container_width=True,
        on_click=_set_day,
        args=(prev_day,),
    )
    cols[1].button(
        "▶",
        key=f"{prefix}_next",
        help="Día siguiente",
        use_container_width=True,
        on_click=_set_day,
        args=(next_day,),
    )
    for i, d_code in enumerate(DAY_ORDER, start=2):
        cols[i].button(
            DAY_LABELS[d_code],
            key=f"{prefix}_day_{d_code}",
            type="primary" if d_code == current_day else "secondary",
            use_container_width=True,
            on_click=_set_day,
            args=(d_code,),
        )
    return st.session_state[state_key]


def _render_my_card_nav_bar(
    state_key: str,
    operator_schedule: dict[str, Optional[dict[str, Any]]],
    total_hours: int,
) -> Optional[str]:
    """
    Barra de navegación estilo tarjeta: [Resumen general] + [Lun..Dom].
    Volver a pulsar el día activo o pulsar 'Resumen general' quita el filtro.
    """
    if state_key not in st.session_state:
        st.session_state[state_key] = None

    current_day: Optional[str] = st.session_state[state_key]
    if current_day not in DAY_ORDER:
        current_day = None
        st.session_state[state_key] = None

    def _select_summary() -> None:
        st.session_state[state_key] = None

    def _toggle_day(target_day: str) -> None:
        if st.session_state.get(state_key) == target_day:
            st.session_state[state_key] = None
        else:
            st.session_state[state_key] = target_day

    css_rules: list[str] = []

    is_summary_active = current_day is None
    sum_bg = "rgba(234, 88, 12, 0.16)" if is_summary_active else "rgba(156, 163, 175, 0.10)"
    sum_fg = "#EA580C" if is_summary_active else "#4B5563"
    sum_border = "2px solid #EA580C" if is_summary_active else "1px solid rgba(156, 163, 175, 0.35)"
    css_rules.append(
        f"""
        .st-key-my_card_SUMMARY button {{
            background-color: {sum_bg} !important;
            color: {sum_fg} !important;
            border: {sum_border} !important;
            border-radius: 10px !important;
            min-height: 76px !important;
            padding: 0.4rem 0.3rem !important;
            line-height: 1.3 !important;
        }}
        .st-key-my_card_SUMMARY button p {{
            color: {sum_fg} !important;
            font-size: 0.80rem !important;
            margin: 0 !important;
        }}
        """
    )

    for d_code in DAY_ORDER:
        entry = operator_schedule.get(d_code)
        is_selected = d_code == current_day
        if entry:
            bg = "rgba(234, 88, 12, 0.16)" if is_selected else "rgba(13, 148, 136, 0.14)"
            fg = "#EA580C" if is_selected else "#0F766E"
            border = f"2px solid {fg}" if is_selected else f"1px solid {fg}44"
        else:
            bg = "rgba(234, 88, 12, 0.12)" if is_selected else "rgba(156, 163, 175, 0.10)"
            fg = "#EA580C" if is_selected else "#6B7280"
            border = f"2px solid {fg}" if is_selected else "1px solid rgba(156, 163, 175, 0.30)"

        css_rules.append(
            f"""
            .st-key-my_card_{d_code} button {{
                background-color: {bg} !important;
                color: {fg} !important;
                border: {border} !important;
                border-radius: 10px !important;
                min-height: 76px !important;
                padding: 0.4rem 0.25rem !important;
                line-height: 1.3 !important;
            }}
            .st-key-my_card_{d_code} button p {{
                color: {fg} !important;
                font-size: 0.78rem !important;
                margin: 0 !important;
            }}
            """
        )

    st.markdown(f"<style>{''.join(css_rules)}</style>", unsafe_allow_html=True)

    cols = st.columns([1.25, 1, 1, 1, 1, 1, 1, 1])

    cols[0].button(
        f"**Resumen general**  \nSemana  \n{total_hours} h",
        key="my_card_SUMMARY",
        use_container_width=True,
        on_click=_select_summary,
    )

    for idx, d_code in enumerate(DAY_ORDER, start=1):
        entry = operator_schedule.get(d_code)
        if entry:
            label = f"**{DAY_LABELS[d_code]}**  \n{entry['time_short']}  \n{entry['unit_short']}"
        else:
            label = f"**{DAY_LABELS[d_code]}**  \nLibre  \n—"

        cols[idx].button(
            label,
            key=f"my_card_{d_code}",
            use_container_width=True,
            on_click=_toggle_day,
            args=(d_code,),
        )

    return st.session_state[state_key]


def _render_unit_24h_bar(
    unit_id: str,
    same_unit_entries: list[dict[str, Any]],
    current_operator: Optional[str] = None,
    is_admin: bool = False,
) -> None:
    """Mini-barra horizontal de 24 h (00:00–24:00) dedicada a una unidad."""
    hour_owner: dict[int, dict[str, Any]] = {}
    for e in same_unit_entries:
        for h in e["hours_set"]:
            hour_owner[h] = e

    handover_hours = {
        h
        for h in range(1, 24)
        if hour_owner.get(h)
        and hour_owner.get(h - 1)
        and hour_owner[h]["operator"] != hour_owner[h - 1]["operator"]
    }

    hour_header_cells: list[str] = []
    for h in range(24):
        is_cut = h in handover_hours
        cut_css = "border-left:2px dashed rgba(234,88,12,0.70);" if is_cut else ""
        cut_tip = f' title="Relevo a las {h:02d}:00"' if is_cut else ""
        hour_header_cells.append(
            f'<th{cut_tip} style="text-align:center; padding:5px 1px; font-size:0.70rem; '
            f'border-bottom:1px solid rgba(156,163,175,0.35); {cut_css}">{h:02d}</th>'
        )
    hour_headers = "".join(hour_header_cells)

    hour_cells: list[str] = []
    for h in range(24):
        owner = hour_owner.get(h)
        cut_css = (
            "border-left:2px dashed rgba(234,88,12,0.90); padding:2px 2px;"
            if h in handover_hours
            else "padding:2px 2px;"
        )
        if owner:
            if is_admin:
                role = _entry_role(owner)
                bg = ROLE_COLORS[role]
                role_txt = _entry_role_label(owner)
                tip = escape(
                    f"{owner['operator']} · {role_txt} ({owner['time_range']}) · "
                    f"{h:02d}:00–{(h + 1) % 24:02d}:00"
                )
            else:
                is_me = bool(current_operator and owner["operator"] == current_operator)
                bg = "#EA580C" if is_me else "#0F766E"
                tip = escape(
                    f"{owner['operator']} ({owner['time_range']}) · {h:02d}:00–{(h + 1) % 24:02d}:00"
                )
            hour_cells.append(
                f'<td title="{tip}" style="{cut_css}">'
                f'<div style="height:24px; border-radius:4px; background:{bg};"></div>'
                f"</td>"
            )
        else:
            tip = f"Base Cogullada / Reserva · {h:02d}:00–{(h + 1) % 24:02d}:00"
            hour_cells.append(
                f'<td title="{tip}" style="{cut_css}">'
                '<div style="height:24px; border-radius:4px; background:rgba(156,163,175,0.22);"></div>'
                "</td>"
            )

    legend_items: list[str] = []
    for e in same_unit_entries:
        if is_admin:
            role = _entry_role(e)
            dot_color = ROLE_COLORS[role]
            suffix = " (Cob.)" if role == "COVERAGE" else ""
            name_txt = f"{escape(e['operator'])}{suffix}"
        else:
            is_me = bool(current_operator and e["operator"] == current_operator)
            dot_color = "#EA580C" if is_me else "#0F766E"
            name_txt = f"<b>{escape(e['operator'])} (Tú)</b>" if is_me else escape(e["operator"])
        legend_items.append(
            f'<span><span style="display:inline-block; width:10px; height:10px; border-radius:3px; '
            f'background:{dot_color}; vertical-align:middle; margin-right:5px;"></span>'
            f'{name_txt} ({escape(e["time_short"])})</span>'
        )

    covered_hours = len(hour_owner)
    if covered_hours < 24:
        legend_items.append(
            '<span><span style="display:inline-block; width:10px; height:10px; border-radius:3px; '
            'background:rgba(156,163,175,0.35); vertical-align:middle; margin-right:5px;"></span>'
            f"Base / Mantenimiento ({24 - covered_hours} h)</span>"
        )

    unit_title = (
        f"{escape(format_unit_name(unit_id))} · {covered_hours}/24 h en calle"
        if is_admin
        else f"{escape(format_unit_name(unit_id))} · Cronograma 24 h"
    )

    html = f"""
    <div style="margin-top:0.4rem; margin-bottom:0.85rem; padding:0.75rem 0.9rem;
                border:1px solid rgba(156,163,175,0.3); border-radius:10px;">
        <div style="display:flex; justify-content:space-between; align-items:center;
                    flex-wrap:wrap; gap:10px; margin-bottom:0.45rem;">
            <span style="font-weight:700; font-size:0.86rem;">
                {unit_title}
            </span>
            <div style="display:flex; gap:14px; flex-wrap:wrap; font-size:0.79rem;">
                {"".join(legend_items)}
            </div>
        </div>
        <div style="overflow-x:auto;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;">
                <thead><tr>{hour_headers}</tr></thead>
                <tbody><tr>{"".join(hour_cells)}</tr></tbody>
            </table>
        </div>
    </div>
    """
    st.markdown(html, unsafe_allow_html=True)


def _render_daily_timeline_grid(
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
    day_code: str,
    current_operator: Optional[str],
    shift_filter: str = "Todos",
    search_text: str = "",
    is_admin: bool = False,
) -> None:
    """
    Renderiza la matriz horaria 00:00–24:00.
    - Operario: verde compañeros, naranja sesión activa.
    - Administrador: verde titular, azul cobertura en unidad, gris guardia/reserva en base.
    """
    entries: list[dict[str, Any]] = []
    for name, days_map in schedule.items():
        entry = days_map.get(day_code)
        if not entry:
            continue
        if shift_filter != "Todos" and entry["shift_group"] != shift_filter:
            continue
        if search_text:
            haystack = f"{name} {entry['unit_label']} {entry['shift_name']}".lower()
            if search_text not in haystack:
                continue
        entries.append(entry)

    if not entries:
        st.info("Ningún operario coincide con los filtros para este día.")
        return

    # Ordenar por franja, luego por unidad (reservas al final de su franja) y nombre
    entries.sort(
        key=lambda e: (
            e["order"],
            1 if e["unit_id"] is None else 0,
            e["unit_id"] or "ZZZ",
            e["operator"],
        )
    )

    if is_admin:
        legend_html = (
            '<div style="display:flex; gap:16px; flex-wrap:wrap; font-size:0.80rem; '
            'margin-bottom:0.5rem; opacity:0.9;">'
            f'<span><span style="display:inline-block; width:11px; height:11px; border-radius:3px; '
            f'background:{ROLE_COLORS["TITULAR"]}; vertical-align:middle; margin-right:5px;"></span>'
            "Titular de unidad</span>"
            f'<span><span style="display:inline-block; width:11px; height:11px; border-radius:3px; '
            f'background:{ROLE_COLORS["COVERAGE"]}; vertical-align:middle; margin-right:5px;"></span>'
            "Cobertura en unidad</span>"
            f'<span><span style="display:inline-block; width:11px; height:11px; border-radius:3px; '
            f'background:{ROLE_COLORS["RESERVE"]}; vertical-align:middle; margin-right:5px;"></span>'
            "Guardia / Reserva en base</span>"
            "</div>"
        )
    else:
        legend_html = (
            '<div style="display:flex; gap:16px; flex-wrap:wrap; font-size:0.80rem; '
            'margin-bottom:0.5rem; opacity:0.9;">'
            '<span><span style="display:inline-block; width:11px; height:11px; border-radius:3px; '
            'background:#EA580C; vertical-align:middle; margin-right:5px;"></span>Tu turno</span>'
            '<span><span style="display:inline-block; width:11px; height:11px; border-radius:3px; '
            'background:#0F766E; vertical-align:middle; margin-right:5px;"></span>Compañeros</span>'
            "</div>"
        )

    hour_headers = "".join(
        f'<th style="text-align:center; padding:6px 2px; font-size:0.72rem; width:2.8%; '
        f'border-bottom:1px solid rgba(156,163,175,0.35);">{h:02d}</th>'
        for h in range(24)
    )

    rows_html: list[str] = []
    for e in entries:
        if is_admin:
            role = _entry_role(e)
            bar_color = ROLE_COLORS[role]
            op_label = escape(e["operator"])
            row_bg = ""
        else:
            is_me = bool(current_operator and e["operator"] == current_operator)
            bar_color = "#EA580C" if is_me else "#0F766E"
            op_label = f"<b>⭐ {escape(e['operator'])}</b>" if is_me else escape(e["operator"])
            row_bg = "background:rgba(234,88,12,0.08);" if is_me else ""

        unit_txt = escape(e["unit_label"])

        cells: list[str] = []
        for h in range(24):
            if h in e["hours_set"]:
                tip = escape(
                    f"{e['operator']} · {e['unit_label']} · {h:02d}:00–{(h + 1) % 24:02d}:00"
                )
                cells.append(
                    f'<td title="{tip}" style="padding:3px 1px; border-bottom:1px solid rgba(156,163,175,0.18);">'
                    f'<div style="height:20px; border-radius:4px; background:{bar_color};"></div>'
                    "</td>"
                )
            else:
                cells.append(
                    '<td style="padding:3px 1px; border-bottom:1px solid rgba(156,163,175,0.18);"></td>'
                )

        rows_html.append(
            f'<tr style="{row_bg}">'
            f'<td style="padding:6px 10px; font-size:0.84rem; white-space:nowrap; '
            f'border-bottom:1px solid rgba(156,163,175,0.18);">{op_label}</td>'
            f'<td style="padding:6px 8px; font-size:0.80rem; white-space:nowrap; opacity:0.85; '
            f'border-bottom:1px solid rgba(156,163,175,0.18);">{unit_txt}</td>'
            f'{"".join(cells)}'
            "</tr>"
        )

    # Fila resumen inferior: unidades simultáneas en calle por hora (excluye Guardia/Reserva)
    footer_cells: list[str] = []
    for h in range(24):
        vans_h = sum(
            1
            for dmap in schedule.values()
            if (e := dmap.get(day_code)) and e["unit_id"] is not None and h in e["hours_set"]
        )
        footer_cells.append(
            f'<td style="text-align:center; padding:6px 1px; font-size:0.75rem; font-weight:700; '
            f'border-top:1px solid rgba(156,163,175,0.35);">{vans_h}</td>'
        )

    footer_row = (
        '<tr style="background:rgba(156,163,175,0.08);">'
        '<td colspan="2" style="padding:6px 10px; font-size:0.80rem; font-weight:700; '
        'border-top:1px solid rgba(156,163,175,0.35);">'
        "Unidades simultáneas en calle (máx. 6)</td>"
        f'{"".join(footer_cells)}'
        "</tr>"
    )

    table_html = f"""
    {legend_html}
    <div style="overflow-x:auto; border:1px solid rgba(156,163,175,0.3); border-radius:10px;">
        <table style="width:100%; border-collapse:collapse;">
            <thead>
                <tr>
                    <th style="text-align:left; padding:8px 10px; font-size:0.80rem;
                               border-bottom:1px solid rgba(156,163,175,0.35);">Operario</th>
                    <th style="text-align:left; padding:8px 8px; font-size:0.80rem;
                               border-bottom:1px solid rgba(156,163,175,0.35);">Unidad</th>
                    {hour_headers}
                </tr>
            </thead>
            <tbody>
                {"".join(rows_html)}
                {footer_row}
            </tbody>
        </table>
    </div>
    """
    st.markdown(table_html, unsafe_allow_html=True)


def _style_admin_weekly_summary(df_summary: pd.DataFrame):
    """Aplica código de colores por rol operativo y resalta al operario activo (⭐)."""
    day_cols = list(DAY_LABELS.values())

    def _style_row(row: pd.Series) -> list[str]:
        is_me = str(row.get("Operario", "")).startswith("⭐ ")
        styles: list[str] = []
        for col in row.index:
            val = str(row[col])
            sep = "border-left: 2px solid rgba(156, 163, 175, 0.45);" if col == "Sáb" else ""
            if is_me:
                if col in day_cols and val == "Libre":
                    styles.append(f"background-color: rgba(234, 88, 12, 0.08); color: #9CA3AF; {sep}")
                else:
                    styles.append(f"background-color: rgba(234, 88, 12, 0.14); font-weight: 700; {sep}")
            elif col == "Operario":
                styles.append("font-weight: 600;")
            elif col == "Turno habitual":
                styles.append("opacity: 0.80;")
            elif col in day_cols:
                if val == "Libre":
                    styles.append(f"color: #9CA3AF; {sep}")
                elif "Reserva" in val:
                    styles.append(
                        f"background-color: rgba(180, 83, 9, 0.12); color: #B45309; "
                        f"font-weight: 500; {sep}"
                    )
                elif "*" in val:
                    styles.append(
                        f"background-color: rgba(37, 99, 235, 0.12); color: #2563EB; "
                        f"font-weight: 500; {sep}"
                    )
                else:
                    styles.append(
                        f"background-color: rgba(13, 148, 136, 0.11); color: #0F766E; "
                        f"font-weight: 500; {sep}"
                    )
            else:
                styles.append("opacity: 0.80;")
        return styles

    return df_summary.style.apply(_style_row, axis=1)


@st.dialog("📋 Cuadrante semanal · Toda la plantilla", width="large")
def _show_expanded_summary_dialog(df_summary: pd.DataFrame) -> None:
    st.markdown(
        """
        <style>
        div[data-testid="stDialog"] div[role="dialog"] {
            width: 92vw !important;
            max-width: 92vw !important;
            min-height: 86vh !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    styled_df = _style_admin_weekly_summary(df_summary)
    table_height = min(700, 38 + len(df_summary) * 35)
    st.dataframe(
        styled_df,
        use_container_width=True,
        hide_index=True,
        height=table_height,
    )


def _render_my_roster_mode(
    current_operator: Optional[str],
    roster: dict[str, dict[str, Any]],
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
) -> None:
    """Vista personal del operario autenticado."""
    if not current_operator or current_operator not in roster:
        st.info("Selecciona un perfil de operario para consultar tu cuadrante personal.")
        return

    my_hours = int(roster[current_operator].get("hours", 40))
    st.markdown(
        f'<h3 style="margin-top:0.15rem; margin-bottom:0.55rem;">👤 Mi cuadrante · {escape(current_operator)}</h3>',
        unsafe_allow_html=True,
    )

    selected_day = _render_my_card_nav_bar(
        state_key="shifts_my_day",
        operator_schedule=schedule[current_operator],
        total_hours=my_hours,
    )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # Vista 1: Resumen general semanal
    if selected_day is None:
        active_days = sum(1 for d in DAY_ORDER if schedule[current_operator].get(d) is not None)
        off_days = 7 - active_days

        st.markdown("#### Resumen general semanal")
        st.caption(
            f"**Jornada semanal:** {my_hours} h ({active_days} días de servicio · {off_days} días libres). "
            "Pulsa sobre cualquier día arriba para ver relevos, cronograma de tu unidad y compañeros."
        )

        week_rows: list[dict[str, str]] = []
        for d_code in DAY_ORDER:
            entry = schedule[current_operator].get(d_code)
            if entry:
                week_rows.append(
                    {
                        "Día": DAY_FULL_LABELS[d_code],
                        "Estado": "En servicio",
                        "Turno": entry["shift_name"],
                        "Horario": entry["time_range"],
                        "Unidad asignada": entry["unit_label"],
                        "Horas": "8 h",
                    }
                )
            else:
                week_rows.append(
                    {
                        "Día": DAY_FULL_LABELS[d_code],
                        "Estado": "Descanso",
                        "Turno": "Libre",
                        "Horario": "—",
                        "Unidad asignada": "—",
                        "Horas": "0 h",
                    }
                )

        headers_html = "".join(
            f'<th style="text-align:left; padding:10px 12px; font-size:0.84rem; '
            f'border-bottom:1px solid rgba(156,163,175,0.35); opacity:0.8;">{col}</th>'
            for col in week_rows[0].keys()
        )
        body_rows: list[str] = []
        for row in week_rows:
            is_off = row["Estado"] == "Descanso"
            row_style = ' style="background:rgba(156,163,175,0.05); opacity:0.75;"' if is_off else ""
            cells: list[str] = []
            for col, val in row.items():
                val_esc = escape(str(val))
                if col == "Día":
                    cell_html = f'<span style="font-weight:600;">{val_esc}</span>'
                elif col == "Estado":
                    if not is_off:
                        cell_html = (
                            '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                            'font-size:0.8rem; font-weight:600; background:rgba(13,148,136,0.14); color:#0F766E;">'
                            f'{val_esc}</span>'
                        )
                    else:
                        cell_html = (
                            '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                            'font-size:0.8rem; font-weight:600; background:rgba(156,163,175,0.18); color:#6B7280;">'
                            f'{val_esc}</span>'
                        )
                elif col == "Unidad asignada" and not is_off:
                    if "(Cob.)" in str(val):
                        cell_html = f'<span style="color:#2563EB; font-weight:600;">{val_esc}</span>'
                    elif "Reserva" in str(val) or "Guardia" in str(val):
                        cell_html = f'<span style="color:#B45309; font-weight:600;">{val_esc}</span>'
                    else:
                        cell_html = f'<span style="font-weight:600;">{val_esc}</span>'
                elif col == "Horas":
                    if not is_off:
                        cell_html = f'<span style="color:#0F766E; font-weight:600;">{val_esc}</span>'
                    else:
                        cell_html = f'<span style="color:#9CA3AF;">{val_esc}</span>'
                else:
                    cell_html = val_esc

                cells.append(
                    f'<td style="padding:10px 12px; font-size:0.88rem; '
                    f'border-bottom:1px solid rgba(156,163,175,0.2);">{cell_html}</td>'
                )
            body_rows.append(f"<tr{row_style}>{''.join(cells)}</tr>")

        st.markdown(
            f"""
            <div style="overflow-x:auto; border:1px solid rgba(156,163,175,0.3); border-radius:10px; margin-top:0.35rem;">
                <table style="width:100%; border-collapse:collapse;">
                    <thead><tr>{headers_html}</tr></thead>
                    <tbody>{"".join(body_rows)}</tbody>
                </table>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Vista 2: Detalle del día seleccionado (relevos + cobertura + cronograma 24h)
    st.markdown(f"#### Detalle del {DAY_FULL_LABELS[selected_day]}")
    day_entry = schedule[current_operator].get(selected_day)
    if not day_entry:
        st.info(f"El {DAY_FULL_LABELS[selected_day].lower()} tienes **descanso semanal**.")
        return

    same_unit_entries: list[dict[str, Any]] = []
    if day_entry["unit_id"]:
        same_unit_entries = [
            e
            for dmap in schedule.values()
            if (e := dmap.get(selected_day)) and e["unit_id"] == day_entry["unit_id"]
        ]
        same_unit_entries.sort(key=lambda e: e["order"])

    prev_op = next(
        (
            e
            for e in same_unit_entries
            if e["operator"] != current_operator
            and (e["end_hour"] % 24) == (day_entry["start_hour"] % 24)
        ),
        None,
    )
    next_op = next(
        (
            e
            for e in same_unit_entries
            if e["operator"] != current_operator
            and (e["start_hour"] % 24) == (day_entry["end_hour"] % 24)
        ),
        None,
    )

    active_counts_in_shift = [
        sum(
            1
            for dmap in schedule.values()
            if (e := dmap.get(selected_day))
            and e["unit_id"] is not None
            and h in e["hours_set"]
        )
        for h in sorted(day_entry["hours_set"])
    ]
    min_cov = min(active_counts_in_shift) if active_counts_in_shift else 0
    max_cov = max(active_counts_in_shift) if active_counts_in_shift else 0
    cov_value = f"{min_cov} unidades" if min_cov == max_cov else f"{min_cov} → {max_cov} unidades"
    cov_sub = (
        "Cobertura estable todo el turno"
        if min_cov == max_cov
        else f"Pico de {max_cov} unidades con refuerzo"
    )

    start_hh = f"{day_entry['start_hour'] % 24:02d}:00"
    end_hh = f"{day_entry['end_hour'] % 24:02d}:00"
    crosses_midnight = day_entry["start_hour"] > day_entry["end_hour"]

    handover_in_card = dict(
        label="Te entrega la unidad" if prev_op else "Recoges la unidad en",
        value=escape(prev_op["operator"]) if prev_op else "Base Cogullada",
        pill=f"Relevo a las {start_hh}" if prev_op else f"Salida de base ({start_hh})",
        value_size="1.6rem",
    )
    handover_out_card = dict(
        label="Te releva al salir" if next_op else "Devuelves la unidad en",
        value=escape(next_op["operator"]) if next_op else "Base Cogullada",
        pill=f"Relevo a las {end_hh}" if next_op else f"Fin de turno ({end_hh})",
        value_size="1.6rem",
    )
    first_card, second_card = (
        (handover_out_card, handover_in_card)
        if crosses_midnight
        else (handover_in_card, handover_out_card)
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        _render_kpi_card(**first_card)
    with c2:
        _render_kpi_card(**second_card)
    with c3:
        _render_kpi_card(
            label="Cobertura en tu franja",
            value=cov_value,
            pill=cov_sub,
            value_size="1.6rem",
        )

    st.markdown("<div style='height:0.55rem;'></div>", unsafe_allow_html=True)

    if day_entry["unit_id"] and same_unit_entries:
        _render_unit_24h_bar(
            unit_id=day_entry["unit_id"],
            same_unit_entries=same_unit_entries,
            current_operator=current_operator,
            is_admin=False,
        )

    colleagues = [
        {
            "Operario": e["operator"],
            "Unidad": e["unit_label"],
            "Horario": e["time_range"],
            "Turno": e["shift_name"],
        }
        for name, dmap in sorted(schedule.items())
        if name != current_operator
        and (e := dmap.get(selected_day))
        and e["shift_group"] == day_entry["shift_group"]
    ]
    if colleagues:
        st.markdown("**Compañeros en tu misma franja:**")
        st.dataframe(pd.DataFrame(colleagues), use_container_width=True, hide_index=True)


def _render_all_staff_mode(
    current_operator: Optional[str],
    roster: dict[str, dict[str, Any]],
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
    submode: str,
) -> None:
    """Modo plantilla completa para la vista de operario."""
    f1, f2 = st.columns([1.1, 2.0])
    shift_filter = f1.selectbox(
        "Filtrar por franja",
        options=SHIFT_GROUPS,
        key="shifts_filter_group",
    )
    search_text = f2.text_input(
        "Buscar operario, unidad o turno",
        placeholder="Ej. Elena, Unidad 02, Noche, Cobertura…",
        key="shifts_search_text",
    ).strip().lower()

    if submode == "summary":
        rows: list[dict[str, str | int]] = []
        for name in sorted(roster.keys()):
            info = roster[name]
            shift_label = str(info.get("shift", ""))
            days_map = schedule[name]

            if shift_filter != "Todos":
                groups_worked = {e["shift_group"] for e in days_map.values() if e}
                if shift_filter not in groups_worked:
                    continue

            if search_text:
                units_txt = " ".join(e["unit_label"] for e in days_map.values() if e)
                if search_text not in f"{name} {shift_label} {units_txt}".lower():
                    continue

            row: dict[str, str | int] = {
                "Operario": f"⭐ {name} (Tú)" if current_operator and name == current_operator else name,
                "Turno habitual": shift_label,
            }
            for d_code in DAY_ORDER:
                entry = days_map.get(d_code)
                row[DAY_LABELS[d_code]] = (
                    f"{entry['time_short']} · {entry['unit_short']}" if entry else "Libre"
                )
            row["Horas"] = int(info.get("hours", 40))
            rows.append(row)

        if not rows:
            st.info("Ningún operario coincide con los filtros seleccionados.")
        else:
            df_summary = pd.DataFrame(rows)
            cap_col, exp_col = st.columns([4.5, 1.0])
            cap_col.caption(
                "Leyenda de unidades: `U01`–`U06` = Unidad titular · `U01*` / `Cob.` = Cobertura."
            )
            if exp_col.button(
                "⛶ Ampliar tabla",
                key="btn_expand_summary_table",
                use_container_width=True,
            ):
                _show_expanded_summary_dialog(df_summary)

            st.dataframe(
                _style_admin_weekly_summary(df_summary),
                use_container_width=True,
                hide_index=True,
            )
    else:
        selected_day = _render_day_nav_bar("shifts_all_day", prefix="all_nav")
        st.markdown(f"#### Cuadrante horario · {DAY_FULL_LABELS[selected_day]}")
        _render_daily_timeline_grid(
            schedule=schedule,
            day_code=selected_day,
            current_operator=current_operator,
            shift_filter=shift_filter,
            search_text=search_text,
            is_admin=False,
        )


# ==============================================================================
# VISTA DE ADMINISTRADOR (GESTIÓN GLOBAL DE PLANTILLA, RELEVOS Y COBERTURA 24H)
# ==============================================================================


def _render_admin_kpis(
    roster: dict[str, dict[str, Any]],
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
    selected_day: Optional[str] = None,
) -> None:
    """Cabecera ejecutiva de dimensionamiento y eficiencia (4 KPIs estilo fleet_view)."""
    total_staff = len(roster)
    k1, k2, k3, k4 = st.columns(4)

    with k1:
        _render_kpi_card(
            "Plantilla semanal",
            f"{total_staff} operarios",
            "40 h/sem · Turnos de 8 h",
        )

    if selected_day is None:
        reserve_turns_week = sum(
            1
            for dmap in schedule.values()
            for e in dmap.values()
            if e is not None and _entry_role(e) == "RESERVE"
        )
        reserve_ops_week = sum(
            1
            for dmap in schedule.values()
            if any(e is not None and _entry_role(e) == "RESERVE" for e in dmap.values())
        )
        with k2:
            _render_kpi_card(
                "Laborables (L–V)",
                "3-6 unidades",
                "104 h/día · -27,8 % vs. 24 h",
            )
        with k3:
            _render_kpi_card(
                "Fin de semana / Fest.",
                "2-5 unidades",
                "80 h/día · -44,4 % vs. 24 h",
            )
        with k4:
            _render_kpi_card(
                "Guardias en base",
                f"{reserve_turns_week} turnos/sem",
                f"{reserve_ops_week} operarios de reserva",
                pill_bg="rgba(107, 114, 128, 0.14)",
                pill_fg="#4B5563",
            )
        return

    is_weekend = selected_day in ("SAT", "SUN")
    reserve_entries = [
        e
        for dmap in schedule.values()
        if (e := dmap.get(selected_day)) and _entry_role(e) == "RESERVE"
    ]
    reserve_entries.sort(key=lambda e: (e["order"], e["operator"]))

    with k2:
        if is_weekend:
            _render_kpi_card(
                "Flota en calle (Fin sem.)",
                "2-5 unidades",
                "Pico 5 uds. (13:00–21:00)",
            )
        else:
            _render_kpi_card(
                "Flota en calle (Laborable)",
                "3-6 unidades",
                "Pico 6 uds. (07:00–15:00)",
            )

    with k3:
        if is_weekend:
            _render_kpi_card(
                "Carga del día",
                "80 h/día",
                "-44,4 % vs. 6 uds. 24 h",
            )
        else:
            _render_kpi_card(
                "Carga del día",
                "104 h/día",
                "-27,8 % vs. 6 uds. 24 h",
            )

    with k4:
        if reserve_entries:
            names_short = ", ".join(e["operator"].split()[0] for e in reserve_entries)
            names_full = " · ".join(
                f"{e['operator']} ({e['time_short']})" for e in reserve_entries
            )
            _render_kpi_card(
                "Guardia / Reserva",
                f"{len(reserve_entries)} en base",
                names_short,
                pill_bg="rgba(180, 83, 9, 0.12)",
                pill_fg="#B45309",
                pill_full=names_full,
            )
        else:
            _render_kpi_card(
                "Guardia / Reserva",
                "0 en base",
                "Toda la plantilla asignada",
                pill_bg="rgba(107, 114, 128, 0.14)",
                pill_fg="#4B5563",
            )


def _render_shift_methodology_expander() -> None:
    """Desplegable cerrado por defecto que explica el dimensionamiento y ahorro de flota."""
    with st.expander("ℹ️ Cómo se calculan los turnos y el ahorro de flota", expanded=False):
        st.caption(
            f"Referencia base 24 h: **{NUM_VEHICLES} furgonetas × 24 h = {NUM_VEHICLES * 24} h-furgoneta/día**. "
            "Todos los turnos son continuos de 8 horas (sin turnos partidos), escalonados según la demanda real de Zaragoza."
        )
        c_wd, c_we = st.columns(2)

        with c_wd:
            st.markdown("**Laborables (L–V) · 13 turnos · 104 h/día (-27,8 %)**")
            df_wd = pd.DataFrame(
                [
                    {"Turno (8 h)": "Noche", "Horario": "22:00–06:00", "Unidades": 3, "Horas": "24 h"},
                    {"Turno (8 h)": "Mañana Base", "Horario": "06:00–14:00", "Unidades": 4, "Horas": "32 h"},
                    {"Turno (8 h)": "Refuerzo Mañana", "Horario": "07:00–15:00", "Unidades": 2, "Horas": "16 h"},
                    {"Turno (8 h)": "Tarde", "Horario": "14:00–22:00", "Unidades": 4, "Horas": "32 h"},
                ]
            )
            st.dataframe(df_wd, use_container_width=True, hide_index=True)
            st.caption("Cobertura simultánea (unidades): **3** (22–06 h) → **4** (06–07 h) → **6** (07–15 h) → **4** (15–22 h).")

        with c_we:
            st.markdown("**Fines y festivos · 10 turnos · 80 h/día (-44,4 %)**")
            df_we = pd.DataFrame(
                [
                    {"Turno (8 h)": "Noche", "Horario": "00:00–08:00", "Unidades": 2, "Horas": "16 h"},
                    {"Turno (8 h)": "Mañana", "Horario": "08:00–16:00", "Unidades": 3, "Horas": "24 h"},
                    {"Turno (8 h)": "Refuerzo Ocio", "Horario": "13:00–21:00", "Unidades": 2, "Horas": "16 h"},
                    {"Turno (8 h)": "Tarde-Noche", "Horario": "16:00–00:00", "Unidades": 3, "Horas": "24 h"},
                ]
            )
            st.dataframe(df_we, use_container_width=True, hide_index=True)
            st.caption("Cobertura simultánea (unidades): **2** (00–08 h) → **3** (08–13 h) → **5** (13–21 h) → **3** (21–00 h).")


def _render_admin_reserve_panel(
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
    day_code: str,
) -> None:
    """Bloque destacado con el personal disponible en Guardia / Reserva en base para ese día."""
    reserve_entries = [
        e
        for dmap in schedule.values()
        if (e := dmap.get(day_code)) and _entry_role(e) == "RESERVE"
    ]
    reserve_entries.sort(key=lambda e: (e["order"], e["operator"]))

    if not reserve_entries:
        st.caption(
            f"**Guardia / Reserva en base ({DAY_FULL_LABELS[day_code]}):** "
            "No hay operarios libres en reserva en base este día."
        )
        return

    badges = "".join(
        f'<span style="display:inline-block; padding:4px 10px; border-radius:999px; '
        f'font-size:0.82rem; font-weight:500; background:rgba(107,114,128,0.14); '
        f'border:1px solid rgba(107,114,128,0.3); margin:2px 6px 2px 0;">'
        f'<b>{escape(e["operator"])}</b> · {escape(e["shift_group"])} ({escape(e["time_range"])})'
        "</span>"
        for e in reserve_entries
    )
    st.markdown(
        f"""
        <div style="margin:0.45rem 0 0.85rem 0; padding:0.7rem 0.9rem;
                    border:1px solid rgba(156,163,175,0.35); border-radius:10px;
                    background:rgba(156,163,175,0.06);">
            <div style="font-size:0.84rem; font-weight:700; margin-bottom:0.35rem;">
                🛡️ Personal en Guardia / Reserva en base ({DAY_FULL_LABELS[day_code]})
                <span style="font-weight:400; opacity:0.75;">
                    — Disponible para incidencias, bajas o refuerzo en Base Cogullada
                </span>
            </div>
            <div>{badges}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_admin_units_24h_view(
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
    day_code: str,
) -> None:
    """Vista apilada de las 6 unidades (Unidad 01 – Unidad 06) con relevos 24 h."""
    unit_ids = [f"VAN_{i:02d}" for i in range(1, NUM_VEHICLES + 1)]

    export_rows: list[dict[str, str]] = []
    for vid in unit_ids:
        unit_entries = [
            e
            for dmap in schedule.values()
            if (e := dmap.get(day_code)) and e["unit_id"] == vid
        ]
        unit_entries.sort(key=lambda e: e["order"])
        if not unit_entries:
            export_rows.append(
                {
                    "Día": DAY_FULL_LABELS[day_code],
                    "Unidad": format_unit_name(vid),
                    "Turno": "Sin servicio",
                    "Horario": "—",
                    "Operario": "Base Cogullada / Mantenimiento",
                    "Rol": "En reserva",
                }
            )
        else:
            for e in unit_entries:
                export_rows.append(
                    {
                        "Día": DAY_FULL_LABELS[day_code],
                        "Unidad": format_unit_name(vid),
                        "Turno": e["shift_name"],
                        "Horario": e["time_range"],
                        "Operario": e["operator"],
                        "Rol": _entry_role_label(e),
                    }
                )

    head_col, dl_col = st.columns([3.2, 1.4], vertical_alignment="bottom")
    with head_col:
        st.markdown(f"#### Cobertura y relevos por unidad · {DAY_FULL_LABELS[day_code]}")
        st.caption(
            "Verde = Titular · Azul = Cobertura en unidad · Gris = Ventana en Base Cogullada / mantenimiento."
        )
    with dl_col:
        csv_bytes = pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Exportar cobertura (.csv)",
            data=csv_bytes,
            file_name=f"cobertura_unidades_{day_code.lower()}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"btn_admin_dl_units_{day_code}",
        )

    for vid in unit_ids:
        unit_entries = [
            e
            for dmap in schedule.values()
            if (e := dmap.get(day_code)) and e["unit_id"] == vid
        ]
        unit_entries.sort(key=lambda e: e["order"])
        _render_unit_24h_bar(
            unit_id=vid,
            same_unit_entries=unit_entries,
            current_operator=None,
            is_admin=True,
        )


def _render_admin_shifts_mode(
    roster: dict[str, dict[str, Any]],
    schedule: dict[str, dict[str, Optional[dict[str, Any]]]],
) -> None:
    """Vista global de turnos y plantilla diseñada para el portal de administrador."""
    if "admin_shifts_submode" not in st.session_state:
        st.session_state["admin_shifts_submode"] = "summary"
    if "admin_shifts_day" not in st.session_state:
        st.session_state["admin_shifts_day"] = "MON"

    st.subheader("Gestión de turnos y plantilla")

    sub_options = {
        "summary": "📊 Resumen semanal",
        "daily": "🕒 Horario por día",
        "units": "🚐 Cobertura por unidad (24 h)",
    }
    selected_sub = st.segmented_control(
        "Sub-vista de turnos",
        options=list(sub_options.keys()),
        format_func=lambda k: sub_options[k],
        default=st.session_state["admin_shifts_submode"],
        label_visibility="collapsed",
        key="admin_shifts_submode_seg",
    )
    if selected_sub in sub_options:
        st.session_state["admin_shifts_submode"] = selected_sub

    submode = st.session_state["admin_shifts_submode"]
    active_day = None if submode == "summary" else st.session_state.get("admin_shifts_day", "MON")

    _render_admin_kpis(roster=roster, schedule=schedule, selected_day=active_day)
    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    _render_shift_methodology_expander()

    st.markdown(
        '<hr style="margin: 0.75rem 0 1rem 0; border: none; border-top: 1px solid rgba(156,163,175,0.3);" />',
        unsafe_allow_html=True,
    )

    if submode == "summary":
        f1, f2 = st.columns([1.1, 2.0])
        shift_filter = f1.selectbox(
            "Filtrar por franja",
            options=SHIFT_GROUPS,
            key="admin_shifts_filter_group",
        )
        search_text = f2.text_input(
            "Buscar operario, unidad o turno",
            placeholder="Ej. Elena, Unidad 02, Noche, Reserva…",
            key="admin_shifts_search_text",
        ).strip().lower()

        rows: list[dict[str, str | int]] = []
        for name in sorted(roster.keys()):
            info = roster[name]
            shift_label = str(info.get("shift", ""))
            days_map = schedule[name]

            if shift_filter != "Todos":
                groups_worked = {e["shift_group"] for e in days_map.values() if e}
                if shift_filter not in groups_worked:
                    continue

            if search_text:
                units_txt = " ".join(e["unit_label"] for e in days_map.values() if e)
                if search_text not in f"{name} {shift_label} {units_txt}".lower():
                    continue

            row: dict[str, str | int] = {
                "Operario": name,
                "Turno habitual": shift_label,
            }
            for d_code in DAY_ORDER:
                entry = days_map.get(d_code)
                row[DAY_LABELS[d_code]] = (
                    f"{entry['time_short']} · {entry['unit_short']}" if entry else "Libre"
                )
            row["Horas"] = int(info.get("hours", 40))
            rows.append(row)

        if not rows:
            st.info("Ningún operario coincide con los filtros seleccionados.")
            return

        df_summary = pd.DataFrame(rows)
        cap_col, exp_col, dl_col = st.columns([2.6, 1.25, 1.75], vertical_alignment="center")
        cap_col.caption(
            "Leyenda: `U01`–`U06` = Titular  · `U01*`= Cobertura  \n`Reserva` = Guardia en base."
        )
        if exp_col.button(
            "⛶ Ampliar tabla",
            key="btn_admin_expand_summary",
            use_container_width=True,
        ):
            _show_expanded_summary_dialog(df_summary)

        csv_week = df_summary.to_csv(index=False).encode("utf-8")
        dl_col.download_button(
            label="📥 Exportar cuadrante (.csv)",
            data=csv_week,
            file_name="cuadrante_semanal_plantilla.csv",
            mime="text/csv",
            use_container_width=True,
            key="btn_admin_dl_week_csv",
        )

        st.dataframe(_style_admin_weekly_summary(df_summary), use_container_width=True, hide_index=True)
        return

    if submode == "daily":
        selected_day = _render_day_nav_bar("admin_shifts_day", prefix="admin_day_nav")

        f1, f2, dl_col = st.columns([1.1, 2.0, 1.2], vertical_alignment="bottom")
        shift_filter = f1.selectbox(
            "Filtrar por franja",
            options=SHIFT_GROUPS,
            key="admin_daily_filter_group",
        )
        search_text = f2.text_input(
            "Buscar operario, unidad o turno",
            placeholder="Ej. Elena, Unidad 02, Noche, Reserva…",
            key="admin_daily_search_text",
        ).strip().lower()

        day_export_rows = [
            {
                "Día": DAY_FULL_LABELS[selected_day],
                "Operario": e["operator"],
                "Rol": _entry_role_label(e),
                "Turno": e["shift_name"],
                "Horario": e["time_range"],
                "Unidad": e["unit_label"],
            }
            for dmap in schedule.values()
            if (e := dmap.get(selected_day)) is not None
        ]
        day_export_rows.sort(key=lambda r: (r["Horario"], r["Unidad"], r["Operario"]))
        csv_day = pd.DataFrame(day_export_rows).to_csv(index=False).encode("utf-8")
        dl_col.download_button(
            label="📥 Exportar día (.csv)",
            data=csv_day,
            file_name=f"cuadrante_{selected_day.lower()}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"btn_admin_dl_day_{selected_day}",
        )

        st.markdown(f"#### Cuadrante horario · {DAY_FULL_LABELS[selected_day]}")
        _render_admin_reserve_panel(schedule=schedule, day_code=selected_day)
        _render_daily_timeline_grid(
            schedule=schedule,
            day_code=selected_day,
            current_operator=None,
            shift_filter=shift_filter,
            search_text=search_text,
            is_admin=True,
        )
        return

    # submode == "units"
    selected_day = _render_day_nav_bar("admin_shifts_day", prefix="admin_units_nav")
    _render_admin_units_24h_view(schedule=schedule, day_code=selected_day)


def render_shifts_view(
    current_operator: Optional[str] = None,
    is_admin: bool = False,
) -> None:
    """Renderiza la vista de turnos para operario (is_admin=False) o administrador (is_admin=True)."""
    data = load_weekly_roster_data()
    roster: dict[str, dict[str, Any]] = data.get("WEEKLY_ROSTER_40H", {})
    weekday_cfg: dict[str, dict[str, str]] = data.get("WEEKDAY", {})
    weekend_cfg: dict[str, dict[str, str]] = data.get("WEEKEND", {})

    if not roster:
        st.warning("No hay datos de cuadrante disponibles en `data/fleet/fleet_operators.json`.")
        return

    schedule = _build_weekly_schedule(roster, weekday_cfg, weekend_cfg)

    if is_admin:
        _render_admin_shifts_mode(roster=roster, schedule=schedule)
        return

    if "shifts_main_mode" not in st.session_state:
        st.session_state["shifts_main_mode"] = (
            "mine" if (current_operator and current_operator in roster) else "all"
        )
    if "shifts_all_submode" not in st.session_state:
        st.session_state["shifts_all_submode"] = "summary"

    def _set_main_mode(mode: str) -> None:
        st.session_state["shifts_main_mode"] = mode

    # Respiro superior para despegar la barra de la línea de pestañas
    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

    # Barra única: izquierda (Mi cuadrante | Toda la plantilla), derecha (sub-vista en Toda la plantilla)
    m1, m2, spacer, right_col = st.columns([1.15, 1.15, 0.25, 2.45])
    m1.button(
        "👤 Mi cuadrante",
        key="btn_main_mine",
        type="primary" if st.session_state["shifts_main_mode"] == "mine" else "secondary",
        use_container_width=True,
        on_click=_set_main_mode,
        args=("mine",),
    )
    m2.button(
        "📋 Toda la plantilla",
        key="btn_main_all",
        type="primary" if st.session_state["shifts_main_mode"] == "all" else "secondary",
        use_container_width=True,
        on_click=_set_main_mode,
        args=("all",),
    )

    if st.session_state["shifts_main_mode"] == "all":
        with right_col:
            sub_options = {
                "summary": "📊 Resumen semanal",
                "daily": "🕒 Horario por día",
            }
            selected_sub = st.segmented_control(
                "Vista de plantilla",
                options=list(sub_options.keys()),
                format_func=lambda k: sub_options[k],
                default=st.session_state["shifts_all_submode"],
                label_visibility="collapsed",
                key="shifts_submode_seg",
            )
            if selected_sub in sub_options:
                st.session_state["shifts_all_submode"] = selected_sub

    st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)

    if st.session_state["shifts_main_mode"] == "mine":
        _render_my_roster_mode(
            current_operator=current_operator,
            roster=roster,
            schedule=schedule,
        )
    else:
        _render_all_staff_mode(
            current_operator=current_operator,
            roster=roster,
            schedule=schedule,
            submode=st.session_state["shifts_all_submode"],
        )