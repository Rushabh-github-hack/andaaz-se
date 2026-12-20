"""Offline tests for backend/check.py (AI-03, AI-04, AI-09, AI-10)."""

import json
import pytest

from check import ValidationError, check_and_build_recipe, detect_cues


def _sents(*texts, conf=0.95):
    return [
        {
            "id": f"u{i}",
            "start": float(i - 1) * 3.0,
            "end": float(i - 1) * 3.0 + 2.5,
            "text": txt,
            "confidence": conf,
        }
        for i, txt in enumerate(texts, start=1)
    ]


def test_AI03_v1_v2_reject_invalid_model_answers():
    sents = _sents("First heat a pan.", "Add two cups of milk.", "Serve hot.")

    # Unknown sentence ID (u999) and malformed IDs (U2, 2, u02, "u2 ", "")
    for bad_id in ("u999", "U2", "2", "u02", "u2 ", ""):
        ans = {
            "steps": [{"sentences": [bad_id], "ingredients": [], "details": []}],
            "tips": [],
        }
        with pytest.raises(ValidationError):
            check_and_build_recipe(sents, ans, language="en")

    # Same ID in two steps
    dup_step = {
        "steps": [
            {"sentences": ["u1"], "ingredients": [], "details": []},
            {"sentences": ["u1"], "ingredients": [], "details": []},
        ],
        "tips": [],
    }
    with pytest.raises(ValidationError):
        check_and_build_recipe(sents, dup_step, language="en")

    # Same ID in step and tips
    dup_tip = {
        "steps": [{"sentences": ["u1"], "ingredients": [], "details": []}],
        "tips": ["u1"],
    }
    with pytest.raises(ValidationError):
        check_and_build_recipe(sents, dup_tip, language="en")

    # Malformed JSON, text around JSON, incomplete status, extra/missing fields, wrong types, 26 steps
    for raw in (
        "",
        "{broken",
        'Here is JSON: {"steps": [], "tips": []}',
        {"status": "incomplete", "steps": [], "tips": []},
        {"steps": [], "tips": [], "extra": 1},
        {"steps": []},
        {"steps": [{"sentences": "u1", "ingredients": [], "details": []}], "tips": []},
        {
            "steps": [{"sentences": ["u1"], "ingredients": [], "details": []} for _ in range(26)],
            "tips": [],
        },
    ):
        with pytest.raises(ValidationError):
            check_and_build_recipe(sents, raw, language="en")


def test_AI03_v3_v4_v5_v10_item_checks_and_leftover_sentences():
    sents = _sents(
        "Welcome to my kitchen.",
        "Add matar and two cups milk.",
        "Cook on low heat for five minutes.",
    )
    ans = {
        "steps": [
            {
                "sentences": ["u2"],
                "ingredients": [
                    # Valid item
                    {"sentence": "u2", "heard": "milk", "name_en": "milk", "amount_heard": "two cups"},
                    # V3: belongs to u3, not u2
                    {"sentence": "u3", "heard": "low", "name_en": "low", "amount_heard": ""},
                    # V4: translation / 1 letter changed / substring of longer word ('mat' in 'matar')
                    {"sentence": "u2", "heard": "peas", "name_en": "peas", "amount_heard": ""},
                    {"sentence": "u2", "heard": "milx", "name_en": "milk", "amount_heard": ""},
                    {"sentence": "u2", "heard": "mat", "name_en": "mat", "amount_heard": ""},
                    # V4: amount_heard not in sentence -> amount dropped, marked amount_unclear
                    {"sentence": "u2", "heard": "matar", "name_en": "peas", "amount_heard": "five cups"},
                ],
                "details": [],
            },
            {
                "sentences": ["u3"],
                "ingredients": [],
                "details": [
                    # V5: heat pointing at non-heat word -> dropped
                    {"kind": "heat", "sentence": "u3", "heard": "Cook"},
                    # Valid time
                    {"kind": "time", "sentence": "u3", "heard": "five minutes"},
                ],
            },
        ],
        "tips": [],
    }
    recipe = check_and_build_recipe(sents, ans, language="en")
    assert recipe["version"] == "h1"
    assert recipe["organized_by"] == "ai"
    # V10: u1 left out -> goes to other
    assert recipe["other"] == ["u1"]

    # Only 'milk' (valid) and 'matar' (amount dropped -> amount_unclear) remain
    assert [i["heard"] for i in recipe["ingredients"]] == ["milk", "matar"]
    assert recipe["ingredients"][0]["amount"]["value"] == "2"
    assert recipe["ingredients"][0]["amount"]["unit"] == "cup"
    assert recipe["ingredients"][1]["amount"]["status"] == "not_stated"
    assert "amount_unclear" in recipe["ingredients"][1]["check"]

    # V5 dropped invalid 'Cook' heat, V9 caught 'low heat' in u3 as maybe_missed
    step2 = recipe["steps"][1]
    assert step2["time"] == {"status": "stated", "heard": "five minutes", "sentence": "u3"}
    assert step2["heat"] == {"status": "maybe_missed"}


