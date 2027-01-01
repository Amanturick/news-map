# -*- coding: utf-8 -*-
"""Геолокация происшествий — самостоятельный модуль.

Публичный интерфейс:
    from geo import resolve, Directory
    result = resolve(text, source_local=False)   # -> GeoResult | None

GeoResult: lat, lng, district, name, confidence (0..1), reasons, used_llm.
Возвращает None, если место определить не удалось (уверенность ниже порога).

Старый алгоритм (collect.geocode) сохранён и не тронут; новый модуль
подключается в collect.py флагом GEO_MODULE=1.
"""
import os
from dataclasses import dataclass

from .directory import Directory
from .candidates import extract
from .ranker import rank
from . import llm, decisions

CONFIDENCE_THRESHOLD = float(os.environ.get("GEO_THRESHOLD", "0.45"))
# Префиксы чужих топонимов: «красноярка» не должна ловиться в «красноярца».
DENY_PREFIXES = ("красн", "тюмен", "кург", "перм", "челябин", "шадр",
                 "оренбург", "ростов", "воронеж", "омск", "тобольск", "урал")

_directory: Directory | None = None


def directory() -> Directory:
    global _directory
    if _directory is None:
        _directory = Directory()
    return _directory


@dataclass(frozen=True)
class GeoResult:
    lat: float
    lng: float
    district: str | None
    name: str
    confidence: float
    reasons: list
    used_llm: bool = False


def resolve(text: str, source_local: bool = False) -> GeoResult | None:
    """Определить место происшествия в тексте. None — если не уверен."""
    d = directory()
    candidates = extract(text, d)
    # Отсеиваем stems чужих топонимов (краснояр* -> красноярка и т.п.)
    candidates = [c for c in candidates
                  if not any(c.entry_name.startswith(p) for p in DENY_PREFIXES)]
    if not candidates:
        decisions.log(text, [], None, 0.0, False)
        return None

    ranked = rank(candidates, text, source_local)
    used_llm = False

    # Неоднозначность: два кандидата с близкой уверенностью — спрашиваем LLM.
    if len(ranked) > 1 and ranked[0].confidence - ranked[1].confidence < 0.08:
        names = [r.candidate.entry_name for r in ranked[:3]]
        pick = llm.disambiguate(text, names)
        if pick:
            for r in ranked:
                if r.candidate.entry_name == pick:
                    ranked.remove(r)
                    ranked.insert(0, r)
                    r.reasons.append("выбор LLM")
                    used_llm = True
                    break

    top = ranked[0]
    if top.confidence < CONFIDENCE_THRESHOLD:
        decisions.log(text, [{"name": r.candidate.entry_name, "conf": r.confidence}
                             for r in ranked], None, top.confidence, used_llm)
        return None

    c = top.candidate
    decisions.log(text,
                  [{"name": r.candidate.entry_name, "conf": round(r.confidence, 2),
                    "method": r.candidate.method} for r in ranked],
                  {"name": c.entry_name, "lat": c.lat, "lng": c.lng},
                  top.confidence, used_llm)
    return GeoResult(c.lat, c.lng, c.district, c.entry_name,
                     top.confidence, top.reasons, used_llm)