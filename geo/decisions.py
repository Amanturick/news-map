# -*- coding: utf-8 -*-
"""Журнал решений гео-модуля: кто/что/почему был выбран (JSONL)."""
import json
import os
from datetime import datetime, timezone

LOG_PATH = os.environ.get("GEO_DECISIONS", "geo_decisions.jsonl")


def log(text: str, candidates: list[dict], chosen: dict | None,
        confidence: float, used_llm: bool):
    """Одна запись на вызов resolve(). Ошибки журнала не должны ронять сборку."""
    try:
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "text": text[:200],
            "candidates": candidates[:5],
            "chosen": chosen,
            "confidence": round(confidence, 3),
            "llm": used_llm,
        }
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass