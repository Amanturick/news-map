# -*- coding: utf-8 -*-
"""Извлечение кандидатов-мест из текста: справочник + нечёткий поиск + NER."""
from dataclasses import dataclass, field

from .directory import Directory
from .tokens import Token, ner_locations


@dataclass
class Candidate:
    entry_name: str
    lat: float
    lng: float
    district: str | None
    method: str            # exact | stem | fuzzy | ner
    score: float           # базовая уверенность до учёта контекста (0..1)
    token: Token | None = None
    preposition: str | None = None   # предлог перед названием («в», «на», «около»…)


# Предлоги, после которых обычно идёт место происшествия.
PLACE_PREPS = {"в", "на", "около", "под", "у", "из", "с", "со", "по", "к", "возле", "рядом", "недалеко", "за"}


def _preposition_before(tokens: list[Token], i: int) -> str | None:
    if i == 0:
        return None
    prev = tokens[i - 1].lemma
    return prev if prev in PLACE_PREPS else None


# Прилагательные в начале названия («Красный», «Новый Завод») — без слова
# «деревня/село/посёлок» рядом это чаще всего не населённый пункт.
ADJ_FIRST = {"красный", "новый", "высокий", "далекий", "старый", "большой",
             "малый", "нижний", "верхний", "средний", "белый", "чёрный",
             "зеленый", "ленинский", "октябрьский", "серовский"}
SETTLEMENT_MARKERS = ("деревн", "село", "с.", "посёлок", "поселок", "пос.",
                      "заимк", "разъезд", "хутор", "слобод")


def _settlement_context(text: str) -> bool:
    t = text.lower()
    return any(m in t for m in SETTLEMENT_MARKERS)


def extract(text: str, directory: Directory, tokens: list[Token] | None = None) -> list[Candidate]:
    """Возвращает список кандидатов без дублей (по entry_name)."""
    if tokens is None:
        from .tokens import tokenize
        tokens = tokenize(text)

    found: dict[str, Candidate] = {}

    def add(cand: Candidate):
        old = found.get(cand.entry_name)
        if old is None or cand.score > old.score:
            found[cand.entry_name] = cand

    # 1) Точные и основы по леммам/словам
    for i, tok in enumerate(tokens):
        prep = _preposition_before(tokens, i)
        for key in (tok.lemma, tok.word):
            if len(key) < 4:
                continue
            for entry in directory.lookup(key):
                if entry.name == key:
                    method, base = "exact", 0.9
                else:
                    # основа: чем длиннее совпавшая часть, тем увереннее
                    method, base = "stem", 0.7 + min(0.15, len(key) * 0.01)
                add(Candidate(entry.name, entry.lat, entry.lng,
                              directory.district_of(entry.name),
                              method, base, tok, prep))

    # 2) Нечёткий поиск только для заглавных незнакомых слов (опечатки)
    known = set()
    for tok in tokens:
        for key in (tok.lemma, tok.word):
            if directory.lookup(key):
                known.add(tok.word)
    for i, tok in enumerate(tokens):
        if tok.word in known or len(tok.word) < 6 or not tok.capitalized \
           or tok.adjective:
            continue
        for entry in directory.fuzzy(tok.word, cutoff=90):
            add(Candidate(entry.name, entry.lat, entry.lng,
                          directory.district_of(entry.name), "fuzzy", 0.6, tok,
                          _preposition_before(tokens, i)))

    # 3) NER Natasha: добавляем кандидатов, которых нашли только именованные сущности
    for name, start, stop in ner_locations(text):
        key = name.lower()
        for entry in directory.lookup(key) or directory.fuzzy(key, cutoff=85):
            add(Candidate(entry.name, entry.lat, entry.lng,
                          directory.district_of(entry.name), "ner", 0.85, None, None))

    # Отсев прилагательных-названий без контекста населённого пункта
    if not _settlement_context(text):
        found = {k: c for k, c in found.items()
                 if k.split()[0] not in ADJ_FIRST}

    return sorted(found.values(), key=lambda c: -c.score)