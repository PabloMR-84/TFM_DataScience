from pathlib import Path
from agent import decidir_tau

res = decidir_tau(
    timestamp_iso="2026-11-22T08:59:56+01:00",
    predictions_path=Path("data/predictions/predictions_lgbm.parquet"),
    log_path=Path("logs/agent_decisions.jsonl"),
)
print(res["decision"])