def test_AI04_v6_v7_v8_v9_checks():
    sents = [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Paani mat daalo.", "confidence": 0.95},
        {"id": "u2", "start": 2.0, "end": 5.0, "text": "Do cup doodh, cheeni daalo.", "confidence": 0.95},
        {"id": "u3", "start": 5.0, "end": 8.0, "text": "Das minute pakao.", "confidence": 0.95},
        {"id": "u4", "start": 8.0, "end": 11.0, "text": "Namak daalo.", "confidence": 0.95},
        {"id": "u5", "start": 11.0, "end": 14.0, "text": "Do cup paani daalo.", "confidence": 0.4},
        {"id": "u6", "start": 14.0, "end": 17.0, "text": "Jab tak doodh sookh na jaaye, chalate raho.", "confidence": 0.95},
    ]
    ans = {
        "steps": [
            {
                "sentences": ["u1", "u2"],
                "ingredients": [
                    {"sentence": "u1", "heard": "Paani", "name_en": "water", "amount_heard": ""},
                    {"sentence": "u2", "heard": "doodh", "name_en": "milk", "amount_heard": "Do cup"},
                    {"sentence": "u2", "heard": "cheeni", "name_en": "sugar", "amount_heard": "Do cup"},
                ],
                "details": [],
            },
            {"sentences": ["u3"], "ingredients": [], "details": []},
            {"sentences": ["u4"], "ingredients": [], "details": []},
            {
                "sentences": ["u5"],
                "ingredients": [
                    {"sentence": "u5", "heard": "paani", "name_en": "water", "amount_heard": "Do cup"},
                ],
                "details": [],
            },
            {
                "sentences": ["u6"],
                "ingredients": [],
                "details": [
                    {"kind": "done_when", "sentence": "u6", "heard": "Jab tak doodh sookh na jaaye"},
                ],
            },
        ],
        "tips": [],
    }
    recipe = check_and_build_recipe(sents, ans, language="hi_mixed")

    # 1. Paani mat daalo -> kept out of ingredients, in please_check
    assert all(i["sentence"] != "u1" for i in recipe["ingredients"])
    assert {"sentence": "u1", "reason": "negation"} in recipe["please_check"]

    # 2. Do cup doodh, cheeni -> shared_amount on both
    u2_ings = [i for i in recipe["ingredients"] if i["sentence"] == "u2"]
    assert len(u2_ings) == 2
    assert all("shared_amount" in i["check"] for i in u2_ings)

    # 3. Das minute pakao without model time -> maybe_missed
    assert recipe["steps"][1]["time"] == {"status": "maybe_missed"}
    # 4. Namak daalo -> not_stated
    assert recipe["steps"][2]["time"] == {"status": "not_stated"}

    # 5. Low confidence 0.4 -> misheard, no number
    u5_ing = [i for i in recipe["ingredients"] if i["sentence"] == "u5"][0]
    assert "misheard" in u5_ing["check"]
    assert u5_ing["amount"]["status"] == "ambiguous"
    assert u5_ing["amount"]["reason"] == "misheard"
    assert u5_ing["amount"]["value"] is None

    # 6. Jab tak ... na -> done_when kept, NOT in please_check
    assert recipe["steps"][4]["done_when"]["status"] == "stated"
    assert all(pc["sentence"] != "u6" for pc in recipe["please_check"])


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Bina paani ke pakao", ["negation"]),
        ("बिना पानी के पकाओ", ["negation"]),
        ("Cook it without water", ["negation"]),
        ("Avoid the green chillies", ["negation"]),
        ("Skip the sugar", ["negation"]),
        ("Don't add too much salt", ["negation"]),
        ("Agar sookh jaaye to thoda paani daalo", ["condition"]),
        ("अगर सूख जाए तो थोड़ा पानी डालो", ["condition"]),
        ("Unless it's dry, add no milk", ["condition"]),
        ("Ghee ya tel daalo", ["option"]),
        ("घी या तेल डालो", ["option"]),
        ("Jab tak doodh sookh na jaaye, chalate raho", []),
        ("Jab tak doodh sookh na jaaye, paani mat daalo", ["negation"]),
        ("Matar daalo", []),
        ("Naariyal daalo", []),
        ("Add the orange juice", []),
        ("Don't stop stirring", ["negation"]),
        ("Ghee daal do na", ["negation"]),
        ("Paani rehne do", []),
        ("I put salt, that was a mistake", []),
    ],
)
def test_AI09_cue_detection_cases(sentence, expected):
    got = detect_cues(sentence)
    assert set(got) == set(expected)


def test_AI10_ingredient_names_and_missing_amounts():
    # Hindi/Hinglish cases
    sents_hi = _sents(
        "धनिया डालो।",
        "जीरा डालो।",
        "नमक डालो।",
        "गाजर डालो।",
        "Do gaajar daalo.",
        "Cup doodh daalo.",
    )
    ans_hi = {
        "steps": [
            {
                "sentences": ["u1", "u2", "u3", "u4", "u5", "u6"],
                "ingredients": [
                    {"sentence": "u1", "heard": "धनिया", "name_en": "coriander", "amount_heard": ""},
                    {"sentence": "u2", "heard": "जीरा", "name_en": "mustard seeds", "amount_heard": ""},
                    {"sentence": "u3", "heard": "नमक", "name_en": "", "amount_heard": ""},
                    {"sentence": "u4", "heard": "गाजर", "name_en": "2 cups ghee", "amount_heard": "1 cup"},
                    {"sentence": "u5", "heard": "gaajar", "name_en": "ghee on low heat", "amount_heard": "Do"},
                    {"sentence": "u6", "heard": "doodh", "name_en": "one two three four five six seven", "amount_heard": "Cup"},
                ],
                "details": [],
            }
        ],
        "tips": [],
    }
    rec_hi = check_and_build_recipe(sents_hi, ans_hi, language="hi_mixed")
    ings = rec_hi["ingredients"]
    assert ings[0]["name_kind"] == "translation" and ings[0]["name_en"] == "coriander"
    assert ings[1]["name_kind"] == "translation" and ings[1]["name_en"] == "mustard seeds"
    assert ings[2]["name_en"] is None and ings[2]["amount"]["status"] == "not_stated"
    # u4: V11 hides "2 cups ghee", V4 drops ungrounded "1 cup"
    assert ings[3]["name_en"] is None
    assert ings[3]["amount"]["status"] == "not_stated"
    assert "amount_unclear" in ings[3]["check"]
    # u5: V11 hides "ghee on low heat"; Do gaajar -> 2, no unit
    assert ings[4]["name_en"] is None
    assert ings[4]["amount"]["value"] == "2" and ings[4]["amount"]["unit"] is None
    # u6: V11 hides 7-word name; Cup doodh -> ambiguous/no_number
    assert ings[5]["name_en"] is None
    assert ings[5]["amount"]["status"] == "ambiguous"
    assert ings[5]["amount"]["reason"] == "no_number"

    # English normalized vs same
    sents_en = _sents("Add carrots and ghee.")
    ans_en = {
        "steps": [
            {
                "sentences": ["u1"],
                "ingredients": [
                    {"sentence": "u1", "heard": "carrots", "name_en": "carrot", "amount_heard": ""},
                    {"sentence": "u1", "heard": "ghee", "name_en": "ghee", "amount_heard": ""},
                ],
                "details": [],
            }
        ],
        "tips": [],
    }
    rec_en = check_and_build_recipe(sents_en, ans_en, language="en")
    assert rec_en["ingredients"][0]["name_kind"] == "normalized"
    assert rec_en["ingredients"][1]["name_kind"] == "same"


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Stir until it boils, do not add water.", ["negation"]),
        ("Stir until the milk dries up without burning.", ["negation"]),
        ("Paani mat daalo jab tak doodh sookh na jaaye.", ["negation"]),
        ("Do not add water if the pan is hot.", ["negation", "condition"]),
        ("Add salt or ghee.", ["option"]),
        ("Stir until it boils.", []),
        ("Unless it is dry, add no milk.", ["condition"]),
        ("Until the sauce thickens, keep stirring.", []),
        ("जब तक दूध सूख न जाए, पानी मत डालो।", ["negation"]),
        ("अगर सूख जाए तो घी या तेल डालो।", ["condition", "option"]),
    ],
)
def test_regression_V6_endpoint_clauses_and_cues(sentence, expected):
    assert set(detect_cues(sentence)) == set(expected)


