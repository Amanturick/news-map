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
import re
import json
import time
import urllib.request
import urllib.parse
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


# ── Улица + номер дома → точный адрес (Nominatim, с кэшем) ──
# Либо «улица Хмелевской, 5» (тип + имя), либо «Хмелевская, 5» (имя без типа).
# Именованные группы: street (имя улицы), num (номер дома).
HOUSE_TYPES = (r"(?:улица|ул\.|улиц\.|проспект|пр-т|просп\.|переулок|пер\."
               r"|шоссе|ш\.?|набережная|наб\.|тракт|бульвар|б-р|проезд|проезд\.)")
# Имя улицы не должно начинаться с типа улицы — иначе
# «улица Хмелевской» матчит имя как «улице Хмелевской».
HOUSE_NAME = r"[«\"]?(?P<street>[А-ЯЁа-яё][а-яё-]{2,}(?:[- ][А-ЯЁа-яё][а-яё-]+){0,3})[»\"]?"
HOUSE_NUM = r"[,.]?\s*(?:дом\s+|д\.?\s*)?(?P<num>\d{1,3})(?:\b|$)"
HOUSE_RE = re.compile(r"(?:" + HOUSE_TYPES + r"\s+)?"
                      + HOUSE_NAME + HOUSE_NUM)
_house_cache: dict[str, list] = {}
_STREET_CACHE: dict[str, str] = {}

# Известные улицы Екатеринбурга: ключ — лемма (pymorphy, «ё»→«е»), значение —
# нормальная форма для запроса Nominatim.
STREET_NOM = {
    "хмелевский": "Хмелевская", "мальцев": "Мальцева", "байкалов": "Байкалова",
    "космонавт": "Космонавтов", "ленин": "Ленина", "малинов": "Малинова",
    "хохлов": "Хохлова", "режимов": "Режимовой", "режатский": "Режатская",
    "таллинский": "Таллинская", "яльцинский": "Яльцинская", "фрунзенский": "Фрунзенская",
    "либкнехт": "Карла Либкнехта", "пионерский": "Пионерская",
    "гагарин": "Гагарина", "колмоговский": "Колмоговская", "сакла": "Сакла",
    "кузнецов": "Кузнецова", "урицкий": "Урицкого", "марта": "Восьмая Марта",
    "декабрист": "Декабристов", "машиностроитель": "Машиностроителей",
    "титулов": "Титулова", "монетный": "Монетная", "пальва": "Пальва",
}


def _nom_street(street: str) -> str:
    """Нормальная форма названия улицы для запроса в Nominatim.

    1) Словарь известных улиц (по лемме). 2) pymorphy3:
    - прилагательные: ж. род («хмелевской» -> «хмелевская»);
    - существительные-фамилии («улица мальцева») — если падеж не им.,
      возвращаем исходную форму с заглавной, иначе Nominatim не найдёт;
    - если лемма уже внутри формы («урицкого» -> «урицкий») — берём лемму.
    """
    if street in _STREET_CACHE:
        return _STREET_CACHE[street]
    low = street.lower().replace("ё", "е")
    nom = None
    base, tag = None, ""
    try:
        from pymorphy3 import MorphAnalyzer
        parsed = MorphAnalyzer().parse(low)
        if parsed:
            base = parsed[0].normal_form.replace("ё", "е")
            tag = str(parsed[0].tag)
    except Exception:
        base = None
    if base:
        nom = STREET_NOM.get(base)
        if nom is None:
            is_nom = ",nomn" in tag or tag.endswith("nomn")
            if tag.startswith("ADJF"):
                nom = base + "ая"
            elif "Surn" in tag and not is_nom:
                # фамильная улица в косвенном падеже: «улица мальцева» -> «Мальцева»
                nom = street.capitalize()
            elif base in low:
                nom = base
            else:
                nom = base
    if nom is None:
        nom = street.capitalize()
    nom = nom.capitalize()
    _STREET_CACHE[street] = nom
    return nom


def _geocode_address(street: str, num: str):
    """(lat, lng) точного адреса или None; кэш в памяти, 1 запрос/сек."""
    key = f"{street}|{num}"
    if key in _house_cache:
        return _house_cache[key] or None
    try:
        url = ("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": f"{street} {num}, Екатеринбург", "format": "json", "limit": 1,
            "viewbox": "58.5,59.6,63.2,56.0", "countrycodes": "ru"}))
        req = urllib.request.Request(url, headers={"User-Agent": "news-map-local/1.0"})
        time.sleep(1.1)
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
        res = [float(data[0]["lat"]), float(data[0]["lon"])] if data else []
    except Exception:
        res = []
    _house_cache[key] = res
    return res or None


