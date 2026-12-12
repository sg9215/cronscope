"""Parser tests: dialects, fields, specials, caps, error codes."""

import pytest

from cronscope.dialect import MAX_EXPR_LEN, POSIX, QUARTZ
from cronscope.parser import ParseError, parse


def code_of(excinfo):
    return excinfo.value.code


# --- dialect detection -------------------------------------------------

def test_detect_posix_5_fields():
    assert parse("*/10 * * * *").dialect == POSIX


def test_detect_quartz_6_fields():
    assert parse("0 0 12 ? * MON-FRI").dialect == QUARTZ


def test_detect_quartz_placeholder_in_6_fields():
    assert parse("0 0 0/12 * * ?").dialect == QUARTZ


def test_explicit_dialect_override():
    assert parse("0 0 12 ? * MON-FRI", dialect="quartz").dialect == QUARTZ


def test_field_count_quartz_wrong():
    with pytest.raises(ParseError) as e:
        parse("0 0 12 * *", dialect="quartz")
    assert code_of(e) == "P04"


def test_field_count_posix_wrong():
    with pytest.raises(ParseError) as e:
        parse("0 0 12 ? * MON", dialect="posix")
    assert code_of(e) == "P04"


def test_auto_detection_saves_six_field_expr():
    # six fields with '?' auto-detect as quartz and parse cleanly
    assert parse("0 0 12 ? * MON").dialect == QUARTZ


# --- field sets --------------------------------------------------------

def test_step_field():
    expr = parse("*/10 * * * *")
    assert expr.field("minute").numbers == (0, 10, 20, 30, 40, 50)


def test_range_field():
    expr = parse("0 9-17 * * *")
    assert expr.field("hour").numbers == tuple(range(9, 18))


def test_list_field_sorted_dedup():
    expr = parse("5,3,5 * * * *")
    assert expr.field("minute").numbers == (3, 5)


def test_step_from_offset():
    expr = parse("10/15 * * * *")
    assert expr.field("minute").numbers == (10, 25, 40, 55)

def test_month_names():
    expr = parse("0 0 * JAN-MAR *")
    assert expr.field("month").numbers == (1, 2, 3)


def test_posix_dow_names():
    expr = parse("0 9 * * MON-FRI")
    assert expr.field("dow").numbers == (1, 2, 3, 4, 5)


def test_posix_dow_7_normalised_to_sunday():
    expr = parse("0 9 * * 7")
    assert expr.field("dow").numbers == (0,)
    expr = parse("0 9 * * 0-7")
    assert expr.field("dow").numbers == (0, 1, 2, 3, 4, 5, 6)


def test_quartz_dow_numbering():
    expr = parse("0 0 12 ? * 2")
    assert expr.field("dow").numbers == (2,)  # 2 = Monday in Quartz


def test_quartz_dow_names():
    expr = parse("0 0 12 ? * SUN-SAT")
    assert expr.field("dow").numbers == (1, 2, 3, 4, 5, 6, 7)


def test_seconds_field_quartz():
    expr = parse("30 0 12 ? * MON")
    assert expr.seconds_enabled
    assert expr.field("second").numbers == (30,)


def test_year_field_quartz():
    expr = parse("0 0 12 15 6 ? 2026")
    assert expr.year_enabled
    assert expr.field("year").numbers == (2026,)


# --- quartz day specials ----------------------------------------------

def test_quartz_last_day():
    expr = parse("0 0 12 L * ?")
    assert expr.field("dom").specials[0].kind == "L"


def test_quartz_last_minus_n():
    from cronscope.parser import Special
    expr = parse("0 0 12 L-3 * ?")
    assert expr.field("dom").specials[0] == Special("L-n", 3, 0)


def test_quartz_last_weekday():
    from cronscope.parser import Special
    expr = parse("0 0 12 LW * ?")
    assert expr.field("dom").specials[0] == Special("LW")


def test_quartz_nearest_weekday():
    from cronscope.parser import Special
    expr = parse("0 0 12 15W * ?")
    assert expr.field("dom").specials[0] == Special("W", 15, 0)


def test_quartz_nth_weekday():
    from cronscope.parser import Special
    expr = parse("0 0 12 ? * 6#3")
    assert expr.field("dow").specials[0] == Special("NTH", 6, 3)


def test_posix_rejects_quartz_tokens():
    with pytest.raises(ParseError) as e:
        parse("0 0 L * *", dialect="posix")
    assert code_of(e) == "P01"
    assert "Quartz" in e.value.message
    with pytest.raises(ParseError) as e2:
        parse("0 9 * * 6#3", dialect="posix")
    assert code_of(e2) == "P01"


def test_month_unknown_name_is_p08():
    with pytest.raises(ParseError) as e:
        parse("0 0 * L *", dialect="posix")
    assert code_of(e) == "P08"


def test_placeholder_rejected_in_non_day_fields():
    with pytest.raises(ParseError) as e:
        parse("0 ? 12 ? * ?")
    assert code_of(e) == "P01"


# --- error codes --------------------------------------------------------