def test_regression_V8_shared_vs_independent_amounts():
    # Case A: Independent identical quantities -> neither gets shared_amount
    s_a = _sents("Add 2 cups milk and 2 cups water.")
    r_a = check_and_build_recipe(
        s_a,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "2 cups"},
                        {"sentence": "u1", "heard": "water", "name_en": "water", "amount_heard": "2 cups"},
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    assert [i["check"] for i in r_a["ingredients"]] == [[], []]

    # Case B & C: One shared quantity for 2 or 3 ingredients -> all get shared_amount
    s_c = _sents("Add 1 cup milk, sugar and cream.")
    r_c = check_and_build_recipe(
        s_c,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "1 cup"},
                        {"sentence": "u1", "heard": "sugar", "name_en": "sugar", "amount_heard": "1 cup"},
                        {"sentence": "u1", "heard": "cream", "name_en": "cream", "amount_heard": "1 cup"},
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    assert all("shared_amount" in i["check"] for i in r_c["ingredients"])

    # Case D & F: Two independent quantities (English & Hindi) -> no shared_amount
    s_f = _sents("Do cup doodh, phir ek cup paani daalo.")
    r_f = check_and_build_recipe(
        s_f,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "doodh", "name_en": "milk", "amount_heard": "Do cup"},
                        {"sentence": "u1", "heard": "paani", "name_en": "water", "amount_heard": "ek cup"},
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="hi_mixed",
    )
    assert [i["check"] for i in r_f["ingredients"]] == [[], []]

    # Case E: Amount after two ingredients -> both get shared_amount
    s_e = _sents("Add milk and sugar, 2 cups.")
    r_e = check_and_build_recipe(
        s_e,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "2 cups"},
                        {"sentence": "u1", "heard": "sugar", "name_en": "sugar", "amount_heard": "2 cups"},
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    assert all("shared_amount" in i["check"] for i in r_e["ingredients"])

    # Case H: Repeated ingredient wording with distinct amounts -> no false shared_amount
    s_h = _sents("Add 2 cups milk and 1 cup milk.")
    r_h = check_and_build_recipe(
        s_h,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "2 cups"},
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "1 cup"},
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    assert [i["check"] for i in r_h["ingredients"]] == [[], []]


def test_regression_V9_size_vs_heat_and_unused_amounts():
    sents = _sents(
        "Chop one medium onion.",
        "Cook on medium heat.",
        "Keep the flame low.",
        "Cook for ten minutes.",
        "I made this yesterday.",
        "Add two cups of water.",
        "There are two people eating.",
        "Paani mat daalo, das minute pakao.",
        "एक मीडियम प्याज़ काटो।",
        "धीमी आंच पर पकाओ।",
    )
    ans = {
        "steps": [
            {
                "sentences": ["u1"],
                "ingredients": [{"sentence": "u1", "heard": "onion", "name_en": "onion", "amount_heard": "one medium"}],
                "details": [],
            },
            {"sentences": ["u2"], "ingredients": [], "details": []},
            {"sentences": ["u3"], "ingredients": [], "details": []},
            {
                "sentences": ["u4"],
                "ingredients": [],
                "details": [{"kind": "time", "sentence": "u4", "heard": "ten minutes"}],
            },
            {"sentences": ["u5"], "ingredients": [], "details": []},
            {
                "sentences": ["u6"],
                "ingredients": [{"sentence": "u6", "heard": "water", "name_en": "water", "amount_heard": "two cups"}],
                "details": [],
            },
            {"sentences": ["u7"], "ingredients": [], "details": []},
            {"sentences": ["u8"], "ingredients": [], "details": []},
            {
                "sentences": ["u9"],
                "ingredients": [{"sentence": "u9", "heard": "प्याज़", "name_en": "onion", "amount_heard": "एक मीडियम"}],
                "details": [],
            },
            {"sentences": ["u10"], "ingredients": [], "details": []},
        ],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="hi_mixed")
    steps = rec["steps"]

    # 1. Chop one medium onion -> no missed heat
    assert steps[0]["heat"] == {"status": "not_stated"}
    # 2. Cook on medium heat -> heat maybe_missed
    assert steps[1]["heat"] == {"status": "maybe_missed"}
    # 3. Keep the flame low -> heat maybe_missed
    assert steps[2]["heat"] == {"status": "maybe_missed"}
    # 4. Cook for ten minutes (already used) -> stated, not maybe_missed
    assert steps[3]["time"] == {"status": "stated", "heard": "ten minutes", "sentence": "u4"}
    # 5. I made this yesterday -> no false time warning
    assert steps[4]["time"] == {"status": "not_stated"}
    # 6. Add two cups of water (already used) -> no maybe_missed in please_check
    assert {"sentence": "u6", "reason": "maybe_missed"} not in rec["please_check"]
    # 7. Two people eating -> no false amount warning
    assert {"sentence": "u7", "reason": "maybe_missed"} not in rec["please_check"]
    # 8. V6-marked sentence u8 -> excluded from V9 time/amount warnings, marked negation
    assert steps[7]["time"] == {"status": "not_stated"}
    assert {"sentence": "u8", "reason": "negation"} in rec["please_check"]
    # 9. Hindi medium onion -> no missed heat; Hindi dheemi aanch -> heat maybe_missed
    assert steps[8]["heat"] == {"status": "not_stated"}
    assert steps[9]["heat"] == {"status": "maybe_missed"}

    # Unused amount in u6 when model missed it -> maybe_missed in please_check
    ans_missed_amt = {
        "steps": [{"sentences": ["u6"], "ingredients": [], "details": []}],
        "tips": [],
    }
    rec_missed = check_and_build_recipe([sents[5]], ans_missed_amt, language="en")
    assert {"sentence": "u6", "reason": "maybe_missed"} in rec_missed["please_check"]


