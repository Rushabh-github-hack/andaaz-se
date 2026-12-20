"""C1 deterministic recipe regression test (FX-01).

Input: the saved C1 Transcribe output (``fixtures/C1-transcript.json``) and a
model answer written by hand from the C1 reference transcript
(``C1-english-reference.md``): sentence IDs and phrases copied from the cook's
words. It is not a saved model output.

Expected values come from the C1 reference and the design rules (§9.4, §9.5),
not from model output. A change to parsing, checks or amounts must change this
file only where the change was approved.
"""

import json
import os

from check import check_and_build_recipe
from transcript import build_sentences

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "C1-transcript.json")

# Hand-written from the C1 reference. Steps follow the reference paragraphs.
C1_ANSWER = {
    "steps": [
        {
            "sentences": ["u2"],
            "ingredients": [],
            "details": [{"kind": "heat", "sentence": "u2", "heard": "medium flame"}],
        },
        {
            "sentences": ["u3", "u4", "u5", "u6", "u7"],
            "ingredients": [
                {"sentence": "u3", "heard": "chopped potatoes", "name_en": "potatoes", "amount_heard": "2 cups"},
                {"sentence": "u4", "heard": "fresh green peas", "name_en": "green peas", "amount_heard": "1/2 a cup"},
                {"sentence": "u5", "heard": "ghee", "name_en": "ghee", "amount_heard": "a little"},
                {"sentence": "u6", "heard": "freshly crushed garlic", "name_en": "garlic", "amount_heard": "some"},
                {"sentence": "u7", "heard": "chopped tomatoes", "name_en": "tomatoes", "amount_heard": ""},
                {"sentence": "u7", "heard": "green chillies", "name_en": "green chillies", "amount_heard": ""},
            ],
            "details": [],
        },
        {
            "sentences": ["u8", "u9"],
            "ingredients": [
                {"sentence": "u8", "heard": "cream", "name_en": "cream", "amount_heard": "one packet"},
            ],
            "details": [],
        },
        {
            "sentences": ["u10", "u11"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u10", "heard": "10 minutes"},
                {"kind": "heat", "sentence": "u10", "heard": "low flame"},
                {
                    "kind": "done_when",
                    "sentence": "u11",
                    "heard": "the oil separates from the masala and the vegetables become soft",
                },
            ],
        },
        {
            "sentences": ["u13", "u14"],
            "ingredients": [
                {"sentence": "u13", "heard": "fresh coriander", "name_en": "coriander", "amount_heard": ""},
            ],
            "details": [],
        },
    ],
    "tips": ["u12"],
}


def _amount(status, heard=None, value=None, unit=None, reason=None):
    return {
        "status": status,
        "reason": reason,
        "heard": heard,
        "value": value,
        "value_max": None,
        "unit": unit,
        "size": None,
    }


# From the C1 reference "Ingredient and quantity reference" table.
# Peas: the cook said "1/2 a cup" (§9.5 rule 13, fraction + a/an + unit, FX-04).
# Cream: "one packet" is not a listed unit, so it stays ambiguous (row A7).
EXPECTED_INGREDIENTS = [
    ("chopped potatoes", "u3", 2, _amount("stated", "2 cups", "2", "cup"), []),
    ("fresh green peas", "u4", 2, _amount("stated", "1/2 a cup", "1/2", "cup"), []),
    ("ghee", "u5", 2, _amount("vague", "a little"), []),
    ("freshly crushed garlic", "u6", 2, _amount("vague", "some"), []),
    ("chopped tomatoes", "u7", 2, _amount("not_stated", reason="none"), []),
    ("green chillies", "u7", 2, _amount("not_stated", reason="none"), []),
    ("cream", "u8", 3, _amount("ambiguous", "one packet", reason="unclear"), ["amount_unclear"]),
    ("fresh coriander", "u13", 5, _amount("not_stated", reason="none"), []),
]


def _c1_recipe():
    with open(FIXTURE, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    sentences = build_sentences(data)
    return sentences, check_and_build_recipe(sentences, C1_ANSWER, language="en")


def test_FX01_c1_sentences_unchanged():
    sentences, _ = _c1_recipe()
    assert [s["id"] for s in sentences] == [f"u{i}" for i in range(1, 15)]
    assert sentences[3]["text"] == "And 1/2 a cup of fresh green peas."
    assert sentences[7]["text"] == "Add one packet of cream to the mixture."
    assert sentences[10]["text"] == (
        "Continue stirring until the oil separates from the masala and the vegetables become soft."
    )


def test_FX01_c1_ingredients_and_amounts():
    _, recipe = _c1_recipe()
    got = [
        (i["heard"], i["sentence"], i["step"], i["amount"], i["check"])
        for i in recipe["ingredients"]
    ]
    assert got == EXPECTED_INGREDIENTS


def test_FX01_c1_steps_details_and_placement():
    _, recipe = _c1_recipe()
    assert recipe["organized_by"] == "ai"
    assert recipe["other"] == ["u1"]
    assert recipe["tips"] == ["u12"]
    assert [s["sentences"] for s in recipe["steps"]] == [
        ["u2"],
        ["u3", "u4", "u5", "u6", "u7"],
        ["u8", "u9"],
        ["u10", "u11"],
        ["u13", "u14"],
    ]
    for step in recipe["steps"]:
        assert step["start"] <= step["end"]

    s1, s2, s3, s4, s5 = recipe["steps"]
    assert s1["heat"] == {"status": "stated", "heard": "medium flame", "sentence": "u2"}
    assert s1["time"] == {"status": "not_stated"}
    assert s1["done_when"] == {"status": "not_stated"}
    assert s4["time"] == {"status": "stated", "heard": "10 minutes", "sentence": "u10"}
    assert s4["heat"] == {"status": "stated", "heard": "low flame", "sentence": "u10"}
    assert s4["done_when"] == {
        "status": "stated",
        "heard": "the oil separates from the masala and the vegetables become soft",
        "sentence": "u11",
    }
    for step in (s2, s3, s5):
        assert step["time"] == {"status": "not_stated"}
        assert step["heat"] == {"status": "not_stated"}
        assert step["done_when"] == {"status": "not_stated"}


def test_FX01_c1_please_check():
    _, recipe = _c1_recipe()
    # u9 "Do not add water": negation (V6).
    # u2 "medium flame": "medium" has confidence 0.594 < 0.6, so the detail
    # gets a misheard check (V7 on details, FX-06). The reference confirms
    # "medium": this is a known false alarm of the conservative 0.6 rule.
    assert recipe["please_check"] == [
        {"sentence": "u2", "reason": "misheard"},
        {"sentence": "u9", "reason": "negation"},
    ]


def test_FX01_c1_no_value_invented():
    _, recipe = _c1_recipe()
    for item in recipe["ingredients"]:
        amt = item["amount"]
        if amt["status"] in ("not_stated", "vague", "ambiguous"):
            assert amt["value"] is None and amt["value_max"] is None and amt["unit"] is None
