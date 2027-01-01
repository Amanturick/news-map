# -*- coding: utf-8 -*-
"""Локальный географический справочник Екатеринбурга и Свердловской области.

Источники: settlements.py (все населённые пункты области из OpenStreetMap)
и ручной список крупных городов/районов. Единая точка доступа — Directory.
"""
from dataclasses import dataclass
from settlements import SETTLEMENTS

CENTER = (56.8389, 60.5975)  # Екатеринбург, для расчётов расстояний

# Ручной список: города, крупные населённые пункты, значимые места.
# Ключ — нормальная форма (именительный падеж), значения — координаты и район.
MANUAL = {
    "екатеринбург": (56.8389, 60.5975, None),
    "березовский": (56.900, 60.800, None),
    "верхняя салда": (56.905, 59.945, None),
    "первоуральск": (56.908, 59.943, None),
    "нижний тагил": (57.910, 59.983, None),
    "каменск-уральский": (56.415, 60.773, None),
    "каменске-уральский": (56.415, 60.773, None),  # лемма с «е» из pymorphy
    "верхняя салда": (56.905, 59.945, None),
    "салда": (56.905, 59.945, None),   # «в Верхней Салде» → лемма «салда»
    "артемовский": (57.340, 61.890, None),
    "исеть": (56.790, 60.760, None),
    "пышма": (56.720, 60.150, None),
    "кушва": (57.330, 60.640, None),
    "тавда": (57.880, 61.440, None),
    "серов": (57.660, 60.090, None),
    "ирбит": (57.660, 60.700, None),
    "качканар": (57.800, 60.550, None),
    "невьянск": (56.790, 60.210, None),
    "алапаевск": (57.850, 60.100, None),
    "камышлов": (56.846, 62.712, None),
    "кольцово": (56.820, 60.790, None),
    "сортировка": (56.8724, 60.5286, "Железнодорожный"),
    "академический": (56.785, 60.516, "Академический"),
}

# Микрорайон/район города -> внутрегородской район (как в DIST старого алгоритма).
DISTRICTS = {
    "академический": "Академический", "лиственн": "Академический",
    "хрустальн": "Верх-Исетский", "перегон": "Верх-Исетский", "заречн": "Верх-Исетский",
    "вокзальн": "Железнодорожный", "горнозаводск": "Железнодорожный",
    "палкино": "Железнодорожный", "сортировк": "Железнодорожный",
    "втуз": "Кировский", "изоплит": "Кировский", "калиновск": "Кировский",
    "жби": "Кировский", "комсомольск": "Кировский", "пионерск": "Кировский",
    "шарташ": "Кировский", "московская горка": "Ленинский",
    "компрессорн": "Октябрьский", "малый исток": "Октябрьский",
    "синие камни": "Октябрьский", "глубокое": "Октябрьский", "мостовка": "Октябрьский",
    "уралмаш": "Орджоникидзевский", "эльмаш": "Орджоникидзевский",
    "козловск": "Орджоникидзевский", "ягодн": "Орджоникидзевский",
}


@dataclass(frozen=True)
class Entry:
    name: str          # нормальная форма (ключ справочника)
    lat: float
    lng: float
    district: str | None = None


class Directory:
    """Справочник: точный поиск по имени/основе + нечёткий (RapidFuzz)."""

    def __init__(self):
        self.entries: dict[str, Entry] = {}
        for name, (lat, lng, district) in MANUAL.items():
            self.entries[name] = Entry(name, lat, lng, district)
        for name, (lat, lng) in SETTLEMENTS.items():
            self.entries.setdefault(name, Entry(name, lat, lng, None))
        # индексы для ускорения: первая буква -> имена
        self._by_first: dict[str, list[str]] = {}
        for n in self.entries:
            self._by_first.setdefault(n[0], []).append(n)

    def lookup(self, word: str) -> list[Entry]:
        """Точные совпадения: равное имя, начало слова или общее начало основы."""
        out = []
        for name in self._by_first.get(word[0], ()):
            if name == word or (len(word) >= 4 and name.startswith(word)) \
               or (len(name) >= 4 and word.startswith(name)):
                out.append(self.entries[name])
        return out

    def fuzzy(self, word: str, limit: int = 5, cutoff: int = 88) -> list[Entry]:
        """Нечёткий поиск для опечаток: RapidFuzz WRatio по именам первой буквы."""
        from rapidfuzz import process
        names = self._by_first.get(word[0], ())
        if not names:
            return []
        hits = process.extract(word, list(names), limit=limit, score_cutoff=cutoff)
        return [self.entries[names[idx]] for _, _, idx in hits]

    def district_of(self, name: str) -> str | None:
        if name in DISTRICTS:
            return DISTRICTS[name]
        for key, dist in DISTRICTS.items():
            if name.startswith(key) or key.startswith(name):
                return dist
        return None