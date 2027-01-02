# -*- coding: utf-8 -*-
"""Сборщик происшествий Екатеринбурга из RSS лент. Результат -> data.json"""
import json, math, os, re, html, hashlib, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
from settlements import SETTLEMENTS  # ~4400 населённых пунктов области из OSM

# Новый гео-модуль включается флагом GEO_MODULE=1; по умолчанию — старый алгоритм.
USE_GEO = os.environ.get("GEO_MODULE") == "1"
if USE_GEO:
    import geo as geo_mod

UA = {"User-Agent": "Mozilla/5.0 (news-map/1.0)"}

def gn(q):  # Google News RSS, последние 7 дней
    return ("https://news.google.com/rss/search?q=" +
            urllib.parse.quote(q + " when:7d") + "&hl=ru&gl=RU&ceid=RU:ru")

FEEDS = [
    ("66.ru", "https://66.ru/rss/", True),           # местный источник
    ("URA.RU", "https://ura.news/rss", False),       # федеральный -> региональный фильтр
    ("Google:ДТП", gn("Екатеринбург ДТП"), True),
    ("Google:Пожары", gn("Екатеринбург пожар"), True),
    ("Google:Криминал", gn("Екатеринбург кража OR грабеж OR мошенник OR избиение"), True),
    ("Google:Аварии", gn("Свердловская область авария OR прорыв OR отключение"), True),
    ("Google:Тревоги", gn("Екатеринбург сирена OR ракетная OR беспилотная опасность"), True),
]

REGION_WORDS = ["екатеринбург", "свердловск", "свердловская", "свердловчан", "заураль",
                "нижний тагил", "первоуральск", "верхняя салда", "серов", "тавда",
                "артемовск", "лесной", "полевский", "ирбит", "каменск-уральск", "кушва"]

#关键词 -> категория
CATEGORIES = [
    ("пожар",   ["пожар", "огонь", "горит", "сгорел", "сгор", "возгоран", "очаг", "дым"]),
    ("дтп",     ["дтп", "дорожно-транспортн", "столкновение", "сбил", "наезд", "наехал на"]),
    ("криминал",["убил", "убийств", "похитил", "украли", "украст", "кража", "грабеж", "граб", "мошенник",
                 "избил", "задержал", "подозреваем", "ножом", "напал", "изнасилов", "угнал", "экстремизм", "наркорас"]),
    ("аварии",  ["авари", "прорыв", "отключени", "без отопления", "без воды", "без света", "обрушен",
                 "поток", "разлив"]),
    ("тревога", ["ракетная опасность", "беспилотная опасность", "план «ковер»", "план ковер", "сирена",
                 "воздушная тревога", "режим опасности", "угроза атаки", "бпла"]),
]
STOP_WORDS = ["рекорд", "цен", "скидк", "акци", "ярмарк", "распродаж", "планетари", "концерт",
              "фестивал", "выставк", "экскурс", "лотере", "розыгрыш",
              "гане", "киев", "украин", "конго", "сша", "китае", "игре", "транше", "фронте"]

