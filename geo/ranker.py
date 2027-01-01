# -*- coding: utf-8 -*-
"""Ранжирование кандидатов и оценка уверенности по контексту."""
from dataclasses import dataclass

from .candidates import Candidate
from .directory import CENTER
import math

# Слова-маркеры, что новость про наш регион / конкретный тип места.
REGION_MARKERS = {"свердловск", "свердловской", "область", "области", "екатеринбург",
                  "екатеринбурга", "под Екатеринбургом", "урал"}
# Маркеры «это не место события, а человек/организация» — понижаем уверенность.
PERSON_MARKERS = {"житель", "жительница", "школьник", "мошенник", "мошенники",
                  "чиновник", "чиновники", "водитель", "полицейский", "сотрудник"}


def _distance_km(lat: float, lng: float) -> float:
    dlat = (lat - CENTER[0]) * 111.0
    dlng = (lng - CENTER[1]) * 111.0 * math.cos(math.radians(CENTER[0]))
    return math.hypot(dlat, dlng)


@dataclass
class Ranked:
    candidate: Candidate
    confidence: float      # 0..1
    reasons: list[str]


def rank(candidates: list[Candidate], text: str, source_local: bool = False) -> list[Ranked]:
    """Возвращает кандидатов, отсортированных по убыванию уверенности."""
    low = text.lower()
    tokens = low.replace("«", " ").replace("»", " ").split()
    has_region = any(w in REGION_MARKERS for w in tokens)
    out: list[Ranked] = []

    for c in candidates:
        conf = c.score
        reasons = [f"метод={c.method}"]

        if c.preposition:
            conf += 0.05
            reasons.append(f"предлог «{c.preposition}»")
        if has_region:
            conf += 0.05
            reasons.append("регион-маркер")
        if source_local:
            conf += 0.03
            reasons.append("местный источник")
        if c.method == "fuzzy":
            conf -= 0.05
            reasons.append("нечёткое совпадение")

        # Кандидат внутри области — хорошо. Далеко за пределами — плохо.
        dist = _distance_km(c.lat, c.lng)
        if dist > 120:
            conf -= 0.4
            reasons.append(f"далеко от области ({dist:.0f} км)")
        elif dist > 80:
            conf -= 0.15
            reasons.append(f"за пределами города ({dist:.0f} км)")

        # Если в тексте есть маркер «человек/организация» без предлога места,
        # скорее всего это не место события — slight downgrade handled by caller.
        conf = max(0.0, min(1.0, conf))
        out.append(Ranked(c, conf, reasons))

    return sorted(out, key=lambda r: -r.confidence)