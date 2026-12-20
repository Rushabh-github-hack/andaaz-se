"""Offline tests for backend/amounts.py and Appendix D corpus (AI-02)."""

import json
import os
import pytest

from amounts import parse_amount
from words import VALID_REASONS, VALID_SIZES, VALID_STATUSES, VALID_UNITS, normalize_text

FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "amounts.json")


def _load_fixture():
    with open(FIXTURE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_AI02_appendix_d_guards():
    data = _load_fixture()
    cases = data["cases"]
    assert len(cases) == 127
    assert sum(len(r["say"]) for r in cases) == 319
    assert sum(1 for r in cases if r["must"]) == 74
    assert len({r["id"] for r in cases}) == 127

    for row in cases:
        want = row["want"]
        assert want["status"] in VALID_STATUSES
        if "reason" in want and want["reason"] is not None:
            assert want["reason"] in VALID_REASONS
        if "unit" in want and want["unit"] is not None:
            assert want["unit"] in VALID_UNITS
        if "size" in want and want["size"] is not None:
            assert want["size"] in VALID_SIZES


def test_AI02_must_rows_exact_and_other_rows_safe():
    data = _load_fixture()
    cases = data["cases"]

    for row in cases:
        want = row["want"]
        lang = row.get("language", "hi_mixed")
        min_conf = 0.4 if row.get("low_confidence") else 1.0
        expected_fields = {
            "status": want["status"],
            "reason": want.get("reason"),
            "value": want.get("value"),
            "value_max": want.get("value_max"),
            "unit": want.get("unit"),
            "size": want.get("size"),
        }

        for entry in row["say"]:
            sentence, phrase, ingredient = entry[0], entry[1], entry[2]
            expected_heard = entry[3] if len(entry) >= 4 else phrase
            if want["status"] == "not_stated":
                expected_heard = None

            got = parse_amount(
                sentence=sentence,
                amount_heard=phrase,
                ingredient_heard=ingredient,
                language=lang,
                min_confidence=min_conf,
            )

            if row["must"]:
                for k, exp_v in expected_fields.items():
                    assert got[k] == exp_v, (
                        f"Row {row['id']} ({sentence!r}, {phrase!r}): "
                        f"field {k!r} got {got[k]!r} != expected {exp_v!r} (full={got})"
                    )
                if expected_heard is not None:
                    assert normalize_text(got["heard"] or "") == normalize_text(expected_heard), (
                        f"Row {row['id']} ({sentence!r}): heard {got['heard']!r} != {expected_heard!r}"
                    )
                else:
                    assert got["heard"] is None
            else:
                # Non-must rows: exact match OR ambiguous without any number
                exact = all(got[k] == exp_v for k, exp_v in expected_fields.items())
                safe_ambiguous = (
                    got["status"] == "ambiguous"
                    and got["value"] is None
                    and got["value_max"] is None
                )
                assert exact or safe_ambiguous, (
                    f"Non-must row {row['id']} ({sentence!r}, {phrase!r}): "
                    f"wrong result {got} (expected {expected_fields})"
                )


def test_AI02_normalize_never_uses_nfkc_on_vulgar_fraction():
    # NFKC turns "1½" into "11/2" (11/2); our normalization must yield "1 1/2"
    assert normalize_text("1½ cups") == "1 1/2 cups"
    assert normalize_text("डेढ़ कप") == normalize_text("डेढ़ कप")
    assert normalize_text("250g") == "250 g"
    assert normalize_text("1,000 ml") == "1000 ml"


# --- FX-04: §9.5 rule 13, fraction form "fraction below 1 + a/an + unit" ---
# Kept apart from the Appendix D corpus (amounts.json stays the unchanged 127-row copy).

@pytest.mark.parametrize(
    "sentence, phrase, ingredient, status, value, unit",
    [
        ("add 1/2 a cup sugar", "1/2 a cup", "sugar", "stated", "1/2", "cup"),
        ("add half a cup milk", "half a cup", "milk", "stated", "1/2", "cup"),
        ("add ½ a cup milk", "½ a cup", "milk", "stated", "1/2", "cup"),
        ("add half a teaspoon salt", "half a teaspoon", "salt", "stated", "1/2", "tsp"),
        ("add about half a cup milk", "about half a cup", "milk", "approximate", "1/2", "cup"),
        ("And 1/2 a cup of fresh green peas.", "1/2 a cup", "fresh green peas", "stated", "1/2", "cup"),
    ],
)
def test_FX04_fraction_article_unit_is_read(sentence, phrase, ingredient, status, value, unit):
    got = parse_amount(sentence=sentence, amount_heard=phrase, ingredient_heard=ingredient, language="en")
    assert (got["status"], got["reason"], got["value"], got["value_max"], got["unit"], got["size"]) == (
        status, None, value, None, unit, None,
    )
    assert got["heard"] == phrase


@pytest.mark.parametrize(
    "sentence, phrase, ingredient, status, reason",
    [
        # A whole number is not a fraction: unchanged.
        ("add 2 a cup milk", "2 a cup", "milk", "ambiguous", "unclear"),
        # No unit after the article: unchanged (no number without a unit).
        ("add half a onion", "half a", "onion", "ambiguous", "unclear"),
        ("add 1/2 an onion", "1/2 an", "onion", "ambiguous", "unclear"),
        # Whole + fraction + article: not covered, unchanged.
        ("add 1 1/2 a cup sugar", "1 1/2 a cup", "sugar", "ambiguous", "unclear"),
        # Other English fraction forms (P-28): not covered, unchanged.
        ("add a half cup milk", "a half cup", "milk", "ambiguous", "two_amounts"),
        ("add three fourth cup milk", "three fourth cup", "milk", "ambiguous", "unclear"),
        # Packet is not a unit (row A7): unchanged.
        ("add one packet cream", "one packet", "cream", "ambiguous", "unclear"),
    ],
)
def test_FX04_other_forms_unchanged(sentence, phrase, ingredient, status, reason):
    got = parse_amount(sentence=sentence, amount_heard=phrase, ingredient_heard=ingredient, language="en")
    assert (got["status"], got["reason"], got["value"], got["value_max"], got["unit"]) == (
        status, reason, None, None, None,
    )


def test_FX04_low_confidence_still_wins():
    got = parse_amount(
        sentence="add 1/2 a cup sugar",
        amount_heard="1/2 a cup",
        ingredient_heard="sugar",
        language="en",
        min_confidence=0.5,
    )
    assert (got["status"], got["reason"], got["value"]) == ("ambiguous", "misheard", None)


@pytest.mark.parametrize(
    "sentence, phrase, ingredient, language, status, reason, value, unit",
    [
        ("  add   1/2 a cup   sugar  ", "1/2 a cup", "sugar", "en", "stated", None, "1/2", "cup"),
        ("add 1/2 a cup, sugar.", "1/2 a cup", "sugar", "en", "stated", None, "1/2", "cup"),
        ("add 1/2 a cup sugar and 1/2 a cup milk", "1/2 a cup", "sugar", "en", "stated", None, "1/2", "cup"),
        ("add 1/2 a cup sugar and 2 tbsp ghee", "1/2 a cup", "sugar", "en", "stated", None, "1/2", "cup"),
        ("add 1/2 a bowl sugar", "1/2 a bowl", "sugar", "en", "ambiguous", "unclear", None, None),
        ("1/2 a cup doodh daalo", "1/2 a cup", "doodh", "hi_mixed", "stated", None, "1/2", "cup"),
        ("about half a cup doodh daalo", "about half a cup", "doodh", "hi_mixed", "approximate", None, "1/2", "cup"),
    ],
)
def test_FX04_boundary_cases(sentence, phrase, ingredient, language, status, reason, value, unit):
    got = parse_amount(sentence=sentence, amount_heard=phrase, ingredient_heard=ingredient, language=language)
    assert (got["status"], got["reason"], got["value"], got["unit"]) == (status, reason, value, unit)