@pytest.mark.parametrize(
    "conf_val,expect_misheard",
    [
        (0.59, True),
        (0.6, False),
        (0.61, False),
        (None, True),
        ("MISSING", True),
        ("0.4", True),
        ("bad", True),
        (-0.1, True),
        (1.5, True),
    ],
)
def test_regression_V7_confidence_edge_cases(conf_val, expect_misheard):
    sent = {"id": "u1", "start": 0.0, "end": 2.0, "text": "Add 2 cups milk."}
    if conf_val != "MISSING":
        sent["confidence"] = conf_val

    rec = check_and_build_recipe(
        [sent],
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "2 cups"}
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    ing = rec["ingredients"][0]
    if expect_misheard:
        assert "misheard" in ing["check"]
        assert ing["amount"]["status"] == "ambiguous"
        assert ing["amount"]["value"] is None
    else:
        assert "misheard" not in ing["check"]
        assert ing["amount"]["status"] == "stated"
        assert ing["amount"]["value"] == "2"


def _transcribe_items(word_conf_pairs):
    """Build realistic Transcribe results.items from [(word, punct_or_None, conf), ...]."""
    items = []
    t = 0.0
    for word, punct, conf in word_conf_pairs:
        alt = {"content": word}
        if conf != "__OMIT__":
            alt["confidence"] = conf
        items.append({
            "type": "pronunciation",
            "start_time": f"{t:.2f}",
            "end_time": f"{t + 0.3:.2f}",
            "alternatives": [alt],
        })
        t += 0.4
        if punct:
            items.append({
                "type": "punctuation",
                "alternatives": [{"content": punct, "confidence": "0.0"}],
            })
    return {"results": {"items": items}}


def test_regression_V7_phrase_specific_confidence_unrelated_low_word():
    from transcript import build_sentences, build_fallback_recipe
    from gemini import build_request_payload

    # Requirement 1 & 10: unrelated word has confidence 0.08; sentence confidence is 0.08;
    # ingredient ("green peas") and amount ("2 cups") are >= 0.90 and must NOT be misheard.
    tx = _transcribe_items([
        ("And", None, "0.95"),
        ("2", None, "0.96"),
        ("cups", None, "0.94"),
        ("fresh", None, "0.08"),
        ("green", None, "0.92"),
        ("peas", ".", "0.91"),
    ])
    sentences = build_sentences(tx)
    assert sentences[0]["confidence"] == 0.08

    # Gemini payload must not include internal _word_confs metadata
    payload = build_request_payload(sentences)
    assert "_word_confs" not in payload["input"]
    assert "0.08" not in payload["input"]

    rec = check_and_build_recipe(
        sentences,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "green peas", "name_en": "green peas", "amount_heard": "2 cups"}
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="en",
    )
    ing = rec["ingredients"][0]
    assert "misheard" not in ing["check"]
    assert ing["amount"]["status"] == "stated"
    assert ing["amount"]["value"] == "2"
    assert ing["amount"]["unit"] == "cup"
    # User-facing recipe sentences must never expose internal _word_confs
    assert "_word_confs" not in rec["sentences"][0]
    assert rec["sentences"][0]["confidence"] == 0.08

    fb = build_fallback_recipe(sentences, language="en")
    assert "_word_confs" not in fb["sentences"][0]


def test_regression_V7_independent_ingredient_and_amount_confidence():
    from transcript import build_sentences

    # Requirement 2 & 4: ingredient word low (0.45), amount words high (>= 0.90)
    tx_ing_low = _transcribe_items([
        ("Add", None, "0.95"),
        ("2", None, "0.94"),
        ("cups", None, "0.93"),
        ("ghee", ".", "0.45"),
    ])
    sents_ing_low = build_sentences(tx_ing_low)
    rec_ing_low = check_and_build_recipe(
        sents_ing_low,
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "ghee", "name_en": "ghee", "amount_heard": "2 cups"}], "details": []}],
            "tips": [],
        },
        language="en",
    )
    ing1 = rec_ing_low["ingredients"][0]
    assert "misheard" in ing1["check"]
    assert ing1["amount"]["status"] == "stated"
    assert ing1["amount"]["value"] == "2"
    assert ing1["amount"]["unit"] == "cup"

    # Requirement 3 & 5: amount word low (0.45), ingredient word high (0.95)
    tx_amt_low = _transcribe_items([
        ("Add", None, "0.95"),
        ("2", None, "0.45"),
        ("cups", None, "0.93"),
        ("ghee", ".", "0.95"),
    ])
    sents_amt_low = build_sentences(tx_amt_low)
    rec_amt_low = check_and_build_recipe(
        sents_amt_low,
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "ghee", "name_en": "ghee", "amount_heard": "2 cups"}], "details": []}],
            "tips": [],
        },
        language="en",
    )
    ing2 = rec_amt_low["ingredients"][0]
    assert "misheard" in ing2["check"]
    assert ing2["amount"]["status"] == "ambiguous"
    assert ing2["amount"]["reason"] == "misheard"
    assert ing2["amount"]["value"] is None


