# -*- coding: utf-8 -*-
"""
The job price, worked out from the pages open across every tab.

    black and white   pages / 2 * 50
    colour, under 80  pages / 6 * 250
    colour, 80 and up pages / 8 * 250

Design & development: Jaafer Sabah
"""
import pytest

from core import pricing


# ------------------------------------------------------------ the arithmetic
@pytest.mark.parametrize("pages,expected", [
    (1, 25), (2, 50), (5, 125), (10, 250), (60, 1500), (128, 3200), (300, 7500),
])
def test_black_and_white(pages, expected):
    assert pricing.price_for(pages, pricing.MODE_BW) == expected


@pytest.mark.parametrize("pages,expected", [
    (6, 250), (12, 500), (60, 2500), (79, 3292),
])
def test_colour_under_the_threshold(pages, expected):
    """Divided by six."""
    assert pricing.price_for(pages, pricing.MODE_COLOR) == expected


@pytest.mark.parametrize("pages,expected", [
    (80, 2500), (128, 4000), (160, 5000), (300, 9375),
])
def test_colour_at_and_over_the_threshold(pages, expected):
    """Divided by eight."""
    assert pricing.price_for(pages, pricing.MODE_COLOR) == expected


def test_eighty_pages_takes_the_bulk_rate():
    """The threshold must lower the price, never raise it."""
    assert pricing.divisor_for(79, pricing.MODE_COLOR) == 6
    assert pricing.divisor_for(80, pricing.MODE_COLOR) == 8
    assert (pricing.price_for(80, pricing.MODE_COLOR)
            < pricing.price_for(79, pricing.MODE_COLOR))


def test_nothing_open_costs_nothing():
    for mode in pricing.MODES:
        assert pricing.price_for(0, mode) == 0
        assert pricing.price_for(-3, mode) == 0


def test_an_unknown_mode_falls_back_to_black_and_white():
    assert pricing.price_for(10, "nonsense") == pricing.price_for(10, pricing.MODE_BW)


def test_the_amount_is_whole_dinars():
    for pages in range(1, 200):
        for mode in pricing.MODES:
            assert isinstance(pricing.price_for(pages, mode), int)


def test_money_is_readable():
    assert pricing.format_money(1234567) == "1,234,567 IQD"
    assert pricing.format_money(0) == "0 IQD"


def test_the_formula_is_shown_so_it_can_be_checked():
    text = pricing.formula_for(128, pricing.MODE_COLOR)
    assert "128 pages" in text and "/ 8" in text and "250" in text
    assert "4,000 IQD" in text
    assert "Bulk" in text


def test_the_formula_says_how_far_the_bulk_rate_is():
    text = pricing.formula_for(75, pricing.MODE_COLOR)
    assert "5 more pages" in text


def test_no_arabic_anywhere_in_the_pricing_text():
    for pages in (0, 1, 75, 80, 300):
        for mode in pricing.MODES:
            text = pricing.formula_for(pages, mode) + pricing.MODE_LABELS[mode]
            assert not any("\u0600" <= ch <= "\u06FF" for ch in text)


# ======================================================= one side or both sides
@pytest.mark.parametrize("pages,mode", [
    (5, pricing.MODE_BW), (60, pricing.MODE_BW),
    (60, pricing.MODE_COLOR), (128, pricing.MODE_COLOR), (79, pricing.MODE_COLOR),
])
def test_one_side_costs_exactly_double(pages, mode):
    both = pricing.price_for(pages, mode, pricing.SIDES_DOUBLE)
    one = pricing.price_for(pages, mode, pricing.SIDES_SINGLE)
    assert one == both * 2 or abs(one - both * 2) <= 1


def test_two_sided_is_the_price_we_already_had():
    """Adding the option must not change any existing figure."""
    for pages in (1, 5, 60, 79, 80, 128, 300):
        for mode in pricing.MODES:
            assert (pricing.price_for(pages, mode, pricing.SIDES_DOUBLE)
                    == pricing.price_for(pages, mode))


@pytest.mark.parametrize("pages,mode,expected", [
    (5, pricing.MODE_BW, 250),
    (60, pricing.MODE_BW, 3000),
    (128, pricing.MODE_BW, 6400),
    (60, pricing.MODE_COLOR, 5000),
    (80, pricing.MODE_COLOR, 5000),
    (128, pricing.MODE_COLOR, 8000),
])
def test_one_sided_figures(pages, mode, expected):
    assert pricing.price_for(pages, mode, pricing.SIDES_SINGLE) == expected


def test_an_unknown_side_falls_back_to_two_sided():
    assert (pricing.price_for(60, pricing.MODE_BW, "nonsense")
            == pricing.price_for(60, pricing.MODE_BW, pricing.SIDES_DOUBLE))


def test_the_bulk_threshold_still_works_on_one_side():
    assert (pricing.price_for(80, pricing.MODE_COLOR, pricing.SIDES_SINGLE)
            < pricing.price_for(79, pricing.MODE_COLOR, pricing.SIDES_SINGLE))


def test_the_formula_shows_the_doubling():
    text = pricing.formula_for(128, pricing.MODE_COLOR, pricing.SIDES_SINGLE)
    assert "/ 8 x 250 x 2" in text
    assert "8,000 IQD" in text
    assert "One side" in text

    both = pricing.formula_for(128, pricing.MODE_COLOR, pricing.SIDES_DOUBLE)
    assert both.splitlines()[0].endswith("/ 8 x 250 = 4,000 IQD")
    assert "One side" not in both
