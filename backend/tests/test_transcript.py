"""Offline tests for backend/transcript.py (CF-02, FH-01)."""

import copy
import json
import os
import pytest

from transcript import (
    MAX_SENTENCES_LIMIT,
    TranscriptError,
    build_fallback_recipe,
    build_sentences,
)

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
C1_TRANSCRIPT_PATH = os.path.join(
    os.path.dirname(__file__),
    "fixtures",
    "C1-transcript.json",
)


def _make_items(words, start_t=0.0, step=0.4, gap=0.1, conf=0.95):
    """Helper to build Transcribe-style items from a list of (word, punct, custom_gap)."""
    items = []
    t = start_t
    for entry in words:
        if isinstance(entry, str):
            w, punct, g = entry, "", gap
        elif len(entry) == 2:
            w, punct, g = entry[0], entry[1], gap
        else:
            w, punct, g = entry
        t += g
        items.append({
            "type": "pronunciation",
            "start_time": f"{t:.2f}",
            "end_time": f"{t + step:.2f}",
            "alternatives": [{"content": w, "confidence": f"{conf:.3f}"}],
        })
        t += step
        if punct:
            items.append({
                "type": "punctuation",
                "alternatives": [{"content": punct, "confidence": "0.0"}],
            })
    return items


def test_CF02_c1_saved_transcript_preserves_all_words_and_times():
    with open(C1_TRANSCRIPT_PATH, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    snapshot = copy.deepcopy(data)

    sentences = build_sentences(data)
    assert data == snapshot  # transcript file data untouched
    assert 1 <= len(sentences) <= MAX_SENTENCES_LIMIT
    assert [s["id"] for s in sentences] == [f"u{i}" for i in range(1, len(sentences) + 1)]

    # Verify every pronunciation word is preserved in exact order
    orig_words = [
        it["alternatives"][0]["content"]
        for it in data["results"]["items"]
        if it["type"] == "pronunciation"
    ]
    reconstructed_words = []
    for s in sentences:
        assert s["start"] <= s["end"]
        assert 0.0 <= s["confidence"] <= 1.0
        for tok in s["text"].split():
            reconstructed_words.append(tok.rstrip(".,?!।"))
    assert reconstructed_words == orig_words


def test_CF02_short_word_joins_shorter_gap_neighbor():
    items = _make_items([
        ("First", "", 0.0), ("heat", "", 0.1), ("the", "", 0.1), ("pan", ".", 0.1),
        ("Haan", ".", 0.2),  # 0.2 s gap from pan, 0.8 s gap to Next
        ("Next", "", 0.8), ("add", "", 0.1), ("some", "", 0.1), ("oil", ".", 0.1),
    ])
    sentences = build_sentences(items)
    assert len(sentences) == 2
    assert sentences[0]["text"] == "First heat the pan. Haan."
    assert sentences[1]["text"] == "Next add some oil."


def test_CF02_short_word_with_3s_gaps_on_both_sides_stays_alone():
    items = _make_items([
        ("First", "", 0.0), ("heat", "", 0.1), ("the", "", 0.1), ("pan", ".", 0.1),
        ("Haan", ".", 3.2),
        ("Next", "", 3.2), ("add", "", 0.1), ("some", "", 0.1), ("oil", ".", 0.1),
    ])
    sentences = build_sentences(items)
    assert len(sentences) == 3
    assert sentences[1]["text"] == "Haan."


def test_CF02_pause_over_1_5s_splits_without_punctuation():
    items = _make_items([
        ("Heat", "", 0.0), ("the", "", 0.1), ("pan", "", 0.1),
        ("add", "", 2.0), ("the", "", 0.1), ("ghee", "", 0.1),
    ])
    sentences = build_sentences(items)
    assert len(sentences) == 2
    assert sentences[0]["text"] == "Heat the pan"
    assert sentences[1]["text"] == "add the ghee"


def test_CF02_70_words_no_punctuation_splits_at_largest_gaps():
    words = [(f"w{i}", "", 0.8 if i in (20, 45) else 0.1) for i in range(70)]
    items = _make_items(words)
    sentences = build_sentences(items)
    assert len(sentences) >= 3
    for s in sentences:
        assert len(s["text"].split()) <= 30
    assert " ".join(s["text"] for s in sentences) == " ".join(f"w{i}" for i in range(70))


def test_CF02_hinglish_and_devanagari_punctuation_preserved_untranslated():
    items = _make_items([
        ("Ab", "", 0.0), ("isme", "", 0.1), ("do", "", 0.1), ("cup", "", 0.1),
        ("milk", "", 0.1), ("daalo", ",", 0.1), ("phir", "", 0.1), ("slow", "", 0.1),
        ("flame", "", 0.1), ("pe", "", 0.1), ("cook", "", 0.1), ("karo", "।", 0.1),
        ("Ready", "!", 0.1), ("Hai", "?", 0.1), ("na", "", 0.1), ("ji", ".", 0.1),
    ])
    sentences = build_sentences(items)
    joined = " ".join(s["text"] for s in sentences)
    assert "Ab isme do cup milk daalo, phir slow flame pe cook karo।" in joined


def test_FH01_empty_two_words_and_malformed_inputs():
    assert build_sentences({"results": {"items": []}}) == []
    assert build_sentences([]) == []

    two_words = _make_items([("Add", "", 0.0), ("salt", ".", 0.1)])
    sents = build_sentences(two_words)
    assert len(sents) == 1
    assert sents[0]["text"] == "Add salt."

    with pytest.raises(TranscriptError):
        build_sentences("not-a-dict-or-list")


def test_CF02_missing_timestamps_and_confidence_handled_safely():
    items = [
        {"type": "pronunciation", "alternatives": [{"content": "Hello"}]},
        {"type": "pronunciation", "alternatives": [{"content": "world", "confidence": "bad"}]},
        {"type": "punctuation", "alternatives": [{"content": "."}]},
    ]
    sents = build_sentences(items)
    assert len(sents) == 1
    assert sents[0]["text"] == "Hello world."
    assert sents[0]["start"] == 0.0
    assert sents[0]["end"] == 0.0
    assert sents[0]["confidence"] == 0.0


def test_FH01_fallback_recipe_splits_at_3s_or_4_sentences():
    sents = [
        {"id": f"u{i}", "start": float(i), "end": float(i) + 0.5, "text": f"s{i}", "confidence": 0.9}
        for i in range(1, 6)
    ]
    # Gap between u2 (end 2.5) and u3 (start 6.0) >= 3.0 s
    sents[2]["start"] = 6.0
    sents[2]["end"] = 6.5
    sents[3]["start"] = 7.0
    sents[3]["end"] = 7.5
    sents[4]["start"] = 8.0
    sents[4]["end"] = 8.5

    recipe = build_fallback_recipe(sents, language="en")
    assert recipe["version"] == "h1"
    assert recipe["organized_by"] == "code"
    assert recipe["ingredients"] == []
    assert [st["sentences"] for st in recipe["steps"]] == [["u1", "u2"], ["u3", "u4", "u5"]]
