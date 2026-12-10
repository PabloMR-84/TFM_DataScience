"""Portal interactivo de demostración (Administrador + Operario) sobre data/demo/."""
from __future__ import annotations

from typing import Any, Optional

import streamlit as st

from app.backend import (
    DEMO_DIR,
    find_matching_agent_decision,
    format_unit_name,
    get_shift_overview,
    load_demo_agent_decisions,
    load_demo_manifest,
    load_demo_scenario_artifacts,
    load_fleet_history,
    load_model_metadata,
    load_training_history,
)
from app.sidebar import render_persistent_tabs
from app.views.audit_view import render_audit_view
from app.views.dispatch_view import render_dispatch_view
from app.views.fleet_view import render_fleet_view
from app.views.shifts_view import render_shifts_view
from routing.schemas import RoutePlan


def _resolve_active_operators_for_plan(plan: Optional[RoutePlan]) -> list[tuple[str, str]]:
    """Devuelve [(operator_name, 'Unidad 01 · Nombre'), ...] ordenados por unidad activa."""
    if plan is None or not plan.routes:
        return []

    shift_info = get_shift_overview(plan)
    van_labels = shift_info.get("van_labels", {})

    active_ops: list[tuple[str, str]] = []
    for route in sorted(plan.routes, key=lambda r: r.vehicle_id):
        raw_lbl = van_labels.get(route.vehicle_id, route.vehicle_id)
        if " · " in raw_lbl:
            op_name = raw_lbl.split(" · ", 1)[1].strip()
            if op_name:
                active_ops.append((op_name, format_unit_name(raw_lbl)))
    return active_ops


