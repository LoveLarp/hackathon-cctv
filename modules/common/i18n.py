"""Labels for the PDFs and CSVs the modules produce, in kk / ru / en."""
from __future__ import annotations

LANGS = ("kk", "ru", "en")

_T: dict[str, dict[str, str]] = {
    # common
    "vehicle": {"kk": "Көлік", "ru": "Транспортное средство", "en": "Vehicle"},
    "camera": {"kk": "Камера", "ru": "Камера", "en": "Camera"},
    "status": {"kk": "Күйі", "ru": "Статус", "en": "Status"},
    "duration": {"kk": "Ұзақтығы", "ru": "Длительность", "en": "Duration"},
    "tz_note": {"kk": "Уақыт: Asia/Almaty", "ru": "Время: Asia/Almaty", "en": "Times: Asia/Almaty"},
    "no_photo": {"kk": "Фото жоқ", "ru": "Фото недоступно", "en": "Photo unavailable"},
    "generated": {"kk": "Құрылған уақыты", "ru": "Сформировано", "en": "Generated"},
    "yes": {"kk": "иә", "ru": "да", "en": "yes"},
    "no": {"kk": "жоқ", "ru": "нет", "en": "no"},
    "category": {"kk": "Санат", "ru": "Категория", "en": "Category"},
    "csv.id": {"kk": "id", "ru": "id", "en": "id"},
    # parking
    "pk.title": {"kk": "Тұрақ түбіртегі", "ru": "Квитанция за парковку", "en": "Parking receipt"},
    "pk.space": {"kk": "Орын", "ru": "Место", "en": "Space"},
    "pk.entry": {"kk": "Кіру", "ru": "Въезд", "en": "Entry"},
    "pk.exit": {"kk": "Шығу", "ru": "Выезд", "en": "Exit"},
    "pk.amount": {"kk": "Сомасы", "ru": "Сумма", "en": "Amount"},
    "pk.tariff": {"kk": "Тариф", "ru": "Тариф", "en": "Tariff"},
    "pk.grace": {"kk": "Тегін уақыт", "ru": "Бесплатный период", "en": "Free period"},
    "pk.day_rate": {"kk": "Күндізгі", "ru": "Дневной", "en": "Day"},
    "pk.night_rate": {"kk": "Түнгі", "ru": "Ночной", "en": "Night"},
    "pk.cap": {"kk": "Тәуліктік шек", "ru": "Суточный лимит", "en": "Daily cap"},
    "pk.per_hour": {"kk": "₸/сағ", "ru": "₸/час", "en": "₸/h"},
    "pk.unit.hour": {"kk": "минуттық есеп", "ru": "поминутно", "en": "per minute"},
    "pk.unit.started_hour": {"kk": "басталған сағат", "ru": "за начатый час", "en": "per started hour"},
    "pk.multiplier": {"kk": "Коэффициент", "ru": "Коэффициент", "en": "Multiplier"},
    "pk.photo_entry": {"kk": "Кіру суреті", "ru": "Фото въезда", "en": "Entry photo"},
    "pk.photo_exit": {"kk": "Шығу суреті", "ru": "Фото выезда", "en": "Exit photo"},
    "pk.open_note": {
        "kk": "Сессия әлі ашық: сома ағымдағы уақытқа есептелген.",
        "ru": "Сессия ещё открыта: сумма рассчитана на текущий момент.",
        "en": "Session still open: the amount is as of now.",
    },
    "pk.fine_info": {
        "kk": "Ақы төленбеген тұрақ үшін айыппұл (ӘҚБтК 597-бап 4-1 бөлігі): 1 АЕК = {fine}. Тек ақпарат үшін.",
        "ru": "Штраф за неоплаченную парковку (КоАП РК ст. 597 ч. 4-1): 1 МРП = {fine}. Только для информации.",
        "en": "Unpaid parking fine (Code of Administrative Offences art. 597 part 4-1): 1 MRP = {fine}. Info only.",
    },
    # enums
    "enum.cls.car": {"kk": "жеңіл көлік", "ru": "легковой", "en": "car"},
    "enum.cls.truck": {"kk": "жүк көлігі", "ru": "грузовой", "en": "truck"},
    "enum.cls.bus": {"kk": "автобус", "ru": "автобус", "en": "bus"},
    "enum.cls.motorcycle": {"kk": "мотоцикл", "ru": "мотоцикл", "en": "motorcycle"},
    "enum.body.sedan": {"kk": "седан", "ru": "седан", "en": "sedan"},
    "enum.body.hatchback": {"kk": "хэтчбек", "ru": "хэтчбек", "en": "hatchback"},
    "enum.body.suv": {"kk": "жол талғамайтын", "ru": "внедорожник", "en": "SUV"},
    "enum.body.crossover": {"kk": "кроссовер", "ru": "кроссовер", "en": "crossover"},
    "enum.body.minivan": {"kk": "минивэн", "ru": "минивэн", "en": "minivan"},
    "enum.body.pickup": {"kk": "пикап", "ru": "пикап", "en": "pickup"},
    "enum.body.van": {"kk": "фургон", "ru": "фургон", "en": "van"},
    "enum.body.unknown": {"kk": "белгісіз", "ru": "неизвестно", "en": "unknown"},
    "enum.colour.white": {"kk": "ақ", "ru": "белый", "en": "white"},
    "enum.colour.black": {"kk": "қара", "ru": "чёрный", "en": "black"},
    "enum.colour.grey": {"kk": "сұр", "ru": "серый", "en": "grey"},
    "enum.colour.silver": {"kk": "күміс түсті", "ru": "серебристый", "en": "silver"},
    "enum.colour.red": {"kk": "қызыл", "ru": "красный", "en": "red"},
    "enum.colour.blue": {"kk": "көк", "ru": "синий", "en": "blue"},
    "enum.colour.green": {"kk": "жасыл", "ru": "зелёный", "en": "green"},
    "enum.colour.yellow": {"kk": "сары", "ru": "жёлтый", "en": "yellow"},
    "enum.colour.brown": {"kk": "қоңыр", "ru": "коричневый", "en": "brown"},
    "enum.colour.beige": {"kk": "беж", "ru": "бежевый", "en": "beige"},
    "enum.colour.orange": {"kk": "қызғылт сары", "ru": "оранжевый", "en": "orange"},
    "enum.colour.unknown": {"kk": "белгісіз", "ru": "неизвестно", "en": "unknown"},
    "enum.sstate.grace": {"kk": "тегін кезең", "ru": "бесплатный период", "en": "grace"},
    "enum.sstate.billable": {"kk": "ақылы", "ru": "платно", "en": "billable"},
    "enum.sstate.closed": {"kk": "жабық", "ru": "закрыта", "en": "closed"},
    "enum.category.taxi": {"kk": "такси", "ru": "такси", "en": "taxi"},
    "enum.category.route": {"kk": "маршрут көлігі", "ru": "маршрутный транспорт", "en": "route transport"},
    "enum.category.municipal": {"kk": "коммуналдық қызмет", "ru": "коммунальная служба", "en": "municipal"},
    "enum.category.emergency": {"kk": "жедел қызмет", "ru": "экстренная служба", "en": "emergency"},
    "enum.category.subscriber": {"kk": "абонемент", "ru": "абонент", "en": "subscriber"},
    "enum.category.resident": {"kk": "тұрғын", "ru": "житель", "en": "resident"},
    "enum.category.disabled": {"kk": "мүгедектігі бар адам", "ru": "инвалид", "en": "disabled"},
    "enum.category.staff": {"kk": "қызметкер", "ru": "сотрудник", "en": "staff"},
}


def lang_of(lang: str | None) -> str:
    return lang if lang in LANGS else "ru"


def tr(lang: str, key: str, **fmt) -> str:
    entry = _T.get(key)
    if entry is None:
        return key.rsplit(".", 1)[-1]
    s = entry.get(lang) or entry["en"]
    return s.format(**fmt) if fmt else s


def describe_vehicle(lang: str, cls: str | None, body: str | None, colour: str | None) -> str:
    parts = []
    if colour and colour != "unknown":
        parts.append(tr(lang, f"enum.colour.{colour}"))
    if body and body != "unknown":
        parts.append(tr(lang, f"enum.body.{body}"))
    parts.append(tr(lang, f"enum.cls.{cls or 'car'}"))
    return ", ".join(parts)
