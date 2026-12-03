"""Panel operativo interactivo en Streamlit para SmartRebalance ZGZ."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from app.backend import (
    configure_runtime_secrets,
    execute_dispatch_from_ui,
    find_matching_agent_decision,
    get_output_dir,
    load_agent_decisions,
    load_available_timestamps,
    load_current_fleet_state,
    load_fleet_history,
    load_latest_plan_artifacts,
    load_model_metadata,
)
from app.views.audit_view import render_audit_view
from app.views.dispatch_view import render_dispatch_view
from app.views.fleet_view import render_fleet_view

st.set_page_config(
    page_title="SmartRebalance ZGZ · Centro de Control",
    page_icon="🚲",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _init_session_state(output_dir: Path) -> None:
    """Inicializa o recarga el último plan persistido al cambiar de entorno."""
    env_key = str(output_dir.resolve())
    if st.session_state.get("active_env_dir") != env_key:
        plan, map_html, plan_path, html_path = load_latest_plan_artifacts(output_dir)
        st.session_state["active_env_dir"] = env_key
        st.session_state["active_plan"] = plan
        st.session_state["active_map_html"] = map_html
        st.session_state["active_plan_path"] = plan_path
        st.session_state["active_html_path"] = html_path


def main() -> None:
    secrets_status = configure_runtime_secrets()

    # ==========================================================================
    # BARRA LATERAL · CONTROL DEL JEFE DE TURNO
    # ==========================================================================
    with st.sidebar:
        st.title("🚲 SmartRebalance ZGZ")
        st.caption("Centro de control de rebalanceo · Bizi Zaragoza (276 estaciones)")

        # 1. Entorno y directorio de salida
        st.markdown("### 1. Entorno de ejecución")
        env_mode = st.radio(
            "Directorio de salida",
            options=["Pruebas / Demo (data/routes_test)", "Producción (data/routes)"],
            index=0,
            help="Usa data/routes_test para demostraciones sin alterar logs/fleet_history.jsonl.",
        )
        output_dir = get_output_dir(env_mode)
        _init_session_state(output_dir)

        # Selección de timestamp objetivo
        available_ts = load_available_timestamps()
        ts_mode = st.radio(
            "Instante objetivo",
            options=["Último disponible", "Seleccionar de predicciones"],
            index=0,
            horizontal=True,
        )
        timestamp_iso = None
        if ts_mode == "Seleccionar de predicciones":
            if available_ts:
                timestamp_iso = st.selectbox("Timestamp (Europe/Madrid)", options=available_ts)
            else:
                st.warning("No se encontraron predicciones en `data/predictions/predictions_lgbm.parquet`.")

        st.divider()

        # 2. Continuidad de flota y turnos
        st.markdown("### 2. Continuidad de flota")
        fleet_state = load_current_fleet_state(output_dir)
        if fleet_state:
            st.success(f"`fleet_state.json` detectado ({len(fleet_state)} vans): encadenará ciclo.")
        else:
            st.info("Sin `fleet_state.json`: saldrá desde **Base Cogullada**.")

        reset_depot = st.checkbox("Forzar salida desde Cogullada (`reset_depot`)", value=False)
        return_to_base = st.checkbox("Incluir regreso a Cogullada (`return_to_base`)", value=False)
        use_shift_schedule = st.checkbox("Aplicar turnos continuos de 8 h", value=True)
        enable_cascade = st.checkbox("Política adaptativa en cascada (3 niveles)", value=True)

        clean_output = st.checkbox("Limpiar carpeta antes de ejecutar (`clean_output`)", value=False)
        confirm_clean = True
        if clean_output:
            confirm_clean = st.checkbox(
                f"Confirmo vaciar `{output_dir.name}/` antes del despacho",
                value=False,
            )

        st.divider()

        # 3. Etapas del pipeline
        st.markdown("### 3. Etapas del pipeline")
        skip_etl = st.toggle("Omitir ETL (`skip_etl`)", value=True)
        skip_predict = st.toggle("Omitir inferencia LightGBM (`skip_predict`)", value=True)

        st.divider()

        # 4. Regulación de tau_mode (Agente LLM vs. Override manual)
        st.markdown("### 4. Regulación de $\\tau_{\\text{mode}}$")
        tau_control = st.radio(
            "Modo de decisión",
            options=["Agente autónomo (Gemini + Open-Meteo)", "Override manual"],
            index=0,
        )

        tau_mode_override = None
        horizonte_override = "+1h/+2h"
        contexto_extra = "Sin incidencias especiales reportadas en Zaragoza."

        if tau_control == "Override manual":
            tau_mode_override = st.slider(
                "Valor manual de τ_mode",
                min_value=0.0,
                max_value=1.0,
                value=0.55,
                step=0.05,
                help="0.00 = Reactivo puro · 0.50 = Híbrido · 1.00 = Predictivo puro",
            )
            horizonte_override = st.selectbox(
                "Horizonte prioritario",
                options=["+1h", "+1h/+2h", "+2h", "+2h/+3h"],
                index=1,
            )
        else:
            if not secrets_status["gemini"]:
                st.warning("No se detectó `GEMINI_API_KEY`; el agente usará fallback determinista.")
            contexto_extra = st.text_area(
                "Contexto operativo / incidencias",
                value=contexto_extra,
                height=75,
                help="Ej.: Partido en La Romareda y corte en Paseo Independencia.",
            )

        st.divider()

        # Botón de disparo
        run_disabled = clean_output and not confirm_clean
        run_clicked = st.button(
            "Ejecutar ciclo de despacho",
            type="primary",
            use_container_width=True,
            disabled=run_disabled,
        )

    # ==========================================================================
    # EJECUCIÓN DEL CICLO (SI SE PULSA EL BOTÓN)
    # ==========================================================================
    if run_clicked:
        with st.status("Ejecutando ciclo de despacho operativo…", expanded=True) as status:
            st.write(f"Directorio destino: `{output_dir}`")
            st.write(
                f"Pipeline: `skip_etl={skip_etl}` · `skip_predict={skip_predict}` · "
                f"`turnos_8h={use_shift_schedule}` · `cascada={enable_cascade}`"
            )
            try:
                plan, map_html, plan_path, html_path = execute_dispatch_from_ui(
                    output_dir=output_dir,
                    clean_output=clean_output,
                    reset_depot=reset_depot,
                    return_to_base=return_to_base,
                    skip_etl=skip_etl,
                    skip_predict=skip_predict,
                    timestamp_iso=timestamp_iso,
                    tau_mode_override=tau_mode_override,
                    horizonte_override=horizonte_override,
                    contexto_extra=contexto_extra,
                    use_shift_schedule=use_shift_schedule,
                    enable_cascade=enable_cascade,
                )
                st.session_state["active_plan"] = plan
                st.session_state["active_map_html"] = map_html
                st.session_state["active_plan_path"] = plan_path
                st.session_state["active_html_path"] = html_path
                status.update(
                    label=f"Ciclo completado: {plan.plan_id} ({plan.kpis.total_bikes_moved} bicis movidas)",
                    state="complete",
                    expanded=False,
                )
            except Exception as exc:
                status.update(label="Error durante el ciclo de despacho", state="error", expanded=True)
                st.exception(exc)

    # ==========================================================================
    # CUERPO PRINCIPAL · 3 PESTAÑAS
    # ==========================================================================
    st.title("SmartRebalance ZGZ · Panel de Despacho Operativo")

    active_plan = st.session_state.get("active_plan")
    active_map_html = st.session_state.get("active_map_html")
    active_plan_path = st.session_state.get("active_plan_path")
    active_html_path = st.session_state.get("active_html_path")

    fleet_history = load_fleet_history(output_dir)
    agent_decisions = load_agent_decisions()
    matching_decision = (
        find_matching_agent_decision(active_plan, agent_decisions)
        if active_plan is not None
        else None
    )
    model_metadata = load_model_metadata()

    tab_dispatch, tab_fleet, tab_audit = st.tabs(
        ["🗺️ Despacho y Mapa", "🚐 Flota y Turnos (8 h)", "📊 Auditoría y LLMOps"]
    )

    with tab_dispatch:
        render_dispatch_view(
            plan=active_plan,
            map_html=active_map_html,
            plan_path=active_plan_path,
            html_path=active_html_path,
            agent_record=matching_decision,
        )

    with tab_fleet:
        render_fleet_view(plan=active_plan)

    with tab_audit:
        render_audit_view(
            fleet_history=fleet_history,
            agent_decisions=agent_decisions,
            model_metadata=model_metadata,
        )


if __name__ == "__main__":
    main()