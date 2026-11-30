"""CLI para ejecutar el agente autónomo de tau_mode desde consola."""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent.graph import decidir_tau


def _default_now_iso() -> str:
    """Devuelve la fecha y hora actual en Europe/Madrid (con respaldo de zona local)."""
    try:
        tz = ZoneInfo("Europe/Madrid")
        return datetime.now(tz).isoformat(timespec="seconds")
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_args() -> argparse.Namespace:
    root_dir = Path(__file__).resolve().parents[2]

    parser = argparse.ArgumentParser(
        description="Ejecuta el agente LLM autónomo para decidir tau_mode en SmartRebalance ZGZ."
    )
    parser.add_argument(
        "--timestamp",
        type=str,
        default=_default_now_iso(),
        help="Timestamp ISO objetivo (por defecto: hora actual en Europe/Madrid).",
    )
    parser.add_argument(
        "--predictions-path",
        type=Path,
        default=root_dir / "data" / "predictions" / "predictions_lgbm.parquet",
        help="Ruta al parquet de predicciones de LightGBM.",
    )
    parser.add_argument(
        "--contexto",
        type=str,
        default="Sin incidencias especiales reportadas en Zaragoza.",
        help="Contexto operativo adicional (eventos, cortes, alertas).",
    )
    parser.add_argument(
        "--log-path",
        type=Path,
        default=root_dir / "logs" / "agent_decisions.jsonl",
        help="Ruta del archivo JSONL para trazabilidad LLMOps.",
    )
    parser.add_argument(
        "--no-log",
        action="store_true",
        help="Si se indica, no persiste la decisión en el archivo JSONL.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Muestra logs informativos en stderr durante la ejecución.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    log_path = None if args.no_log else args.log_path
    resultado = decidir_tau(
        timestamp_iso=args.timestamp,
        predictions_path=args.predictions_path,
        contexto_extra=args.contexto,
        log_path=log_path,
    )
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()