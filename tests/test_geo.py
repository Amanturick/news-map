# -*- coding: utf-8 -*-
"""Автотесты гео-модуля. Запуск: python -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("GEO_NER", "0")  # в тестах NER не обязателен

import geo  # noqa: E402


class TestResolve(unittest.TestCase):
    def assertNear(self, res, lat, lng, msg):
        self.assertIsNotNone(res, msg + ": место не определено")
        self.assertAlmostEqual(res.lat, lat, delta=0.05, msg=msg)
        self.assertAlmostEqual(res.lng, lng, delta=0.05, msg=msg)

    def test_village_nikolo(self):
        r = geo.resolve("В Николо-Павловском столкнулись две машины")
        self.assertNear(r, 57.7866, 60.0523, "Николо-Павловское")

    def test_village_shaidurovo(self):
        r = geo.resolve("Пожар в Шайдурове, погиб человек")
        self.assertNear(r, 56.6193, 60.892, "Шайдурово")

    def test_koltsovo_not_krasnoyarka(self):
        # Баг старого алгоритма: «красноярца» ловилось как деревня Красноярка
        r = geo.resolve("В Кольцово задержали красноярца, которого разыскивали")
        self.assertNear(r, 56.820, 60.790, "Кольцово")

    def test_tyumen_filtered(self):
        r = geo.resolve("Тюменские чиновники подстраховали свои отпуска")
        self.assertIsNone(r, "новость из Тюмени не должна попадать на карту")

    def test_kurgan_filtered(self):
        r = geo.resolve("В Кургане сгорел склад маркетплейса")
        self.assertIsNone(r, "новость из Кургана не должна попадать на карту")

    def test_kamyshlov(self):
        r = geo.resolve("В Камышлове эвакуировали людей из общежития")
        self.assertNear(r, 56.846, 62.712, "Камышлов")

    def test_berезовский(self):
        r = geo.resolve("В Березовском два погибших при пожаре")
        self.assertNear(r, 56.900, 60.800, "Березовский")

    def test_ekaterinburg_district(self):
        r = geo.resolve("ДТП со скорой в Академическом")
        self.assertIsNotNone(r)
        self.assertEqual(r.district, "Академический")

    def test_no_place(self):
        r = geo.resolve("Мошенники обманывают соискателей через блокировку iPhone")
        # без внятного места уверенности ниже порога либо это центр города —
        # главное, чтобы не было мусора за пределами области
        if r is not None:
            self.assertLess(abs(r.lat - 56.84), 1.5)
            self.assertLess(abs(r.lng - 60.6), 1.5)

    def test_confidence_range(self):
        r = geo.resolve("Авария в Пышме")
        self.assertIsNotNone(r)
        self.assertGreaterEqual(r.confidence, 0.0)
        self.assertLessEqual(r.confidence, 1.0)

    def test_district_accuracy(self):
        # только район — случайную точку не ставим
        r = geo.resolve("Пожар в Уралмаше, эвакуировали жителей")
        self.assertIsNotNone(r)
        self.assertEqual(r.accuracy, "district")
        self.assertIsNone(r.lat)
        self.assertEqual(r.district, "Орджоникидзевский")
        self.assertEqual(r.coordinates, None)

    def test_approximate_accuracy(self):
        r = geo.resolve("Авария в Пышме, без электроэнергии")
        self.assertIsNotNone(r)
        self.assertEqual(r.accuracy, "approximate")
        self.assertIsNotNone(r.lat)

    def test_exact_house_number(self):
        # exact требует Nominatim; без сети допустим approximate
        r = geo.resolve("ДТП на улице Малышева, 22")
        self.assertIsNotNone(r)
        self.assertIn(r.accuracy, ("exact", "approximate"))
        if r.accuracy == "exact":
            # Малышева 22 — Ленинский район, центр (~56.83, 60.59)
            self.assertAlmostEqual(r.lat, 56.83, delta=0.05)
            self.assertAlmostEqual(r.lng, 60.59, delta=0.05)

    def test_street_normalized(self):
        # падежи улиц нормализуются в именительный для Nominatim
        self.assertEqual(geo._nom_street("хмелевской"), "Хмелевская")
        self.assertEqual(geo._nom_street("урицкого"), "Урицкого")
        self.assertEqual(geo._nom_street("мальцева"), "Мальцева")


if __name__ == "__main__":
    unittest.main()