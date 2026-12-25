# -*- coding: utf-8 -*-
"""
What a job costs, from the number of pages open.

Two price lists. Black and white is a flat rate. Colour has a bulk rate that
takes over once the job is big enough, so the same page is cheaper in a large
job than in a small one.

    black and white   pages / 2 * 50
    colour, under 80  pages / 6 * 250
    colour, 80 and up pages / 8 * 250

Eighty pages exactly counts as the large job, so reaching the threshold always
lowers the price rather than raising it.

Every rate above is for printing on both sides of the sheet. Printing one side
only uses twice the paper, so it costs twice as much.

Design & development: Jaafer Sabah
"""

CURRENCY = "IQD"

BW_DIVISOR = 2
BW_RATE = 50

COLOR_RATE = 250
COLOR_SMALL_DIVISOR = 6
COLOR_LARGE_DIVISOR = 8
COLOR_BULK_THRESHOLD = 80

MODE_BW = "bw"
MODE_COLOR = "color"
MODES = (MODE_BW, MODE_COLOR)

MODE_LABELS = {MODE_BW: "B/W", MODE_COLOR: "Color"}

# Both sides of the sheet is what every rate above assumes; one side doubles it.
SIDES_DOUBLE = "double"
SIDES_SINGLE = "single"
SIDES = (SIDES_SINGLE, SIDES_DOUBLE)

SIDES_LABELS = {SIDES_SINGLE: "1-Sided", SIDES_DOUBLE: "2-Sided"}
SIDES_MULTIPLIER = {SIDES_DOUBLE: 1, SIDES_SINGLE: 2}


def divisor_for(pages: int, mode: str) -> int:
    """How many pages one charged unit covers."""
    if mode == MODE_COLOR:
        return (COLOR_LARGE_DIVISOR if pages >= COLOR_BULK_THRESHOLD
                else COLOR_SMALL_DIVISOR)
    return BW_DIVISOR


def rate_for(mode: str) -> int:
    """The price of one charged unit."""
    return COLOR_RATE if mode == MODE_COLOR else BW_RATE


def multiplier_for(sides: str) -> int:
    """One side of the sheet costs twice what two sides cost."""
    return SIDES_MULTIPLIER.get(sides, 1)


def price_for(pages: int, mode: str, sides: str = SIDES_DOUBLE) -> int:
    """The whole job, in whole dinars."""
    if not pages or pages <= 0:
        return 0
    if mode not in MODES:
        mode = MODE_BW
    if sides not in SIDES:
        sides = SIDES_DOUBLE
    exact = (pages / divisor_for(pages, mode)) * rate_for(mode)
    # The doubling applies to the exact figure, so that rounding happens once
    # and one-sided is always exactly twice two-sided.
    exact *= multiplier_for(sides)
    # Round half up: 0.5 of a dinar goes to the shop, not away from it.
    return int(exact + 0.5)


def format_money(amount: int) -> str:
    """1234567 -> '1,234,567 IQD'."""
    return "{:,} {}".format(int(amount), CURRENCY)


def formula_for(pages: int, mode: str, sides: str = SIDES_DOUBLE) -> str:
    """The sum written out, so the number on screen can always be checked."""
    if not pages or pages <= 0:
        return "No pages open"
    divisor = divisor_for(pages, mode)
    rate = rate_for(mode)
    doubling = " x 2" if multiplier_for(sides) == 2 else ""
    line = "{} {} / {} x {}{} = {}".format(
        pages, "page" if pages == 1 else "pages",
        divisor, rate, doubling, format_money(price_for(pages, mode, sides)))
    if doubling:
        line += chr(10) + "One side of the sheet only, so twice the paper."
    if mode == MODE_COLOR:
        if pages >= COLOR_BULK_THRESHOLD:
            line += "\nBulk colour rate (80 pages or more)"
        else:
            short = COLOR_BULK_THRESHOLD - pages
            line += "\nStandard colour rate. {} more {} reaches the bulk rate.".format(
                short, "page" if short == 1 else "pages")
    return line


def is_bulk(pages: int, mode: str) -> bool:
    """True when the cheaper colour rate is the one being applied."""
    return mode == MODE_COLOR and pages >= COLOR_BULK_THRESHOLD