@pytest.mark.parametrize(
    "conf_val,expect_misheard",
    [
        ("0.6", False),
        ("0.59", True),
        (None, True),
        ("__OMIT__", True),
        ("bad", True),
        ("NaN", True),
        ("-0.1", True),
        ("1.2", True),
    ],
)
def test_regression_V7_phrase_token_confidence_boundaries_and_malformed(conf_val, expect_misheard):
    from transcript import build_sentences

    # Requirement 6, 7, 8: boundary 0.6 vs 0.59, plus None/missing/malformed/NaN/out-of-range
    tx = _transcribe_items([
        ("Add", None, "0.95"),
        ("2", None, "0.95"),
        ("cups", None, "0.95"),
        ("milk", ".", conf_val),
    ])
    sents = build_sentences(tx)
    rec = check_and_build_recipe(
        sents,
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "milk", "name_en": "milk", "amount_heard": "2 cups"}], "details": []}],
            "tips": [],
        },
        language="en",
    )
    ing = rec["ingredients"][0]
    if expect_misheard:
        assert "misheard" in ing["check"]
    else:
        assert "misheard" not in ing["check"]
    # Amount ("2 cups") remains high-confidence regardless of milk's confidence
    assert ing["amount"]["status"] == "stated"
    assert ing["amount"]["value"] == "2"


def test_regression_V7_punctuation_repeated_words_and_devanagari_alignment():
    from transcript import build_sentences

    # Requirement 9: repeated words ("ghee"), punctuation, and Hindi/Devanagari tokens
    tx = _transcribe_items([
        ("पहले", None, "0.95"),
        ("घी", ",", "0.94"),
        ("फिर", None, "0.10"),
        ("दो", None, "0.92"),
        ("कप", None, "0.93"),
        ("घी", "।", "0.40"),
    ])
    sents = build_sentences(tx)
    assert sents[0]["confidence"] == 0.10

    rec = check_and_build_recipe(
        sents,
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "घी", "name_en": "ghee", "amount_heard": "दो कप"}
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="hi_mixed",
    )
    ing = rec["ingredients"][0]
    # Picked the second "घी" (0.40) right after "दो कप" (0.92, 0.93)
    assert "misheard" in ing["check"]
    assert ing["amount"]["status"] == "stated"
    assert ing["amount"]["value"] == "2"
    assert ing["amount"]["unit"] == "cup"

    # Now flip: second "घी" is 0.95 while first "घी" is 0.20
    tx_flip = _transcribe_items([
        ("पहले", None, "0.95"),
        ("घी", ",", "0.20"),
        ("फिर", None, "0.10"),
        ("दो", None, "0.92"),
        ("कप", None, "0.93"),
        ("घी", "।", "0.95"),
    ])
    rec_flip = check_and_build_recipe(
        build_sentences(tx_flip),
        {
            "steps": [
                {
                    "sentences": ["u1"],
                    "ingredients": [
                        {"sentence": "u1", "heard": "घी", "name_en": "ghee", "amount_heard": "दो कप"}
                    ],
                    "details": [],
                }
            ],
            "tips": [],
        },
        language="hi_mixed",
    )
    ing_flip = rec_flip["ingredients"][0]
    assert "misheard" not in ing_flip["check"]
    assert ing_flip["amount"]["status"] == "stated"
    assert ing_flip["amount"]["value"] == "2"


def test_regression_V7_widened_amount_phrase_confidence():
    from transcript import build_sentences

    # Rule 3 widens "2 cups" left to "about 2 cups"; low-confidence "about" (0.35)
    # must trigger Rule 4 (ambiguous / misheard) under DESIGN_HACKATHON.md §9.5.
    tx_low_about = _transcribe_items([
        ("Add", None, "0.95"),
        ("about", None, "0.35"),
        ("2", None, "0.94"),
        ("cups", None, "0.93"),
        ("of", None, "0.95"),
        ("sugar", ".", "0.96"),
    ])
    rec_low = check_and_build_recipe(
        build_sentences(tx_low_about),
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "sugar", "name_en": "sugar", "amount_heard": "2 cups"}], "details": []}],
            "tips": [],
        },
        language="en",
    )
    ing_low = rec_low["ingredients"][0]
    assert ing_low["amount"]["status"] == "ambiguous"
    assert ing_low["amount"]["reason"] == "misheard"
    assert ing_low["amount"]["heard"] == "about 2 cups"
    assert ing_low["amount"]["value"] is None
    assert "misheard" in ing_low["check"]

    # Contrast: unrelated "Add" is 0.35 while "about 2 cups" are all >= 0.93 -> approximate, no misheard
    tx_low_unrelated = _transcribe_items([
        ("Add", None, "0.35"),
        ("about", None, "0.95"),
        ("2", None, "0.94"),
        ("cups", None, "0.93"),
        ("of", None, "0.95"),
        ("sugar", ".", "0.96"),
    ])
    rec_ok = check_and_build_recipe(
        build_sentences(tx_low_unrelated),
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "sugar", "name_en": "sugar", "amount_heard": "2 cups"}], "details": []}],
            "tips": [],
        },
        language="en",
    )
    ing_ok = rec_ok["ingredients"][0]
    assert "misheard" not in ing_ok["check"]
    assert ing_ok["amount"]["status"] == "approximate"
    assert ing_ok["amount"]["value"] == "2"
    assert ing_ok["amount"]["unit"] == "cup"


def test_regression_V7_unicode_normalization_offset_and_conservative_fallback():
    from transcript import build_sentences

    # Tokens with Devanagari combining marks + "1½" (where normalize_text expands "1½" -> "1 1/2")
    # Unrelated "ताज़ा" has 0.15; "1½", "चम्मच", "घी" are >= 0.90.
    tx = _transcribe_items([
        ("ताज़ा", None, "0.15"),
        ("1½", None, "0.94"),
        ("चम्मच", None, "0.93"),
        ("घी", None, "0.95"),
        ("डालें", "।", "0.96"),
    ])
    sents = build_sentences(tx)
    rec = check_and_build_recipe(
        sents,
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "घी", "name_en": "ghee", "amount_heard": "1½ चम्मच"}], "details": []}],
            "tips": [],
        },
        language="hi_mixed",
    )
    ing = rec["ingredients"][0]
    assert "misheard" not in ing["check"]
    assert ing["amount"]["status"] == "stated"
    assert ing["amount"]["value"] == "3/2"
    assert ing["amount"]["unit"] == "spoon"

    # Conservative fallback when _word_confs alignment is missing/empty despite high sentence confidence
    broken_sent = dict(sents[0])
    broken_sent["confidence"] = 0.95
    broken_sent["_word_confs"] = []
    rec_broken = check_and_build_recipe(
        [broken_sent],
        {
            "steps": [{"sentences": ["u1"], "ingredients": [{"sentence": "u1", "heard": "घी", "name_en": "ghee", "amount_heard": "1½ चम्मच"}], "details": []}],
            "tips": [],
        },
        language="hi_mixed",
    )
    ing_broken = rec_broken["ingredients"][0]
    assert "misheard" in ing_broken["check"]
    assert ing_broken["amount"]["status"] == "ambiguous"
    assert ing_broken["amount"]["reason"] == "misheard"
    assert ing_broken["amount"]["value"] is None