def _house_number(text: str):
    """(улица в нормальной форме, номер дома) или None."""
    low = text.lower()
    m = HOUSE_RE.search(low)
    if not m:
        return None
    street, num = m.group("street"), m.group("num")
    # regex мог захватить предлог/тип улицы как часть имени («дтп на улице
    # хмелевской») — оставляем последнее слово после такого префикса.
    street = re.split(r"(?:дтп |на |в |улице |ул\. |улиц\. |проспект |пр-т "
                      r"|просп\. |переулок |пер\. |шоссе |ш\. |набережной "
                      r"|наб\. |тракту |бульвару |б-ру |проезду |проезд\. )",
                      street)[-1]
    if len(street) < 3:
        return None
    return _nom_street(street), num


@dataclass(frozen=True)
class GeoResult:
    lat: float
    lng: float
    district: str | None
    name: str
    confidence: float
    reasons: list
    used_llm: bool = False
    # ── Трёхуровневая точность (ТЗ §3) ──
    accuracy: str = "approximate"        # exact | approximate | district
    location_type: str = "settlement"   # address | street | settlement | district
    location_name: str | None = None
    coordinates: list | None = None     # [lng, lat] — порядок GeoJSON!

    def to_event_fields(self):
        """Поля события для data.json (лат/лнг для совместимости со старым форматом)."""
        return {
            "lat": self.lat, "lng": self.lng,
            "district": self.district,
            "location_type": self.location_type,
            "accuracy": self.accuracy,
            "location_name": self.location_name,
            "coordinates": self.coordinates,
        }


def resolve(text: str, source_local: bool = False) -> GeoResult | None:
    """Определить место происшествия в тексте. None — если не уверен."""
    d = directory()

    # Улица + дом: точный адрес ищем у Nominatim, даже если справочник молчит
    house = _house_number(text)
    if house:
        addr = _geocode_address(house[0], house[1])
        if addr:
            decisions.log(text, [], {"name": f"{house[0]} {house[1]}", "accuracy": "exact"},
                          0.95, False)
            return GeoResult(addr[0], addr[1], None, f"{house[0]} {house[1]}",
                             0.95, ["адрес через Nominatim"], False,
                             accuracy="exact", location_type="address",
                             location_name=f"{house[0]} {house[1]}",
                             coordinates=[round(addr[1], 5), round(addr[0], 5)])

    candidates = extract(text, d)
    # Отсеиваем stems чужих топонимов (краснояр* -> красноярка и т.п.),
    # но НЕ трогаем настоящие районы (уралмаш начинается с «урал»).
    candidates = [c for c in candidates
                  if d.is_district(c.entry_name)
                  or not any(c.entry_name.startswith(p) for p in DENY_PREFIXES)]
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

    # ── Точность (ТЗ §3) ──
    # exact уже обработан выше (улица+дом); здесь — approximate/district
    accuracy, location_type = "approximate", "settlement"
    coords = [round(c.lng, 5), round(c.lat, 5)]
    if d.is_district(c.entry_name) and not house:
        accuracy, location_type = "district", "district"
        coords = None
    elif house:
        street, num = house
        addr = _geocode_address(street, num)
        if addr:
            accuracy, location_type = "exact", "address"
            coords = [round(addr[1], 5), round(addr[0], 5)]
        elif d.is_district(c.entry_name):
            accuracy, location_type = "district", "district"
            coords = None

    decisions.log(text,
                  [{"name": r.candidate.entry_name, "conf": round(r.confidence, 2),
                    "method": r.candidate.method} for r in ranked],
                  {"name": c.entry_name, "lat": c.lat, "lng": c.lng,
                   "accuracy": accuracy},
                  top.confidence, used_llm)
    lat, lng = (coords[1], coords[0]) if coords else (None, None)
    return GeoResult(lat, lng, c.district, c.entry_name,
                     top.confidence, top.reasons, used_llm,
                     accuracy=accuracy, location_type=location_type,
                     location_name=c.entry_name, coordinates=coords)