# Приблизительные координаты. Ключи — основы слов, чтобы ловились все падежи:
# "салд" найдёт и "Салда", и "Салде", и "Салду" и т.п.
PLACES = {
    # Екатеринбург: районы, улицы, ориентиры
    "1905": (56.8394, 60.5977),
    "киров": (56.808, 60.665),          # Кировский район / ул. Кирова
    "ленинск": (56.823, 60.575),        # Ленинский район
    "октябрьск": (56.819, 60.554),      # Октябрьский район
    "уктус": (56.860, 60.560),
    "амуровц": (56.795, 60.600), "амур": (56.795, 60.600),
    "уралмаш": (56.894, 60.650),
    "харпино": (56.879, 60.629),
    "эльмаш": (56.916, 60.596), "елмаш": (56.916, 60.596),
    "ботани": (56.903, 60.700),
    "шалашов": (56.897, 60.792),
    "чкала": (56.853, 60.684),
    "кольцов": (56.750, 60.800),        # аэропорт Кольцово / посёлок Кольцово
    "пулько": (56.920, 60.599),
    "солнечн": (56.755, 60.548),
    "академ": (56.760, 60.640),
    "алая": (56.755, 60.610),
    "майак": (56.835, 60.594),          # ул. Маяка
    "ленин": (56.833, 60.600),          # ул. Ленина
    "мальцева": (56.836, 60.596),
    "каролина": (56.830, 60.600),
    "вайнер": (56.834, 60.598),
    "партсъезд": (56.833, 60.613),
    "большакова": (56.829, 60.606),
    "белинск": (56.831, 60.607),
    "каталин": (56.826, 60.604),
    "катеринбург": (56.8389, 60.5975),  # все падежи слова
    # Города и районы Свердловской области
    "салд": (56.985, 59.945),           # Верхняя Салда
    "тагил": (57.910, 59.982),
    "первоураль": (56.908, 59.943),
    "серов": (57.660, 60.090),
    "тавд": (57.880, 61.440),
    "артёмов": (56.890, 61.300), "артемов": (56.890, 61.300),
    "лесн": (56.790, 59.760),
    "полевск": (57.080, 60.190),
    "ирбит": (57.660, 60.700),
    "кушв": (57.330, 60.640),
    "каменск": (56.410, 60.770),        # Каменск-Уральский
    # Ещё города и посёлки области (координаты приблизительные)
    "березовск": (56.900, 60.800),      # Берёзовский (город, СО) — коорд. Википедии
    "академическ": (56.785, 60.516),    # микрорайон Академический
    "сысер": (56.800, 60.050),          # Сысерть
    "качкан": (57.800, 60.550),         # Качканар
    "невьян": (56.790, 60.210),         # Невьянск
    "алапаев": (57.850, 60.100),        # Алапаевск
    "камышл": (56.846, 62.712),          # Камышлов (Тюменская обл.)
    "пышм": (56.720, 60.150),           # Пышма
    "талиц": (57.850, 60.050),          # Талица
    "московская горка": (56.822, 60.570),
    "верхнепышминск": (56.720, 60.150),  # Верхнепышминский район (центр — Пышма)
    "сортот": (56.885, 60.640),          # Старая/Новая Сортировка (приблизительно)
    "объездн": (56.840, 60.720),         # Объездная (восточная хорда, приблизительно)
    "кольцов": (56.820, 60.790),         # Кольцово (посёлок у аэропорта)
    "екатеринбург": (56.8389, 60.5975),
    "сортиров": (56.8724, 60.5286),      # Историческая Сортировка
}

# Микрорайон/улица -> внутригородской район Екатеринбурга (по Википедии).
# Центральные улицы поделены между 5 районами — там район не проставляем.
DIST = {
    "академическ": "Академический", "лиственн": "Академический",
    "хрустальн": "Верх-Исетский", "перегон": "Верх-Исетский",
    "заречн": "Верх-Исетский",
    "вокзальн": "Железнодорожный", "горнозаводск": "Железнодорожный", "сортот": "Железнодорожный",
    "палкино": "Железнодорожный", "сортировк": "Железнодорожный", "сортиров": "Железнодорожный",
    "втуз": "Кировский", "изоплит": "Кировский", "калиновск": "Кировский",
    "жби": "Кировский", "комсомольск": "Кировский", "пионерск": "Кировский",
    "шарташ": "Кировский",
    "московская горка": "Ленинский",
    "кольцов": None, "компрессорн": "Октябрьский",
    "малый исток": "Октябрьский", "парковый": "Октябрьский",
    "синие камни": "Октябрьский", "глубокое": "Октябрьский", "мостовка": "Октябрьский",
    "уралмаш": "Орджоникидзевский", "эльмаш": "Орджоникидзевский",
    "елмаш": "Орджоникидзевский", "козловск": "Орджоникидзевский", "ягодн": "Орджоникидзевский",
    "ботани": "Чкаловский", "вторчермет": "Чкаловский", "елизавет": "Чкаловский",
    "нижне-исетск": "Чкаловский", "рудный": "Чкаловский", "уктус": "Чкаловский",
    "химмаш": "Чкаловский", "приисков": "Чкаловский", "чкала": "Чкаловский",
}