# --- FX-06: V7 on time, heat and done-when phrases (Please check, detail kept) ---

def _detail_recipe(words, details):
    from transcript import build_sentences

    sentences = build_sentences(_transcribe_items(words))
    ans = {
        "steps": [{"sentences": [s["id"] for s in sentences], "ingredients": [], "details": details}],
        "tips": [],
    }
    return check_and_build_recipe(sentences, ans, language="en")


@pytest.mark.parametrize(
    "medium_conf, expect_flag",
    [("0.594", True), ("0.59", True), ("0.60", False), ("0.61", False), ("0.99", False)],
)
def test_FX06_heat_phrase_low_confidence_adds_please_check(medium_conf, expect_flag):
    rec = _detail_recipe(
        [("Heat", None, "0.99"), ("on", None, "0.99"), ("medium", None, medium_conf), ("flame", ".", "0.99")],
        [{"kind": "heat", "sentence": "u1", "heard": "medium flame"}],
    )
    # The detail is shown as said, never removed or downgraded.
    assert rec["steps"][0]["heat"] == {"status": "stated", "heard": "medium flame", "sentence": "u1"}
    flags = [pc for pc in rec["please_check"] if pc["reason"] == "misheard"]
    assert flags == ([{"sentence": "u1", "reason": "misheard"}] if expect_flag else [])


def test_FX06_low_word_outside_the_detail_phrase_adds_nothing():
    rec = _detail_recipe(
        [("Stirring", None, "0.20"), ("on", None, "0.99"), ("low", None, "0.99"), ("flame", ".", "0.99")],
        [{"kind": "heat", "sentence": "u1", "heard": "low flame"}],
    )
    assert rec["steps"][0]["heat"]["status"] == "stated"
    assert rec["please_check"] == []


