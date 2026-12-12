# Логика сопоставления. Итоговая оценка = 0.6 * описание + 0.25 * место + 0.15 * дата.
import csv
import json
import math
import re
from datetime import date
from pathlib import Path

import pymorphy3
from stop_words import get_stop_words

DATA = Path(__file__).parent / "data"
MIN_SCORE = 0.4

morph = pymorphy3.MorphAnalyzer()
STOP_WORDS = {w.replace("ё", "е") for w in get_stop_words("russian")}


# Приводит текст к нижнему регистру, убирает стоп-words и приводит каждое слово
# к начальной форме
def words(text):
    result = []
    for w in re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё", "е")):
        if w not in STOP_WORDS:
            result.append(morph.parse(w)[0].normal_form.replace("ё", "е"))
    return result


# словари: что может написать пользователь -> что хранится в базе
def make_dict(table):
    return {word: key for key, line in table.items() for word in words(line)}


TYPES = make_dict({
    "рюкзак": "рюкзак портфель",
    "сумка": "сумка сумочка барсетка",
    "кошелек": "кошелек портмоне бумажник",
    "телефон": "телефон смартфон мобильник айфон iphone самсунг samsung",
    "ключи": "ключ брелок связка",
    "наушники": "наушник airpods",
    "зонт": "зонт зонтик",
    "перчатки": "перчатка варежка",
    "шапка": "шапка кепка бейсболка",
    "шарф": "шарф платок",
    "очки": "очки",
    "ноутбук": "ноутбук ноут макбук macbook",
    "документы": "паспорт документ права удостоверение",
    "карта": "карта карточка тройка",
    "одежда": "куртка пуховик пальто толстовка свитер кофта",
    "термос": "термос термобутылка",
    "книга": "книга учебник тетрадь",
    "пакет": "пакет",
    "повербанк": "повербанк пауэрбанк павербанк",
    "часы": "часы",
})
COLORS = make_dict({
    "черный": "черный", "белый": "белый", "серый": "серый", "синий": "синий", "красный": "красный",
    "зеленый": "зеленый", "желтый": "желтый", "розовый": "розовый", "коричневый": "коричневый",
    "золотой": "золотой золотистый", "серебристый": "серебристый стальной",
})
BRANDS = {  # сырые слова в нижнем регистре, не начальные формы
    "apple": "Apple", "iphone": "Apple", "айфон": "Apple", "airpods": "Apple", "macbook": "Apple", "макбук": "Apple",
    "samsung": "Samsung", "самсунг": "Samsung", "xiaomi": "Xiaomi", "сяоми": "Xiaomi", "redmi": "Xiaomi",
    "sony": "Sony", "сони": "Sony", "jbl": "JBL", "джбл": "JBL", "nike": "Nike", "найк": "Nike",
    "adidas": "Adidas", "адидас": "Adidas", "puma": "Puma", "пума": "Puma", "lenovo": "Lenovo", "леново": "Lenovo",
    "casio": "Casio", "касио": "Casio", "toyota": "Toyota", "тойота": "Toyota", "swissgear": "Swissgear",
}
# вещь может храниться в базе под более общим типом, чем слово пользователя: здесь добавлять нечего


# Ищет в тексте пользователя тип вещи, цвета и бренд.
def parse_request(text):
    ws = words(text)
    raw = re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё", "е"))
    types = [TYPES[w] for w in ws if w in TYPES]
    brands = [BRANDS[w] for w in raw if w in BRANDS]
    return {"type": types[0] if types else None,
            "colors": {COLORS[w] for w in ws if w in COLORS},
            "brand": brands[0] if brands else None,
            "words": set(ws)}


# данные
STATIONS = {s["name"]: s for s in json.loads((DATA / "stations.json").read_text(encoding="utf-8"))}
with open(DATA / "found_items.csv", encoding="utf-8-sig") as f:
    ITEMS = list(csv.DictReader(f))
