# -*- coding: utf-8 -*-
"""Локальная LLM как ДОПОЛНИТЕЛЬНЫЙ механизм разрешения неоднозначностей.

Используется только когда несколько кандидатовhave близкую уверенность и
нужно выбрать один. Если локальной LLM нет (Ollama не запущена) — молча
возвращаем None, основной алгоритм работает без неё.
"""
import json
import os
import urllib.request

OLLAMA_URL = os.environ.get("GEO_LLM_URL", "http://127.0.0.1:11434/api/generate")
MODEL = os.environ.get("GEO_LLM_MODEL", "qwen2.5:3b")
TIMEOUT = float(os.environ.get("GEO_LLM_TIMEOUT", "20"))


def available() -> bool:
    """Есть ли локальная LLM (быстрая проверка /api/tags)."""
    try:
        req = urllib.request.Request(OLLAMA_URL.replace("/generate", "/tags"))
        with urllib.request.urlopen(req, timeout=3) as r:
            json.load(r)
        return True
    except Exception:
        return False


def disambiguate(text: str, names: list[str]) -> str | None:
    """Пусть локальная LLM выберет одно имя из списка. None — отказ/нет модели."""
    if not names:
        return None
    prompt = (
        "Ты выбираешь место происшествия в Свердловской области для карты. "
        "Прочитай новость и верни ТОЛЬКО одно название из списка, которое "
        "лучше всего описывает МЕСТО СОБЫТИЯ (не место жительства людей, "
        "не организацию). Если ни одно не подходит — верни слово «нет».\n\n"
        f"Новость: {text[:600]}\nСписок: {', '.join(names)}\nОтвет:"
    )
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0}}).encode()
    try:
        req = urllib.request.Request(OLLAMA_URL, data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            answer = json.load(r).get("response", "").strip().lower()
    except Exception:
        return None
    for name in names:
        if name.lower() in answer:
            return name
    return None