# Топонимы ЧУЖих регионов/стран. Новость про них НЕ ставим на карту Екатеринбурга,
# если в тексте нет упоминания нашего региона (Екатеринбург, Свердловская область...).
# Исключение-ловушка: "Тюменский тракт" — это улица в Екатеринбурге, см. main().
OUT_WORDS = ["курган", "тюмен", "перм", "челябин", "оренбур", "ростов", "воронеж", "краснояр",
             "самар", "москв", "петербург", "питер", "новосибир", "омск", "уфе",
             "уфу", "уфа", "белгород", "казан", "саратов", "липецк", "башкир"]

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()

def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()

def parse_rss(raw, source):
    root = ET.fromstring(raw)
    items = []
    # RSS 2.0 и 0.92: ищем любые <item>
    for it in root.iter("item"):
        def tag(name):
            el = it.find(name)
            return (el.text or "").strip() if el is not None and el.text else ""
        title = strip_tags(tag("title"))
        # Google News: источник в конце заголовка через " - "
        src = source
        if src.startswith("Google:") and " - " in title:
            title, _, src = title.rpartition(" - ")
            src = src.strip() or source
        desc = strip_tags(tag("description"))
        link = tag("link")
        pub = tag("pubDate")
        dt = None
        if pub:
            try:
                dt = parsedate_to_datetime(pub)
            except Exception:
                dt = None
        if not dt:
            dt = datetime.now(timezone.utc)
        items.append({"source": source, "title": title, "text": desc,
                      "url": link, "date": dt.astimezone(timezone(timedelta(hours=5))).isoformat()})
    return items

def categorize(text):
    t = text.lower()
    for cat, words in CATEGORIES:
        if any(w in t for w in words):
            return cat
    return None

def is_noise(text):
    t = text.lower()
    return any(w in t for w in STOP_WORDS)

def geocode(text):
    """Возвращает ((lat, lng) или None, район или None)."""
    t = text.lower()
    def hit(key):  # ключ только на границе слова, иначе «луч» ловится в «включая»
        return re.search(r"(?<![\w-])" + re.escape(key), t) is not None
    best, best_len, best_key = None, 0, None
    for place, (lat, lng) in PLACES.items():
        if hit(place) and len(place) > best_len:
            best, best_len, best_key = (lat, lng), len(place), place
    for place, (lat, lng) in SETTLEMENTS.items():
        # Stem, совпадающий с началом чужого топонима (краснояр→красноярца,
        # тюменск→тюменские), пропускаем — это не наш населённый пункт.
        if any(place.startswith(w) or w.startswith(place) for w in OUT_WORDS):
            continue
        if hit(place) and len(place) > best_len:
            best, best_len, best_key = (lat, lng), len(place), place
    district = DIST.get(best_key) if best_key else None
    return best, district

# ── Внешний геокодер Nominatim (OpenStreetMap), бесплатно, ~1 запрос/сек ──
# Ловит из текста улицы, посёлки, деревни, сёла, трассы и тракты и ищет их
# в пределах Свердловской области.
NOM_LIMIT = {"calls": 60}   # максимум запросов за один прогон
PLACE_RE = re.compile(
    r"(?:улиц\w+|ул\.|посёлк\w+|пос\w*|деревн\w+|село|с\.|сёл\w+"
    r"|трасс\w+|тракт\w+|шоссе|переулк\w+|пер\.)"
    r"\s+[«\"]?([А-ЯЁЁ][а-яё-]{2,})")