for it in ITEMS:
    it["colors"] = [c for c in it["colors"].split(";") if c]
    it["words"] = set(words(it["description"]))


# Расстояние по прямой между двумя станциями в километрах (формула гаверсинуса).
def distance_km(a, b):
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b["lon"] - a["lon"]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# две линии считаются соседними, если какая-то станция принадлежит обеим (пересадка)
NEIGHBOURS = {l: set() for s in STATIONS.values() for l in s["lines"]}
for s in STATIONS.values():
    for l in s["lines"]:
        NEIGHBOURS[l] |= set(s["lines"]) - {l}


# три оценки, каждая от 0 до 1
def description_score(req, item):
    reasons, parts, weights = [], [], []
    if req["type"]:
        ok = req["type"] == item["category"]
        parts.append(0.5 * ok); weights.append(0.5)
        if ok:
            reasons.append(f"тип вещи совпал: {item['category']}")
    if req["colors"]:
        common = req["colors"] & set(item["colors"])
        parts.append(0.3 * len(common) / len(req["colors"])); weights.append(0.3)
        if common:
            reasons.append("цвет совпал: " + ", ".join(sorted(common)))
    if req["brand"]:
        ok = req["brand"] == item["brand"]
        parts.append(0.2 * ok); weights.append(0.2)
        if ok:
            reasons.append(f"бренд совпал: {item['brand']}")
    attributes = sum(parts) / sum(weights) if weights else 0.0
    overlap = len(req["words"] & item["words"]) / max(len(req["words"]), 1)  # доля слов пользователя, найденных в описании
    return 0.7 * attributes + 0.3 * overlap, reasons


def place_score(station, item):
    st = STATIONS[station]
    if item["place"] == "в вагоне":  # вещь из поезда: могла потеряться на любой станции линии, поэтому сравниваем линии
        if item["line"] in st["lines"]:
            return 1.0, f"найдено в поезде линии {item['line']}, ваша станция на этой линии"
        if any(item["line"] in NEIGHBOURS[l] for l in st["lines"]):
            return 0.4, f"найдено в поезде линии {item['line']}, до неё одна пересадка"
        return 0.1, "найдено на другой линии"
    if item["station"] == station:
        return 1.0, "найдено на вашей станции"
    km = distance_km(st, STATIONS[item["station"]])
    return math.exp(-km / 2), f"найдено на станции {item['station']}, {km:.1f} км от вас"


def date_score(lost, found):
    days = (found - lost).days
    if days < -1:
        return 0.0, "найдено раньше, чем потеряно"
    for limit, score in [(1, 1.0), (3, 0.8), (7, 0.5), (14, 0.2)]:
        if days <= limit:
            return score, "найдено в тот же день" if days <= 0 else f"найдено через {days} дн."
    return 0.05, f"найдено через {days} дн."


# Возвращает (сообщение, топ-3 совпадения). Сообщение непустое, если запрос не удалось понять.
def search(text, lost_date, station):
    req = parse_request(text)
    if not req["type"]:  # без типа вещи нельзя отсеять чужие категории
        return "Не удалось понять, что за вещь. Укажите, что это (например: рюкзак, телефон, зонт), и по возможности цвет и бренд.", []
    found = []
    for item in ITEMS:
        if req["type"] != item["category"]:
            continue  # другой тип вещи никогда не считается совпадением
        d, reasons = description_score(req, item)
        p, place_reason = place_score(station, item)
        t, date_reason = date_score(lost_date, date.fromisoformat(item["found_date"]))
        score = 0.6 * d + 0.25 * p + 0.15 * t
        if score >= MIN_SCORE:
            found.append({**item, "score": score, "parts": {"description": round(d, 2), "place": round(p, 2), "date": t},
                          "reasons": reasons + [place_reason, date_reason]})
    found.sort(key=lambda m: m["score"], reverse=True)  # сортируем по точной оценке, округляем только при выдаче
    return "", [{**{k: v for k, v in m.items() if k != "words"}, "score": round(m["score"], 2)} for m in found[:3]]