def _render_demo_sidebar(
    manifest: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """Renderiza la barra lateral exclusiva del Modo Demo."""
    with st.sidebar:
        # 1. Botones monocromáticos de tema alineados a la altura de << (idéntico a sidebar.py)
        current_theme = st.session_state.get("ui_theme", "light")
        col_light, col_dark, _ = st.columns([1, 1, 3.4], gap="small")
        with col_light:
            if st.button(
                "☀",
                key="demo_btn_theme_light",
                help="Tema claro",
                type="primary" if current_theme == "light" else "secondary",
                use_container_width=True,
            ):
                st.session_state["ui_theme"] = "light"
                st.rerun()
        with col_dark:
            if st.button(
                "☾",
                key="demo_btn_theme_dark",
                help="Tema oscuro",
                type="primary" if current_theme == "dark" else "secondary",
                use_container_width=True,
            ):
                st.session_state["ui_theme"] = "dark"
                st.rerun()
            # with st.popover(
            #     "☾",
            #     help="Tema oscuro (próximamente)",
            #     use_container_width=True,
            # ):
            #     st.markdown("🌙 **Modo oscuro no disponible todavía.**  \n¡Próximamente!")

        st.title("🚲 SmartRebalance ZGZ")
        st.caption("🎬 Modo Demo · Simulaciones precalculadas")

        # 2. Selector de vista (Administrador vs. Operario) persistente en URL
        if "demo_view_role" not in st.session_state:
            url_role = st.query_params.get("role")
            st.session_state["demo_view_role"] = (
                url_role if url_role in ("admin", "operator") else "admin"
            )

        role_labels = {
            "admin": "🔐 Administrador",
            "operator": "🚐 Operario",
        }
        selected_role = st.segmented_control(
            "Vista activa",
            options=["admin", "operator"],
            format_func=lambda r: role_labels[r],
            default=st.session_state["demo_view_role"],
            key="demo_role_seg",
        )
        if selected_role in role_labels:
            st.session_state["demo_view_role"] = selected_role
        view_role = st.session_state["demo_view_role"]
        if st.query_params.get("role") != view_role:
            st.query_params["role"] = view_role

        selected_day: Optional[dict[str, Any]] = None
        selected_scenario: Optional[dict[str, Any]] = None

        if manifest and manifest.get("days"):
            days: list[dict[str, Any]] = manifest["days"]
            st.divider()

            # 3. Selector de día de simulación
            day_ids = [d["day_id"] for d in days]
            day_map = {d["day_id"]: d for d in days}
            if st.session_state.get("demo_day_id") not in day_map:
                url_day = st.query_params.get("day")
                st.session_state["demo_day_id"] = url_day if url_day in day_map else day_ids[0]

            chosen_day_id = st.selectbox(
                "Día simulado",
                options=day_ids,
                index=day_ids.index(st.session_state["demo_day_id"]),
                format_func=lambda did: day_map[did]["label"],
                key="demo_day_select",
            )
            st.session_state["demo_day_id"] = chosen_day_id
            if st.query_params.get("day") != chosen_day_id:
                st.query_params["day"] = chosen_day_id
            selected_day = day_map[chosen_day_id]

            # 4. Selector de franja horaria (6 simulaciones por día)
            scenarios: list[dict[str, Any]] = selected_day.get("scenarios", [])
            if scenarios:
                scen_ids = [s["id"] for s in scenarios]
                scen_map = {s["id"]: s for s in scenarios}
                if st.session_state.get("demo_scenario_id") not in scen_map:
                    url_scen = st.query_params.get("scen")
                    st.session_state["demo_scenario_id"] = (
                        url_scen if url_scen in scen_map else scen_ids[0]
                    )

                chosen_scen_id = st.selectbox(
                    "Franja horaria",
                    options=scen_ids,
                    index=scen_ids.index(st.session_state["demo_scenario_id"]),
                    format_func=lambda sid: (
                        f"⚠️ {scen_map[sid]['label']}"
                        if scen_map[sid].get("has_incident")
                        else scen_map[sid]["label"]
                    ),
                    key="demo_scenario_select",
                )
                st.session_state["demo_scenario_id"] = chosen_scen_id
                if st.query_params.get("scen") != chosen_scen_id:
                    st.query_params["scen"] = chosen_scen_id
                selected_scenario = scen_map[chosen_scen_id]

                # 5. Estado de incidencia o contexto del corte
                if selected_scenario.get("has_incident"):
                    incident_txt = selected_scenario.get("contexto_extra", "")
                    is_dark = current_theme == "dark"
                    inc_bg = "rgba(217, 119, 6, 0.16)" if is_dark else "#FEF7E0"
                    inc_border = "1px solid rgba(251, 191, 36, 0.35)" if is_dark else "none"
                    inc_fg = "#FDE68A" if is_dark else "#1F2937"
                    inc_sep = "rgba(251, 191, 36, 0.25)" if is_dark else "rgba(180, 83, 9, 0.18)"
                    st.markdown(
                        f"""
                        <div lang="es" style="
                            background-color: {inc_bg};
                            border: {inc_border};
                            border-radius: 0.5rem;
                            padding: 0.85rem 1rem;
                            margin-bottom: 1rem;
                            font-size: 0.875rem;
                            line-height: 1.5;
                            color: {inc_fg};
                            text-align: justify;
                            hyphens: auto;
                            -webkit-hyphens: auto;
                            overflow-wrap: break-word;
                        ">
                            <p style="margin: 0 0 0.5rem 0; color: {inc_fg};">
                                ⚠️ <strong>Incidencia activa:</strong> {incident_txt}
                            </p>
                            <p style="margin: 0; font-size: 0.8rem; opacity: 0.82; color: {inc_fg}; border-top: 1px solid {inc_sep}; padding-top: 0.45rem;">
                                <em>Nota: el modelo de cálculo de rutas no tiene en cuenta calles cortadas; esta incidencia solo influye en cómo el agente elige &tau;<sub>mode</sub>.</em>
                            </p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.info(
                        selected_scenario.get(
                            "summary",
                            "Operación nominal según demanda prevista.",
                        )
                    )

        # Placeholder reservado para el perfil simulado de operario (se rellena tras cargar el plan)
        op_slot = st.empty()

        # 6. Anclaje inferior para el botón de salida (mismo CSS que sidebar.py)
        st.markdown(
            """
            <style>
            [data-testid="stSidebar"] > div:first-child,
            [data-testid="stSidebarContent"] {
                display: flex !important;
                flex-direction: column !important;
                height: 100% !important;
            }
            [data-testid="stSidebarHeader"] {
                flex: 0 0 auto !important;
            }
            [data-testid="stSidebarUserContent"] {
                display: flex !important;
                flex-direction: column !important;
                flex: 1 1 auto !important;
                padding-bottom: 1.75rem !important;
                box-sizing: border-box !important;
            }
            [data-testid="stSidebarUserContent"] > div,
            [data-testid="stSidebarUserContent"] > div > div:has(> [data-testid="stVerticalBlock"]),
            [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:has(> div .sidebar-footer-anchor) {
                display: flex !important;
                flex-direction: column !important;
                flex: 1 1 auto !important;
            }
            [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] > div:has(.sidebar-footer-anchor) {
                margin-top: auto !important;
                padding-top: 0.75rem !important;
            }
            </style>
            <span class="sidebar-footer-anchor"></span>
            <hr style="margin: 0 0 0.25rem 0; border: none; border-top: 1px solid rgba(156, 163, 175, 0.35);" />
            """,
            unsafe_allow_html=True,
        )

        role_caption = "Administrador" if view_role == "admin" else "Operario"
        st.caption(f"Sesión activa: **Modo Demo ({role_caption})**")
        if st.button("🚪 Salir del Modo Demo", use_container_width=True, key="btn_demo_logout"):
            for k in (
                "auth_role",
                "auth_user",
                "demo_view_role",
                "demo_day_id",
                "demo_scenario_id",
                "demo_admin_tab",
                "demo_op_tab",
            ):
                st.session_state.pop(k, None)
            for qp in ("session", "tab", "role", "day", "scen"):
                st.query_params.pop(qp, None)
            st.rerun()

    return {
        "view_role": view_role,
        "selected_day": selected_day,
        "selected_scenario": selected_scenario,
        "op_slot": op_slot,
    }


def render_demo_portal() -> None:
    """Renderiza el entorno completo de demostración (Administrador y Operario)."""
    manifest = load_demo_manifest(DEMO_DIR)
    controls = _render_demo_sidebar(manifest)

    if manifest is None or controls["selected_scenario"] is None:
        st.warning(
            "No se encontró el paquete de simulaciones en `data/demo/manifest.json`.\n\n"
            "- Si acabas de clonar el repositorio, descarga la carpeta `data/demo/` desde "
            "el enlace de Google Drive indicado en `data/README.md`.\n"
            "- Si estás generando la demo en local, ejecuta `python scripts/build_demo_pack.py`."
        )
        return

    scenario = controls["selected_scenario"]
    plan, map_html, plan_path, html_path = load_demo_scenario_artifacts(scenario, DEMO_DIR)
    demo_decisions = load_demo_agent_decisions(DEMO_DIR)
    demo_fleet_history = load_fleet_history(DEMO_DIR)

    view_role = controls["view_role"]

    # 1. Vista de Administrador en Modo Demo (4 pestañas idénticas a admin_portal.py)
    if view_role == "admin":
        active_tab = render_persistent_tabs(
            {
                "map": "🗺️ Mapa de rutas",
                "fleet": "🚐 Flota y hojas de ruta",
                "shifts": "📅 Turnos y plantilla",
                "audit": "📊 Auditoría y MLOps",
            },
            key="demo_admin_tab",
        )

        if active_tab == "map":
            agent_record = (
                find_matching_agent_decision(plan, decisions=demo_decisions)
                if plan is not None
                else None
            )
            render_dispatch_view(
                plan=plan,
                map_html=map_html,
                plan_path=plan_path,
                html_path=html_path,
                agent_record=agent_record,
                show_tau_details=True,
                show_downloads=True,
                focus_operator_name=None,
            )
        elif active_tab == "fleet":
            render_fleet_view(plan=plan)
        elif active_tab == "shifts":
            render_shifts_view(current_operator=None, is_admin=True)
        elif active_tab == "audit":
            render_audit_view(
                fleet_history=demo_fleet_history,
                agent_decisions=demo_decisions,
                model_meta=load_model_metadata(),
                training_history=load_training_history(),
            )
        return

    # 2. Vista de Operario en Modo Demo (2 pestañas idénticas a streamlit_app.py)
    active_ops = _resolve_active_operators_for_plan(plan)
    selected_operator: Optional[str] = None
    if active_ops:
        op_names = [op[0] for op in active_ops]
        op_labels = {op[0]: op[1] for op in active_ops}
        with controls["op_slot"].container():
            selected_operator = st.selectbox(
                "Perfil de operario simulado",
                options=op_names,
                index=0,  # Unidad 01 por defecto (siempre activa en todos los turnos)
                format_func=lambda name: op_labels[name],
                key=f"demo_op_select_{scenario['id']}",
            )

    active_tab = render_persistent_tabs(
        {
            "map": "🗺️ Mapa y mi ruta",
            "shifts": "📅 Turnos y cuadrante",
        },
        key="demo_op_tab",
    )

    if active_tab == "map":
        render_dispatch_view(
            plan=plan,
            map_html=map_html,
            plan_path=plan_path,
            html_path=html_path,
            show_tau_details=False,
            show_downloads=False,
            focus_operator_name=selected_operator,
        )
    elif active_tab == "shifts":
        render_shifts_view(current_operator=selected_operator, is_admin=False)