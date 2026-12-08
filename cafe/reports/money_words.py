"""Сумма прописью: 123456 коп. -> «Одна тысяча двести тридцать четыре рубля 56 копеек»."""
from __future__ import annotations

_UNITS_M = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_UNITS_F = ["", "одна", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
          "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
         "восемьдесят", "девяносто"]
_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
             "восемьсот", "девятьсот"]
# (формы, женский род) для разрядов: единицы (рубли), тысячи, миллионы, миллиарды
_SCALES = [
    (("рубль", "рубля", "рублей"), False),
    (("тысяча", "тысячи", "тысяч"), True),
    (("миллион", "миллиона", "миллионов"), False),
    (("миллиард", "миллиарда", "миллиардов"), False),
]


def plural_form(n: int, forms: tuple[str, str, str]) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def _triad(n: int, feminine: bool) -> list[str]:
    words = [_HUNDREDS[n // 100]]
    rest = n % 100
    if 10 <= rest <= 19:
        words.append(_TEENS[rest - 10])
    else:
        words.append(_TENS[rest // 10])
        words.append((_UNITS_F if feminine else _UNITS_M)[rest % 10])
    return [w for w in words if w]


def amount_in_words(kop: int) -> str:
    if kop < 0:
        raise ValueError("Сумма не может быть отрицательной")
    rub, k = divmod(kop, 100)
    parts: list[str] = []
    if rub == 0:
        parts = ["ноль", "рублей"]
    else:
        n = rub
        triads: list[int] = []
        while n:
            triads.append(n % 1000)
            n //= 1000
        if len(triads) > len(_SCALES):
            raise ValueError("Слишком большая сумма")
        for index in range(len(triads) - 1, -1, -1):
            value = triads[index]
            forms, feminine = _SCALES[index]
            if index == 0:
                parts.extend(_triad(value, feminine))
                parts.append(plural_form(value, forms))
            elif value:
                parts.extend(_triad(value, feminine))
                parts.append(plural_form(value, forms))
    text = " ".join(parts)
    text = text[0].upper() + text[1:]
    return f"{text} {k:02d} {plural_form(k, ('копейка', 'копейки', 'копеек'))}"
