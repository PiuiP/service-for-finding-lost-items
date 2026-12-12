from datetime import date

import pytest

import matcher


def best(text, day, station):
    _, found = matcher.search(text, date.fromisoformat(day), station)
    return found


def by_id(item_id):
    return next(i for i in matcher.ITEMS if i["id"] == item_id)



#ступеньки оценки
@pytest.mark.parametrize("lost, found, expected", [
    ("2026-12-08", "2026-12-08", 1.0),# день в день
    ("2026-12-08", "2026-12-09", 1.0),# на следующий день
    ("2026-12-08", "2026-12-11", 0.8),# через 3 дня
    ("2026-12-08", "2026-12-15", 0.5),# через неделю
    ("2026-12-08", "2026-12-22", 0.2),# через две недели
    ("2026-12-08", "2026-12-23", 0.05),# больше двух недель
    ("2026-12-08", "2026-12-07", 1.0),# на день раньше потери -> допуск
    ("2026-12-08", "2026-12-06", 0.0),# найдено раньше, чем потеряно -> невозможно
])
def test_date_score(lost, found, expected):
    score, _ = matcher.date_score(date.fromisoformat(lost), date.fromisoformat(found))
    assert score == expected


#линии, пересадки, станции
@pytest.mark.parametrize("station, item_id, expected", [
    ("Университет", "5", 1.0),# та же линия 1, станции на разных концах ветки
    ("Сокольники", "5", 1.0),# та же линия 1, другая станция
    ("Комсомольская", "30", 1.0),# у станции есть линия 5, на которой найдена вещь
    ("Университет", "30", 0.4),# линия 5 одна пересадка от линии 1
    ("Университет", "7", 0.1),# линия 2 не сосед линии 1
    ("Лубянка", "6", 1.0),# найдено прямо на вашей станции
])
def test_place_score(station, item_id, expected):
    score, _ = matcher.place_score(station, item=by_id(item_id))
    assert score == expected


def test_place_score_with_distance():
    # вещь 6 найдена НА станции Лубянка: чем дальше ваша станция, тем ниже оценка
    near, _ = matcher.place_score("Чистые пруды", by_id("6"))
    far, _ = matcher.place_score("Университет", by_id("6"))
    assert 0 < far < near < 1


#одна ветка, разные станции: вещь из вагона находится с любой станции линии
@pytest.mark.parametrize("station", ["Сокольники", "Комсомольская", "Охотный ряд", "Университет"])
def test_train_item_found_from_any_station_of_its_line(station):
    found = best("черный зонт", "2026-12-06", station)
    assert found[0]["id"] == "5"
    assert found[0]["parts"]["place"] == 1.0
    assert found[0]["reasons"]  #пользователю показывается, почему подошло


#описание: тип, цвет, бренд, детали
@pytest.mark.parametrize("text, day, station, top_id", [
    ("черный iphone", "2026-12-07", "Сокольники", "3"), #бренд уточняет выдачу
    ("черный телефон", "2026-12-07", "Сокольники", "3"), #синоним типа работает
    ("белые airpods", "2026-12-07", "Курская", "4"), #бренд + цвет
    ("синий рюкзак adidas", "2026-12-07", "Киевская", "40"),#цвет + бренд
    ("черный рюкзак", "2026-12-06", "Парк культуры", "30"),#детали описания поднимают вещь выше
])
def test_best_match_is_first(text, day, station, top_id):
    assert best(text, day, station)[0]["id"] == top_id


@pytest.mark.parametrize("item_id, better, worse", [
    ("3", "черный iphone", "синий iphone"), #не тот цвет снижает оценку
    ("3", "черный iphone", "черный samsung"), #не тот бренд снижает оценку
    ("30", "рюкзак спортивная форма", "рюкзак с замком"), #деталь, которой нет в находке
])
def test_description_score_is_higher_for_better_text(item_id, better, worse):
    it = by_id(item_id)
    good, _ = matcher.description_score(matcher.parse_request(better), it)
    bad, _ = matcher.description_score(matcher.parse_request(worse), it)
    assert good > bad


#другой тип вещи никогда не возвращается
@pytest.mark.parametrize("text, category", [("кошелек", "кошелек"), ("наушники", "наушники")])
def test_other_category_is_never_returned(text, category):
    found = best(text, "2026-12-08", "Красные ворота")
    assert found and all(m["category"] == category for m in found)


#пустая выдача: что увидит пользователь
@pytest.mark.parametrize("text", ["гитара в чехле", "что-то потерял", "абракадабра"])
def test_unknown_thing_returns_message(text):
    # запрос не понят -> непустое сообщение-подсказка, список пуст
    message, found = matcher.search(text, date(2026, 12, 8), "Сокольники")
    assert message and not found


@pytest.mark.parametrize("text, station", [
    ("синие часы", "Университет"), #запрос понят, но находка далеко, цвет не тот и дата не сходится
    ("зеленый портфель nike", "Беляево"), #ни одна вещь не набрала порог 0.4
])
def test_understood_but_nothing_found(text, station):
    # запрос понят -> сообщение пустое, фронт покажет стандартное «Похожих находок пока нет»
    message, found = matcher.search(text, date(2026, 12, 8), station)
    assert message == "" and found == []

#тестим исправления
#сортировка идёт по точной оценке: 45 (0.6046) выше 22 (0.6002), хотя обе округляются до 0.60
def test_order_uses_unrounded_score():
    ids = [m["id"] for m in best("ключи", "2026-12-05", "Парк культуры")]
    assert ids.index("45") < ids.index("22")


#тип не распознан, но цвет есть: чужие категории не показываем, просим уточнить тип
def test_unknown_type_is_not_guessed_by_color():
    message, found = matcher.search("черный чемодан", date(2026, 12, 8), "Сокольники")
    assert message and not found


#description_score не падает, если в запросе нет ни одного атрибута
def test_description_score_without_attributes():
    score, _ = matcher.description_score(matcher.parse_request("абракадабра"), by_id("1"))
    assert score >= 0