# -*- coding: utf-8 -*-
"""Токенизация и нормализация: razdel + леммы pymorphy3, опционально NER Natasha.

Все тяжёлые модели грузятся лениво и отключаются флагами, чтобы модуль
оставался рабочим даже без них (fallback на « голые » токены).
"""
import os
from dataclasses import dataclass

USE_NER = os.environ.get("GEO_NER", "1") == "1"

_lemmatizer = None
_ner = None


@dataclass(frozen=True)
class Token:
    word: str        # исходное слово (нижний регистр)
    lemma: str       # нормальная форма (pymorphy3), при недоступности = word
    start: int
    stop: int
    capitalized: bool = False   # было с заглавной в исходном тексте
    adjective: bool = False     # прилагательное — не кандидат в названия


def _morph():
    global _lemmatizer
    if _lemmatizer is None:
        from pymorphy3 import MorphAnalyzer
        _lemmatizer = MorphAnalyzer()
    return _lemmatizer


def _ner_tagger():
    global _ner
    if _ner is None:
        from natasha import Segmenter, NewsNERTagger, Doc
        seg = Segmenter()
        ner = NewsNERTagger()
        seg.initialize()
        ner.initialize()
        _ner = (seg, ner)
    return _ner


def tokenize(text: str) -> list[Token]:
    """Слова текста с леммами. Границы — по razdel."""
    from razdel import tokenize as razdel_tokenize
    morph = _morph()
    out = []
    for tok in razdel_tokenize(text):
        w = tok.text.lower().strip("«»\"'()—-,.!?;:")
        if not w or not any(c.isalpha() for c in w):
            continue
        lemma = w
        adjective = False
        try:
            parsed = morph.parse(w)[0]
            lemma = parsed.normal_form
            adjective = str(parsed.tag).split(",")[0].startswith("ADJ")
        except Exception:
            pass
        out.append(Token(w, lemma, tok.start, tok.stop,
                         capitalized=tok.text[:1].isupper(), adjective=adjective))
    return out


def ner_locations(text: str) -> list[tuple[str, int, int]]:
    """Именованные сущности типа LOC из Natasha (названия населённых пунктов).

    Пустой список, если Natasha недоступна или GEO_NER=0.
    """
    if not USE_NER:
        return []
    try:
        seg, ner = _ner_tagger()
        doc = Doc(text)
        doc.segment(seg)
        doc.tag_ner(ner)
        return [(span.text, span.start, span.stop)
                for span in doc.spans if span.type == "LOC"]
    except Exception:
        return []