def nom_search(text, cache):
    m = PLACE_RE.search(text)
    if not m:
        return None
    query = f"{m.group(1)} Свердловская область"
    if query in cache:
        return tuple(cache[query])
    if NOM_LIMIT["calls"] <= 0:
        return None
    NOM_LIMIT["calls"] -= 1
    time.sleep(1.1)  # вежливый лимит Nominatim
    try:
        url = ("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": query, "format": "json", "limit": 1,
            "viewbox": "58.5,59.6,63.2,56.0", "countrycodes": "ru"}))
        req = urllib.request.Request(url, headers={"User-Agent": "news-map-local/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
        if data:
            lat, lng = float(data[0]["lat"]), float(data[0]["lon"])
            cache[query] = [lat, lng]
            return (lat, lng)
    except Exception:
        pass
    return None

# Трассы вида «Екатеринбург — Курган», «Тюмень — Ханты-Мансийск» и т.п.:
# если в тексте про дорогу названы два+ известных города — точка посередине.
HW_CITIES = {
    "екатеринбург": (56.8389, 60.5975),
    "курган": (55.44, 65.34),
    "тюмен": (57.15, 65.53),
    "шадринск": (56.08, 63.64),
    "тавд": (57.88, 61.44),
    "тагил": (57.91, 59.98),
    "серов": (57.66, 60.09),
    "кушв": (57.33, 60.64),
    "ирбит": (57.66, 60.70),
    "каменск": (56.41, 60.77),
    "ханты": (61.00, 69.00),
    "первоураль": (56.908, 59.943),
}
def highway_point(low):
    if not re.search(r"трасс|дорог|магистрал|тракт|между", low):
        return None
    found = [c for name, c in HW_CITIES.items() if name in low]
    if len(found) < 2:
        return None
    return (sum(l for l, _ in found) / len(found),
            sum(g for _, g in found) / len(found))

# ── Километры трасс и ЕКАД ──
EKAD_R = 0.22          # радиус кольца ЕКАД в градусах (~24 км)
EKAD_CIRC = 153        # примерная длина кольца, км
CENTER = (56.8389, 60.5975)

def ring_point(seed):
    """Точка на кольце ЕКАД; угол берётся из хеша заголовка, чтобы события не слипались."""
    h = int(hashlib.md5(seed.encode()).hexdigest()[:8], 16)
    ang = (h % 3600) / 3600 * 2 * math.pi
    return ekad_at(ang)

def ekad_at(ang):
    lat = CENTER[0] + EKAD_R * math.sin(ang)
    lng = CENTER[1] + EKAD_R * math.cos(ang) / math.cos(math.radians(CENTER[0]))
    return (lat, lng)

ROAD_RE = re.compile(r"трасс|тракт|шоссе|дорог|магистрал|екад")
KM_RE = re.compile(r"(\d{1,3})\s*(?:-\S{1,2})?\s*(?:километ|км)")

def km_point(low, seed):
    """'19-й километр Серовского тракта' -> точка в 19 км от города в сторону Серова.
       'ЕКАД' без километра -> точка на кольце (разнесённая по дуге)."""
    if not ROAD_RE.search(low):
        return None
    m = KM_RE.search(low)
    if "екад" in low:
        if m:
            n = int(m.group(1)) % EKAD_CIRC
            return ekad_at(n / EKAD_CIRC * 2 * math.pi)
        return ring_point(seed)
    if not m:
        return None
    n = int(m.group(1))
    if n < 1 or n > 400:
        return None
    cities = [c for name, c in HW_CITIES.items() if name in low and name != "екатеринбург"]
    if not cities:
        return None
    clat, clng = cities[0]
    dlat, dlng = clat - CENTER[0], clng - CENTER[1]
    norm = math.hypot(dlat, dlng)
    if norm == 0:
        return None
    uy, ux = dlat / norm, dlng / norm
    return (CENTER[0] + uy * n / 111.0,
            CENTER[1] + ux * n / (111.0 * math.cos(math.radians(CENTER[0]))))

def main():
    seen, events = set(), []
    failed = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    NOM_LIMIT["calls"] = 60
    try:
        with open("geocache.json", encoding="utf-8") as f:
            gcache = json.load(f)
    except (FileNotFoundError, ValueError):
        gcache = {}
    for source, url, local in FEEDS:
        try:
            items = parse_rss(fetch(url), source)
        except Exception as e:
            failed += 1
            print(f"[!] {source}: {e}")
            continue
        for it in items:
            full = f"{it['title']} {it['text']}"
            low = full.lower()
            # "Тюменский тракт" — улица внутри Екатеринбурга, не Тюмень
            low = (low.replace("тюменский тракт", "екатеринбург тракт")
                      .replace("тюменском тракте", "екатеринбургском тракте"))
            key = hashlib.md5(it["title"].lower().encode()).hexdigest()
            if key in seen or is_noise(full):
                continue
            cat = categorize(full)
            if not cat:
                continue
            # Чужой топоним без нашего региона — пропускаем
            ours = any(w in low for w in REGION_WORDS) or geocode(low)[0] is not None
            if any(w in low for w in OUT_WORDS) and not ours:
                continue
            if not local and not ours:
                continue
            seen.add(key)
            # Трасса Р-354 (Екатеринбург — Шадринск — Курган): точка на трассе
            # северо-восточнее города, конкретное место неизвестно
            road_flag = "settlement"
            if "р-354" in low:
                latlng, district = (56.95, 60.70), None
                road_flag = "road"
            else:
                km = km_point(low, it["title"])
                if km:
                    latlng, district = km, None
                    road_flag = "road"
                else:
                    hw = highway_point(low)
                    if hw:
                        latlng, district = hw, None
                        road_flag = "road"
                    else:
                        res = geo_mod.resolve(low, source_local=local) if USE_GEO else None
                        if res:
                            latlng, district = (res.lat, res.lng), res.district
                        else:
                            latlng, district = geocode(low)
                            if not latlng:
                                latlng = nom_search(low, gcache)
            if res and USE_GEO:
                it.update(cat=cat, **res.to_event_fields())
            elif latlng:
                it.update(lat=round(latlng[0], 5), lng=round(latlng[1], 5),
                          cat=cat, district=district,
                          location_type=road_flag,
                          accuracy="approximate",
                          location_name=None,
                          coordinates=[round(latlng[1], 5), round(latlng[0], 5)])
            else:
                # Место определить не удалось: в списке будет, на карте точки нет
                it.update(lat=None, lng=None, cat=cat, district=None,
                          location_type=None, accuracy=None,
                          location_name=None, coordinates=None)
            events.append(it)
    events.sort(key=lambda e: e["date"], reverse=True)
    events = events[:200]
    try:
        with open("data.json", encoding="utf-8") as f:
            prev_count = json.load(f).get("count", 0)
    except Exception:
        prev_count = 0
    if not events and os.path.exists("data.json"):
        print("Сети нет — оставляю прежние данные")
        return
    # Ленты частично легли и результат хуже прежнего (например, Google
    # отдаёт 503 датацентровым IP) — не затираем хорошие данные худшими.
    if failed >= 2 and prev_count and len(events) < prev_count * 0.6:
        print(f"Ошибок лент: {failed}, событий {len(events)} против прежних {prev_count} — оставляю прежние данные")
        return
    with open("geocache.json", "w", encoding="utf-8") as f:
        json.dump(gcache, f, ensure_ascii=False)
    out = {"updated": datetime.now(timezone.utc).isoformat(), "count": len(events), "events": events}
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    cats = {}
    for e in events:
        cats[e["cat"]] = cats.get(e["cat"], 0) + 1
    print(f"OK: {len(events)} событий за 7 дней. По категориям: {cats}")

if __name__ == "__main__":
    main()