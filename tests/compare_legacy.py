# -*- coding: utf-8 -*-
"""Сравнение нового гео-модуля со старым алгоритмом на реальном data.json.

Запуск: python tests/compare_legacy.py
Старый алгоритм НЕ удалён — это эталон для сверки до переключения GEO_MODULE=1.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("GEO_NER", "0")

import collect  # noqa: E402
import geo      # noqa: E402


def near(a, b, tol=0.02):  # ~2 км
    if a is None or b is None:
        return a is b
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def main():
    with open("data.json", encoding="utf-8") as f:
        data = json.load(f)

    agree = only_old = only_new = both_none = diff = 0
    diffs = []
    for e in data["events"]:
        low = (e["title"] + " " + e.get("text", "")).lower()
        old = collect.geocode(low)[0]
        new_res = geo.resolve(low)
        new = (new_res.lat, new_res.lng) if new_res else None

        if old is None and new is None:
            both_none += 1
        elif old and new and near(old, new):
            agree += 1
        elif old and not new:
            only_old += 1
        elif new and not old:
            only_new += 1
        else:
            diff += 1
            diffs.append((e["title"][:60], old, new,
                          new_res.name if new_res else None,
                          round(new_res.confidence, 2) if new_res else None))

    total = len(data["events"])
    print(f"Всего событий: {total}")
    print(f"  совпали:            {agree}")
    print(f"  оба без места:      {both_none}")
    print(f"  только старый:      {only_old}")
    print(f"  только новый:       {only_new}")
    print(f"  разные координаты:  {diff}")
    if diffs:
        print("\nРасхождения (старые -> новые):")
        for t, o, n, name, conf in diffs[:20]:
            print(f"  {t}\n    старый: {o}  новый: {n} ({name}, conf={conf})")


if __name__ == "__main__":
    main()