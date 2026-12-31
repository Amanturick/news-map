# -*- coding: utf-8 -*-
"""Генерирует settlements.py: все населённые пункты Свердловской области
из OpenStreetMap (Overpass). Ключи — основа слова + полная форма, чтобы
ловился любой падеж («в Николо-Павловском», «под Шайдурово» и т.п.)."""
import json, urllib.request, urllib.parse

QUERY = """
[out:json][timeout:180];
area["boundary"="administrative"]["name"="Свердловская область"]->.a;
(
  nwr["place"~"^(village|hamlet|settlement|town)$"]["name"](area.a);
);
out center tags;
"""

def fetch():
    data = urllib.parse.urlencode({"data": QUERY}).encode()
    req = urllib.request.Request("https://overpass-api.de/api/interpreter", data=data,
                                 headers={"User-Agent": "news-map-local/1.0"})
    with urllib.request.urlopen(req, timeout=200) as r:
        return json.load(r)

def main():
    j = fetch()
    places = {}
    for el in j["elements"]:
        name = (el.get("tags") or {}).get("name", "").strip()
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if not name or lat is None or lon is None:
            continue
        key = name.lower()
        places.setdefault(key, (round(lat, 4), round(lon, 4)))
        if len(name) > 5:
            places.setdefault(key[:-1], (round(lat, 4), round(lon, 4)))  # «...ское» -> «...ск»
            places.setdefault(key[:-2], (round(lat, 4), round(lon, 4)))
    items = sorted(places.items(), key=lambda kv: -len(kv[0]))
    with open("settlements.py", "w", encoding="utf-8") as f:
        f.write("# -*- coding: utf-8 -*-\n")
        f.write("# Автоматически из OpenStreetMap (Overpass). Не править вручную.\n")
        f.write("SETTLEMENTS = {\n")
        for k, (lat, lng) in items:
            f.write(f"    {json.dumps(k, ensure_ascii=False)}: ({lat}, {lng}),\n")
        f.write("}\n")
    print(f"OK: {len(items)} ключей, {len(places)} точек")

if __name__ == "__main__":
    main()