def test_p02_bad_range():
    with pytest.raises(ParseError) as e:
        parse("50-10 * * * *")
    assert code_of(e) == "P02"


def test_p03_value_out_of_range():
    with pytest.raises(ParseError) as e:
        parse("0 25 * * *")
    assert code_of(e) == "P03"


def test_p05_empty_atom():
    with pytest.raises(ParseError) as e:
        parse("0,,10 * * * *")
    assert code_of(e) == "P05"


def test_p06_bad_step():
    with pytest.raises(ParseError) as e:
        parse("*/0 * * * *")
    assert code_of(e) == "P06"


def test_p07_oversized_expression():
    with pytest.raises(ParseError) as e:
        parse("a" * (MAX_EXPR_LEN + 1))
    assert code_of(e) == "P07"


def test_p07_too_many_atoms():
    expr = ",".join(str(i % 60) for i in range(41))
    with pytest.raises(ParseError) as e:
        parse("%s * * * *" % expr)
    assert code_of(e) == "P07"


def test_p08_unknown_name():
    with pytest.raises(ParseError) as e:
        parse("0 0 * XYZ *")
    assert code_of(e) == "P08"


def test_p01_injection_shaped_input():
    with pytest.raises(ParseError) as e:
        parse("__import__('os').system('id') * * * *")
    assert code_of(e) == "P01"


def test_control_characters_rejected():
    with pytest.raises(ParseError) as e:
        parse("0 9 * * *\x00")
    assert code_of(e) == "P01"


def test_empty_expression():
    with pytest.raises(ParseError) as e:
        parse("   ")
    assert code_of(e) == "P01"


def test_non_string_expression():
    with pytest.raises(ParseError) as e:
        parse(42)
    assert code_of(e) == "P01"


# --- semantics flags ----------------------------------------------------

def test_posix_dom_dow_or_flag():
    assert parse("0 9 13 * 5").posix_dom_dow_or is True
    assert parse("0 9 13 * *").posix_dom_dow_or is False
    assert parse("0 9 * * 5").posix_dom_dow_or is False


def test_day_matches_posix_or_semantics():
    expr = parse("0 9 13 * 5")  # 13th OR any Friday
    from cronscope.parser import day_matches
    # 2026-02-06 is a Friday, not the 13th -> fires (OR)
    assert day_matches(expr, 2026, 2, 6)
    # 2026-02-10 is a Tuesday, not the 13th -> no fire
    assert not day_matches(expr, 2026, 2, 10)
    # 2026-02-13 is the 13th AND a Friday -> fires
    assert day_matches(expr, 2026, 2, 13)


def test_day_matches_quartz_and_semantics():
    expr = parse("0 0 12 13 * 6")  # quartz: 13th AND Friday
    from cronscope.parser import day_matches
    # 2026-02-06 Friday: dow matches, dom does not -> AND -> no fire
    assert not day_matches(expr, 2026, 2, 6)
    # 2026-02-13 is the 13th and a Friday -> fires
    assert day_matches(expr, 2026, 2, 13)


def test_whitespace_tolerance():
    expr = parse("  0    9   *   *   *  ")
    assert expr.field("hour").numbers == (9,)


# --- review fixes: detection + star-prefix semantics ---------------------

def test_detect_posix_with_wed_name():
    from cronscope.dialect import detect_dialect
    assert detect_dialect("0 12 * * WED") == POSIX


def test_detect_posix_with_jul_name():
    from cronscope.dialect import detect_dialect
    assert detect_dialect("0 0 1 JUL *") == POSIX


def test_detect_quartz_exact_special_tokens():
    from cronscope.dialect import detect_dialect
    assert detect_dialect("0 0 12 L *") == QUARTZ
    assert detect_dialect("0 0 12 15W * ?") == QUARTZ
    assert detect_dialect("0 0 L-3 * *") == QUARTZ
    assert detect_dialect("0 12 * * MON") == POSIX


def test_star_prefix_dom_is_not_or():
    expr = parse("0 12 */2 * 1")
    assert expr.posix_dom_dow_or is False
    from cronscope.parser import day_matches
    # dom '*/2' = odd days (starts at 1); AND semantics like cronie
    # 2026-03-09: odd day AND Monday -> fires
    assert day_matches(expr, 2026, 3, 9)
    # 2026-03-02: Monday but even day -> no fire (OR would fire it)
    assert not day_matches(expr, 2026, 3, 2)
    # 2026-03-03: odd day but Tuesday -> no fire
    assert not day_matches(expr, 2026, 3, 3)


def test_real_posix_or_still_or():
    expr = parse("0 12 2 * 1")
    assert expr.posix_dom_dow_or is True
    from cronscope.parser import day_matches
    assert day_matches(expr, 2026, 3, 2)    # Monday AND the 2nd
    assert day_matches(expr, 2026, 3, 9)    # Monday, not the 2nd (OR)
    assert day_matches(expr, 2026, 3, 16)   # Monday, not the 2nd (OR)
    assert not day_matches(expr, 2026, 3, 4)  # neither the 2nd nor Monday