def test_FX06_time_and_done_when_one_flag_per_sentence():
    rec = _detail_recipe(
        [
            ("Cook", None, "0.99"), ("for", None, "0.99"), ("5", None, "0.30"), ("minutes", None, "0.99"),
            ("until", None, "0.99"), ("golden", None, "0.40"), ("brown", ".", "0.99"),
        ],
        [
            {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
            {"kind": "done_when", "sentence": "u1", "heard": "golden brown"},
        ],
    )
    step = rec["steps"][0]
    assert step["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert step["done_when"] == {"status": "stated", "heard": "golden brown", "sentence": "u1"}
    assert rec["please_check"] == [{"sentence": "u1", "reason": "misheard"}]


def test_FX06_dropped_detail_raises_no_flag():
    # A detail that fails V4 (not an exact copy) is dropped and gets no misheard flag.
    rec = _detail_recipe(
        [("Heat", None, "0.99"), ("on", None, "0.99"), ("medium", None, "0.30"), ("flame", ".", "0.99")],
        [{"kind": "heat", "sentence": "u1", "heard": "high flame"}],
    )
    assert rec["steps"][0]["heat"]["status"] != "stated"
    assert {"sentence": "u1", "reason": "misheard"} not in rec["please_check"]


def test_FX06_high_confidence_time_and_done_when_and_malformed_and_negation():
    # High-confidence time and done_when are kept without misheard flags.
    rec_hi = _detail_recipe(
        [
            ("Cook", None, "0.99"), ("5", None, "0.80"), ("minutes", None, "0.90"),
            ("until", None, "0.99"), ("golden", None, "0.60"), ("brown", ".", "0.99"),
        ],
        [
            {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
            {"kind": "done_when", "sentence": "u1", "heard": "golden brown"},
        ],
    )
    assert rec_hi["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec_hi["steps"][0]["done_when"] == {"status": "stated", "heard": "golden brown", "sentence": "u1"}
    assert rec_hi["please_check"] == []

    # Missing word confidence fails conservatively to misheard while keeping detail.
    rec_missing = _detail_recipe(
        [("Cook", None, "0.99"), ("5", None, None), ("minutes", ".", "0.90")],
        [{"kind": "time", "sentence": "u1", "heard": "5 minutes"}],
    )
    assert rec_missing["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec_missing["please_check"] == [{"sentence": "u1", "reason": "misheard"}]

    # V6 negation sentence keeps negation flag and drops the detail without adding misheard.
    rec_neg = _detail_recipe(
        [("Do", None, "0.99"), ("not", None, "0.99"), ("use", None, "0.99"), ("high", None, "0.40"), ("flame", ".", "0.90")],
        [{"kind": "heat", "sentence": "u1", "heard": "high flame"}],
    )
    assert rec_neg["steps"][0]["heat"]["status"] != "stated"
    assert rec_neg["please_check"] == [{"sentence": "u1", "reason": "negation"}]


# --- FX-05: V9 missing completion-endpoint detection (Option A) ---

def _endpoint_recipe(step_sentences, details_list):
    sentences = [
        {"id": sid, "start": float(idx), "end": float(idx) + 0.8, "text": txt, "confidence": 0.95}
        for idx, (sid, txt) in enumerate(step_sentences)
    ]
    ans = {
        "steps": [{"sentences": [sid for sid, _ in step_sentences], "ingredients": [], "details": details_list}],
        "tips": [],
    }
    return check_and_build_recipe(sentences, ans, language="hi_mixed")


def test_FX05_T05a_missed_hindi_endpoint_flagged_maybe_missed():
    rec = _endpoint_recipe(
        [("s1", "प्याज़ भूनिए"), ("s2", "जब तक प्याज़ गोल्डन न हो जाए")],
        [],
    )
    assert rec["steps"][0]["done_when"] == {"status": "maybe_missed"}


def test_FX05_T05b_returned_endpoint_preserved():
    rec = _endpoint_recipe(
        [("s1", "प्याज़ भूनिए"), ("s2", "जब तक प्याज़ गोल्डन न हो जाए")],
        [{"kind": "done_when", "sentence": "s2", "heard": "प्याज़ गोल्डन न हो जाए"}],
    )
    assert rec["steps"][0]["done_when"] == {
        "status": "stated",
        "heard": "प्याज़ गोल्डन न हो जाए",
        "sentence": "s2",
    }


def test_FX05_T05c_v6_sentence_skipped_for_endpoint_v9():
    rec = _endpoint_recipe(
        [("s1", "until golden, don't add water")],
        [],
    )
    assert rec["steps"][0]["done_when"] == {"status": "not_stated"}
    assert {"sentence": "s1", "reason": "negation"} in rec["please_check"]
    assert {"sentence": "s1", "reason": "maybe_missed"} not in rec["please_check"]


def test_FX05_T05d_whole_phrase_only_no_substring_false_positive():
    rec = _endpoint_recipe(
        [("s1", "जब तकिया रखें")],
        [],
    )
    assert rec["steps"][0]["done_when"] == {"status": "not_stated"}


def test_FX05_T05e_english_endpoint_and_non_endpoint_control():
    sentences = [
        {"id": "s1", "start": 0.0, "end": 1.0, "text": "Stir until soft.", "confidence": 0.95},
        {"id": "s2", "start": 2.0, "end": 3.0, "text": "Stir occasionally.", "confidence": 0.95},
    ]
    ans = {
        "steps": [
            {"sentences": ["s1"], "ingredients": [], "details": []},
            {"sentences": ["s2"], "ingredients": [], "details": []},
        ],
        "tips": [],
    }
    rec = check_and_build_recipe(sentences, ans, language="en")
    assert rec["steps"][0]["done_when"] == {"status": "maybe_missed"}
    assert rec["steps"][1]["done_when"] == {"status": "not_stated"}


# --- FX-07: Within-step sentence order and defensive timestamps (P-36) ---

def _order_sentences(n=4):
    return [
        {"id": f"u{i}", "start": float(i - 1) * 2.0, "end": float(i - 1) * 2.0 + 1.5, "text": f"Step text {i}.", "confidence": 0.95}
        for i in range(1, n + 1)
    ]


def test_FX07_T07a_out_of_order_sentences_sorted_and_times_non_inverted():
    sents = _order_sentences(3)
    ans = {
        "steps": [{"sentences": ["u3", "u1"], "ingredients": [], "details": []}],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    step = rec["steps"][0]
    assert step["sentences"] == ["u1", "u3"]
    assert step["start"] == sents[0]["start"]
    assert step["end"] == sents[2]["end"]
    assert step["start"] <= step["end"]


def test_FX07_T07b_step_placement_and_ingredient_renumbering():
    sents = [
        {"id": "u1", "start": 0.0, "end": 1.5, "text": "Add chopped onion now.", "confidence": 0.95},
        {"id": "u2", "start": 2.0, "end": 3.5, "text": "Heat the oil first.", "confidence": 0.95},
        {"id": "u3", "start": 4.0, "end": 5.5, "text": "Stir well now.", "confidence": 0.95},
    ]
    ans = {
        "steps": [
            {
                "sentences": ["u3", "u1"],
                "ingredients": [{"sentence": "u1", "heard": "onion", "name_en": "onion", "amount_heard": ""}],
                "details": [],
            },
            {
                "sentences": ["u2"],
                "ingredients": [{"sentence": "u2", "heard": "oil", "name_en": "oil", "amount_heard": ""}],
                "details": [],
            },
        ],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert [s["sentences"] for s in rec["steps"]] == [["u1", "u3"], ["u2"]]
    assert [s["n"] for s in rec["steps"]] == [1, 2]
    ing_by_heard = {i["heard"]: i for i in rec["ingredients"]}
    assert ing_by_heard["onion"]["step"] == 1
    assert ing_by_heard["oil"]["step"] == 2


def test_FX07_T07c_ascending_order_preserved():
    sents = _order_sentences(4)
    ans = {
        "steps": [
            {"sentences": ["u1", "u2"], "ingredients": [], "details": []},
            {"sentences": ["u3", "u4"], "ingredients": [], "details": []},
        ],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert rec["steps"][0]["sentences"] == ["u1", "u2"]
    assert rec["steps"][0]["start"] == 0.0 and rec["steps"][0]["end"] == 3.5
    assert rec["steps"][1]["sentences"] == ["u3", "u4"]
    assert rec["steps"][1]["start"] == 4.0 and rec["steps"][1]["end"] == 7.5


def test_FX07_T07d_v6_negation_preserved_and_single_sentence_boundary():
    sents = [
        {"id": "u1", "start": 0.0, "end": 1.5, "text": "Do not add water here.", "confidence": 0.95},
        {"id": "u2", "start": 2.0, "end": 3.5, "text": "Stir the pan.", "confidence": 0.95},
        {"id": "u3", "start": 4.0, "end": 5.5, "text": "Cook on low flame.", "confidence": 0.95},
    ]
    ans = {
        "steps": [
            {"sentences": ["u3", "u1"], "ingredients": [], "details": []},
            {"sentences": ["u2"], "ingredients": [], "details": []},
        ],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    s1, s2 = rec["steps"]
    assert s1["sentences"] == ["u1", "u3"]
    assert s1["start"] == 0.0 and s1["end"] == 5.5 and s1["start"] <= s1["end"]
    assert s2["sentences"] == ["u2"]
    assert s2["start"] == 2.0 and s2["end"] == 3.5 and s2["start"] <= s2["end"]
    assert rec["please_check"] == [{"sentence": "u1", "reason": "negation"}]


# --- FX-08: Flag additional valid time/heat details instead of silently dropping (P-40) ---

def test_FX08_T08a_additional_valid_time_and_heat_details_flagged():
    # Two valid time details across separate sentences
    sents_time = [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Cook for कम से कम 5 मिनट now.", "confidence": 0.95},
        {"id": "u2", "start": 2.5, "end": 4.5, "text": "Then simmer 5 मिनट more.", "confidence": 0.95},
    ]
    ans_time = {
        "steps": [{
            "sentences": ["u1", "u2"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "कम से कम 5 मिनट"},
                {"kind": "time", "sentence": "u2", "heard": "5 मिनट"},
            ],
        }],
        "tips": [],
    }
    rec_t = check_and_build_recipe(sents_time, ans_time, language="hi_mixed")
    assert rec_t["steps"][0]["time"] == {"status": "stated", "heard": "कम से कम 5 मिनट", "sentence": "u1"}
    assert rec_t["please_check"] == [{"sentence": "u2", "reason": "maybe_missed"}]

    # Two valid heat details in separate sentences
    sents_heat = [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Start on high flame.", "confidence": 0.95},
        {"id": "u2", "start": 2.5, "end": 4.5, "text": "Reduce to low flame.", "confidence": 0.95},
    ]
    ans_heat = {
        "steps": [{
            "sentences": ["u1", "u2"],
            "ingredients": [],
            "details": [
                {"kind": "heat", "sentence": "u1", "heard": "high flame"},
                {"kind": "heat", "sentence": "u2", "heard": "low flame"},
            ],
        }],
        "tips": [],
    }
    rec_h = check_and_build_recipe(sents_heat, ans_heat, language="en")
    assert rec_h["steps"][0]["heat"] == {"status": "stated", "heard": "high flame", "sentence": "u1"}
    assert rec_h["please_check"] == [{"sentence": "u2", "reason": "maybe_missed"}]

    # Two valid time details in the SAME sentence
    sents_same = [{"id": "u1", "start": 0.0, "end": 3.0, "text": "Cook 5 minutes then simmer 2 minutes.", "confidence": 0.95}]
    ans_same = {
        "steps": [{
            "sentences": ["u1"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                {"kind": "time", "sentence": "u1", "heard": "2 minutes"},
            ],
        }],
        "tips": [],
    }
    rec_same = check_and_build_recipe(sents_same, ans_same, language="en")
    assert rec_same["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec_same["please_check"] == [{"sentence": "u1", "reason": "maybe_missed"}]


def test_FX08_T08b_deduplicates_maybe_missed_with_v9():
    sents = [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Cook for 5 minutes.", "confidence": 0.95},
        {"id": "u2", "start": 2.5, "end": 4.5, "text": "Add 2 cups water and simmer 3 minutes.", "confidence": 0.95},
    ]
    ans = {
        "steps": [{
            "sentences": ["u1", "u2"],
            "ingredients": [],  # V9 unused amount in u2 also triggers maybe_missed for u2
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                {"kind": "time", "sentence": "u2", "heard": "3 minutes"},
            ],
        }],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert rec["please_check"] == [{"sentence": "u2", "reason": "maybe_missed"}]


def test_FX08_T08c_invalid_additional_details_v3_v4_v5_v6_raise_no_fx08_flag():
    from check import check_and_build_recipe_with_stats

    sents = [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Cook for 5 minutes.", "confidence": 0.95},
        {"id": "u2", "start": 2.5, "end": 4.5, "text": "Stir on medium flame.", "confidence": 0.95},
        {"id": "u3", "start": 5.0, "end": 7.0, "text": "Do not cook 10 minutes.", "confidence": 0.95},
        {"id": "u4", "start": 7.5, "end": 9.0, "text": "Serve hot now.", "confidence": 0.95},
    ]
    ans = {
        "steps": [{
            "sentences": ["u1", "u2", "u3"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                # V3: u4 is outside this step
                {"kind": "time", "sentence": "u4", "heard": "hot"},
                # V4: phrase not in u2
                {"kind": "time", "sentence": "u2", "heard": "10 minutes"},
                # V5: missing time unit in u2
                {"kind": "time", "sentence": "u2", "heard": "medium flame"},
                # V6: u3 has negation ("Do not")
                {"kind": "time", "sentence": "u3", "heard": "10 minutes"},
            ],
        }],
        "tips": ["u4"],
    }
    rec, stats = check_and_build_recipe_with_stats(sents, ans, language="en")
    assert rec["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec["please_check"] == [{"sentence": "u3", "reason": "negation"}]
    assert stats == {"drop_v3": 1, "drop_v4": 1, "drop_v6": 1, "drop_v11": 0}


def test_FX08_T08d_exact_duplicate_detail_raises_no_maybe_missed():
    sents = [{"id": "u1", "start": 0.0, "end": 2.0, "text": "Cook for 5 minutes.", "confidence": 0.95}]
    ans = {
        "steps": [{
            "sentences": ["u1"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
            ],
        }],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert rec["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec["please_check"] == []


def test_FX08_T08e_first_detail_preserved_with_fx06_confidence_and_second_flagged():
    from transcript import build_sentences

    sents = build_sentences(_transcribe_items([
        ("Cook", None, "0.99"), ("for", None, "0.99"), ("5", None, "0.40"), ("minutes", ".", "0.99"),
        ("Simmer", None, "0.99"), ("on", None, "0.99"), ("low", None, "0.99"), ("flame", None, "0.99"),
        ("for", None, "0.99"), ("2", None, "0.99"), ("minutes", ".", "0.99"),
    ]))
    ans = {
        "steps": [{
            "sentences": ["u1", "u2"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                {"kind": "time", "sentence": "u2", "heard": "2 minutes"},
            ],
        }],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert rec["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec["please_check"] == [
        {"sentence": "u1", "reason": "misheard"},
        {"sentence": "u2", "reason": "maybe_missed"},
    ]


def test_FX08_T08f_single_detail_behavior_unchanged():
    sents = [{"id": "u1", "start": 0.0, "end": 2.0, "text": "Cook 5 minutes on low flame.", "confidence": 0.95}]
    ans = {
        "steps": [{
            "sentences": ["u1"],
            "ingredients": [],
            "details": [
                {"kind": "time", "sentence": "u1", "heard": "5 minutes"},
                {"kind": "heat", "sentence": "u1", "heard": "low flame"},
            ],
        }],
        "tips": [],
    }
    rec = check_and_build_recipe(sents, ans, language="en")
    assert rec["steps"][0]["time"] == {"status": "stated", "heard": "5 minutes", "sentence": "u1"}
    assert rec["steps"][0]["heat"] == {"status": "stated", "heard": "low flame", "sentence": "u1"}
    assert rec["please_check"] == []
