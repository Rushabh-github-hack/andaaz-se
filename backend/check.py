"""Model output validation (V1-V11), cue checks, and recipe assembly.

Implements DESIGN_HACKATHON.md §9.4, §9.9, §9.10, and §12.2.
Standard library only.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from amounts import parse_amount
from words import (
    BEFORE_UNIT_ONLY,
    CONDITION_WORDS,
    END_POINT_PHRASES,
    HEAT_LEVEL_WORDS,
    HEAT_WORDS,
    HUNDRED_WORDS,
    NEGATION_WORDS,
    NUMBER_WORDS,
    OPTION_WORDS,
    PART_FRACTIONS,
    PEOPLE_WORDS,
    TIME_UNITS,
    UNIT_MAP,
    WHOLE_FRACTIONS,
    normalize_text,
)

MAX_STEPS = 25
_DETAIL_KINDS = frozenset({"time", "heat", "done_when"})
_BOUNDARY_CHARS = frozenset(" \t\n\r.,;:!?।\"'()[]{}-–—/\\")


class ValidationError(ValueError):
    """Raised when V1 or V2 fails and the whole Gemini answer must be dropped."""

    def __init__(self, message: str, v1_code: str = "schema") -> None:
        super().__init__(message)
        self.v1_code = v1_code


def _is_str_list(val: Any) -> bool:
    return isinstance(val, list) and all(isinstance(x, str) for x in val)


def _find_all_word_boundaries(text: str, phrase: str) -> list[int]:
    """Return all start indices of phrase in text at word/punctuation boundaries."""
    if not phrase or not text:
        return []
    positions: list[int] = []
    idx = 0
    low_text = text.lower()
    low_phrase = phrase.lower()
    plen = len(low_phrase)
    tlen = len(low_text)
    while idx <= tlen - plen:
        pos = low_text.find(low_phrase, idx)
        if pos == -1:
            break
        before_ok = pos == 0 or low_text[pos - 1] in _BOUNDARY_CHARS
        after_pos = pos + plen
        after_ok = after_pos == tlen or low_text[after_pos] in _BOUNDARY_CHARS
        if before_ok and after_ok:
            positions.append(pos)
        idx = pos + 1
    return positions


def _find_exact_word_boundary(text: str, phrase: str) -> int:
    """Return first start index of phrase in text at word/punctuation boundaries, or -1."""
    positions = _find_all_word_boundaries(text, phrase)
    return positions[0] if positions else -1


def _pick_amount_pos(amt_positions: list[int], ing_pos: int) -> int:
    """Pick the amount occurrence directly before ing_pos, else nearest to ing_pos."""
    if len(amt_positions) == 1:
        return amt_positions[0]
    before = [p for p in amt_positions if p < ing_pos]
    if before:
        return max(before)
    return min(amt_positions, key=lambda p: abs(p - ing_pos))


def _pick_ing_pos(ing_positions: list[int], amt_pos: int) -> int:
    """Pick the ingredient occurrence directly after amt_pos, else nearest to amt_pos."""
    if len(ing_positions) == 1 or amt_pos == -1:
        return ing_positions[0]
    after = [p for p in ing_positions if p > amt_pos]
    if after:
        return min(after)
    return min(ing_positions, key=lambda p: abs(p - amt_pos))


_CUE_STOP_RE = (
    r"(?=[,।;.!?]|\b(?:without|don't|dont|do not|not|never|avoid|skip|instead of|"
    r"if|unless|otherwise|or|optional|mat|nahi|nahin|bina|agar|warna|ya|chaho to)\b|"
    r"(?:^|\s)(?:मत|नहीं|बिना|अगर|वरना|या|चाहो तो)(?=\s|,|।|$))"
)


def _strip_endpoint_clause(sentence_text: str) -> str:
    """Strip 'jab tak ... na' / 'until ...' on punctuation-preserving text before normalize_text."""
    low = sentence_text.lower()
    cleaned = re.sub(r"\bjab tak\b[^,।;.!?]*?\bna\b", " ", low)
    cleaned = re.sub(r"जब तक[^,।;.!?]*?(?:न|ना)(?=\s|,|।|;|\.|\!|\?|$)", " ", cleaned)
    cleaned = re.sub(rf"\buntil\b.*?{_CUE_STOP_RE}", " ", cleaned)
    # Fallback if 'until' runs to end of string with no punctuation or cue boundary
    cleaned = re.sub(r"\buntil\b[^,।;.!?]*$", " ", cleaned)
    return cleaned


def _match_whole_phrase(norm_text: str, phrases: frozenset[str]) -> bool:
    """Return True if any multi-word or single-word phrase appears at word boundaries."""
    if not norm_text:
        return False
    tokens = norm_text.split()
    n = len(tokens)
    for length in (3, 2, 1):
        for i in range(n - length + 1):
            if " ".join(tokens[i : i + length]) in phrases:
                return True
    return False


def detect_cues(sentence_text: str) -> list[str]:
    """Detect V6 cues ('negation', 'condition', 'option') in a sentence (§9.9)."""
    stripped = normalize_text(_strip_endpoint_clause(sentence_text))
    reasons: list[str] = []
    if _match_whole_phrase(stripped, NEGATION_WORDS):
        reasons.append("negation")
    if _match_whole_phrase(stripped, CONDITION_WORDS):
        reasons.append("condition")
    if _match_whole_phrase(stripped, OPTION_WORDS):
        reasons.append("option")
    return reasons


def _is_valid_name_en(name_en: str) -> bool:
    """Check V11: 1-4 plain words, no digits, number words, units, time, or heat words."""
    if not name_en or not name_en.strip():
        return False
    if re.search(r"[\d०-९½¼¾⅓⅔]", name_en):
        return False
    norm = normalize_text(name_en)
    words = norm.split()
    if not (1 <= len(words) <= 4):
        return False
    for w in words:
        if (
            w in NUMBER_WORDS
            or w in WHOLE_FRACTIONS
            or w in PART_FRACTIONS
            or w in HUNDRED_WORDS
            or w in UNIT_MAP
            or w in TIME_UNITS
            or w in HEAT_WORDS
            or w in HEAT_LEVEL_WORDS
        ):
            return False
    return True


def _contains_any_word(sentence_text: str, vocab: frozenset[str]) -> bool:
    norm = normalize_text(sentence_text)
    return _match_whole_phrase(norm, vocab)


_AMBIGUOUS_SIZE_HEAT_WORDS = frozenset({"medium", "मीडियम", "मध्यम"})
_UNAMBIGUOUS_HEAT_LEVELS = HEAT_LEVEL_WORDS - _AMBIGUOUS_SIZE_HEAT_WORDS


def _has_heat_cue(sentence_text: str) -> bool:
    """Detect heat instruction without confusing 'medium onion' (size) with 'medium heat'."""
    norm = normalize_text(sentence_text)
    if _match_whole_phrase(norm, HEAT_WORDS) or _match_whole_phrase(norm, _UNAMBIGUOUS_HEAT_LEVELS):
        return True
    return False


def _has_unused_amount_word(sentence_text: str, used_phrases: list[str], language: str) -> bool:
    """Detect unused number/unit words in a sentence for V9, ignoring time/people/heat/used."""
    norm = normalize_text(sentence_text)
    if not norm:
        return False
    tokens = norm.split()
    used_mask = [False] * len(tokens)
    for phrase in used_phrases:
        p_toks = normalize_text(phrase).split()
        if not p_toks:
            continue
        plen = len(p_toks)
        for i in range(len(tokens) - plen + 1):
            if tokens[i : i + plen] == p_toks:
                for j in range(i, i + plen):
                    used_mask[j] = True

    for i, tok in enumerate(tokens):
        if used_mask[i]:
            continue
        if language == "en" and tok in {"do", "char", "bees"}:
            continue
        is_num = (
            tok.isdigit()
            or tok in NUMBER_WORDS
            or tok in WHOLE_FRACTIONS
            or tok in PART_FRACTIONS
            or tok in BEFORE_UNIT_ONLY
            or tok in UNIT_MAP
        )
        if not is_num:
            continue
        # Ignore numbers adjacent to time, people, or heat words
        neighbor_window = tokens[max(0, i - 1) : min(len(tokens), i + 3)]
        if any(w in TIME_UNITS or w in PEOPLE_WORDS or w in HEAT_WORDS for w in neighbor_window):
            continue
        return True
    return False


def _parse_conf_value(raw: Any) -> float:
    """Parse a confidence value conservatively: missing, None, NaN, or out-of-range -> 0.0."""
    if raw is None or isinstance(raw, bool):
        return 0.0
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(val) or val < 0.0 or val > 1.0:
        return 0.0
    return val


def _safe_confidence(sent: dict[str, Any]) -> float:
    """Parse sentence confidence conservatively: missing, None, NaN, or out-of-range -> 0.0."""
    return _parse_conf_value(sent.get("confidence"))


def _phrase_confidence(sent: dict[str, Any], phrase_start: int, phrase_end: int) -> float:
    """Return minimum confidence of word tokens overlapping [phrase_start, phrase_end).

    Falls back to sentence-level confidence when internal word confidences are absent.
    Fails conservatively (0.0) on invalid spans or uncertain alignment.
    """
    if "_word_confs" not in sent:
        return _safe_confidence(sent)
    word_confs = sent.get("_word_confs")
    if not isinstance(word_confs, list) or not word_confs:
        return 0.0
    if phrase_start < 0 or phrase_end <= phrase_start:
        return 0.0
    matched = [
        _parse_conf_value(tok.get("confidence"))
        for tok in word_confs
        if isinstance(tok, dict)
        and isinstance(tok.get("start"), int)
        and isinstance(tok.get("end"), int)
        and tok["start"] < phrase_end
        and tok["end"] > phrase_start
    ]
    if not matched:
        return 0.0
    return min(matched)


def validate_v1_v2(
    raw_answer: str | dict[str, Any],
    sentences: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate V1 (structure/types/status/<=25 steps) and V2 (IDs exist, no duplicates)."""
    if isinstance(raw_answer, str):
        try:
            data = json.loads(raw_answer)
        except json.JSONDecodeError as exc:
            raise ValidationError("Invalid JSON from model", v1_code="json") from exc
    elif isinstance(raw_answer, dict):
        data = raw_answer
    else:
        raise ValidationError("Model answer must be JSON string or dict", v1_code="schema")

    if not isinstance(data, dict):
        raise ValidationError("Top-level model answer must be an object", v1_code="schema")

    if "status" in data:
        if data["status"] != "completed":
            raise ValidationError(f"Model status is not completed: {data['status']!r}", v1_code="status")
        payload = {k: v for k, v in data.items() if k != "status"}
    else:
        payload = data

    if set(payload.keys()) != {"steps", "tips"}:
        raise ValidationError(f"Unexpected top-level keys: {set(payload.keys())}", v1_code="schema")

    steps = payload["steps"]
    tips = payload["tips"]
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValidationError("steps must be a list of at most 25 items", v1_code="schema")
    if not _is_str_list(tips):
        raise ValidationError("tips must be a list of sentence ID strings", v1_code="schema")

    valid_ids = {s["id"] for s in sentences}
    seen_step_sids: set[str] = set()
    seen_tip_sids: set[str] = set()

    for tip_id in tips:
        if tip_id not in valid_ids:
            raise ValidationError(f"Unknown tip sentence ID: {tip_id!r}", v1_code="unknown_id")
        if tip_id in seen_tip_sids:
            raise ValidationError(f"Duplicate tip sentence ID: {tip_id!r}", v1_code="duplicate_id")
        seen_tip_sids.add(tip_id)

    for step in steps:
        if not isinstance(step, dict) or set(step.keys()) != {"sentences", "ingredients", "details"}:
            raise ValidationError("Invalid step structure", v1_code="schema")
        s_ids = step["sentences"]
        if not _is_str_list(s_ids) or not s_ids:
            raise ValidationError("step.sentences must be a non-empty list of strings", v1_code="schema")
        for sid in s_ids:
            if sid not in valid_ids:
                raise ValidationError(f"Unknown sentence ID in step: {sid!r}", v1_code="unknown_id")
            if sid in seen_step_sids or sid in seen_tip_sids:
                raise ValidationError(f"Duplicate sentence ID across steps/tips: {sid!r}", v1_code="duplicate_id")
            seen_step_sids.add(sid)

        if not isinstance(step["ingredients"], list):
            raise ValidationError("step.ingredients must be a list", v1_code="schema")
        for ing in step["ingredients"]:
            if not isinstance(ing, dict) or set(ing.keys()) != {"sentence", "heard", "name_en", "amount_heard"}:
                raise ValidationError("Invalid ingredient structure", v1_code="schema")
            if not all(isinstance(ing[k], str) for k in ("sentence", "heard", "name_en", "amount_heard")):
                raise ValidationError("Ingredient fields must be strings", v1_code="schema")
            if ing["sentence"] not in valid_ids:
                raise ValidationError(f"Unknown ingredient sentence ID: {ing['sentence']!r}", v1_code="unknown_id")

        if not isinstance(step["details"], list):
            raise ValidationError("step.details must be a list", v1_code="schema")
        for det in step["details"]:
            if not isinstance(det, dict) or set(det.keys()) != {"kind", "sentence", "heard"}:
                raise ValidationError("Invalid detail structure", v1_code="schema")
            if not all(isinstance(det[k], str) for k in ("kind", "sentence", "heard")):
                raise ValidationError("Detail fields must be strings", v1_code="schema")
            if det["kind"] not in _DETAIL_KINDS:
                raise ValidationError(f"Invalid detail kind: {det['kind']!r}", v1_code="invalid_kind")
            if det["sentence"] not in valid_ids:
                raise ValidationError(f"Unknown detail sentence ID: {det['sentence']!r}", v1_code="unknown_id")

    return payload


def check_and_build_recipe_with_stats(
    sentences: list[dict[str, Any]],
    raw_answer: str | dict[str, Any],
    language: str = "hi_mixed",
) -> tuple[dict[str, Any], dict[str, int]]:
    """Run V1-V11 checks on Gemini output and return (recipe, drop_counters)."""
    payload = validate_v1_v2(raw_answer, sentences)
    drop_stats = {"drop_v3": 0, "drop_v4": 0, "drop_v6": 0, "drop_v11": 0}

    sent_by_id = {s["id"]: s for s in sentences}
    sent_order = {s["id"]: idx for idx, s in enumerate(sentences)}

    # Sort steps by their earliest sentence in transcript order
    sorted_raw_steps = sorted(
        payload["steps"],
        key=lambda st: min(sent_order[sid] for sid in st["sentences"]),
    )

    ingredients_out: list[dict[str, Any]] = []
    steps_out: list[dict[str, Any]] = []
    please_check: list[dict[str, str]] = []
    seen_please_check: set[tuple[str, str]] = set()
    used_sids: set[str] = set()

    for step_num, raw_step in enumerate(sorted_raw_steps, start=1):
        step_sids = sorted(raw_step["sentences"], key=lambda sid: sent_order[sid])
        step_sid_set = set(step_sids)
        used_sids.update(step_sid_set)

        step_sents = [sent_by_id[sid] for sid in step_sids]
        v6_by_sid = {sid: detect_cues(sent_by_id[sid]["text"]) for sid in step_sids}

        for sid in step_sids:
            for reason in v6_by_sid[sid]:
                if (sid, reason) not in seen_please_check:
                    seen_please_check.add((sid, reason))
                    please_check.append({"sentence": sid, "reason": reason})

        # Filter & validate ingredients (V3, V4, V6, V7, V8, V11)
        kept_step_ings: list[dict[str, Any]] = []
        for raw_ing in raw_step["ingredients"]:
            sid = raw_ing["sentence"]
            # V3: must belong to a sentence of its own step
            if sid not in step_sid_set:
                drop_stats["drop_v3"] += 1
                continue
            sent = sent_by_id[sid]
            heard = raw_ing["heard"]
            # V4: heard must be exact word-boundary copy in that sentence
            ing_positions = _find_all_word_boundaries(sent["text"], heard)
            if not ing_positions:
                drop_stats["drop_v4"] += 1
                continue
            ing_pos = ing_positions[0]
            # V6: kept out of normal list if sentence has don't/if/or
            if v6_by_sid[sid]:
                drop_stats["drop_v6"] += 1
                continue

            checks: list[str] = []
            # V7: low confidence (< 0.6) on the ingredient phrase words only
            ing_conf = _phrase_confidence(sent, ing_pos, ing_pos + len(heard))
            if ing_conf < 0.6:
                checks.append("misheard")

            raw_amt = raw_ing["amount_heard"]
            amt_pos = -1
            if raw_amt:
                amt_positions = _find_all_word_boundaries(sent["text"], raw_amt)
                if not amt_positions:
                    # V4: drop amount and mark check
                    amount_obj = {
                        "status": "not_stated",
                        "reason": "none",
                        "heard": None,
                        "value": None,
                        "value_max": None,
                        "unit": None,
                        "size": None,
                    }
                    checks.append("amount_unclear")
                else:
                    if len(amt_positions) == 1 and len(ing_positions) > 1:
                        ing_pos = _pick_ing_pos(ing_positions, amt_positions[0])
                        ing_conf = _phrase_confidence(sent, ing_pos, ing_pos + len(heard))
                        if ing_conf < 0.6 and "misheard" not in checks:
                            checks.append("misheard")
                        elif ing_conf >= 0.6 and "misheard" in checks:
                            checks.remove("misheard")
                    amt_pos = _pick_amount_pos(amt_positions, ing_pos)
                    amt_conf = _phrase_confidence(sent, amt_pos, amt_pos + len(raw_amt))
                    amount_obj = parse_amount(
                        sentence=sent["text"],
                        amount_heard=raw_amt,
                        ingredient_heard=heard,
                        language=language,
                        min_confidence=amt_conf,
                        phrase_confidence_fn=lambda s_idx, e_idx, _s=sent: _phrase_confidence(_s, s_idx, e_idx),
                    )
            else:
                amount_obj = parse_amount(
                    sentence=sent["text"],
                    amount_heard=None,
                    ingredient_heard=heard,
                    language=language,
                )

            if amount_obj["status"] == "ambiguous" and "misheard" not in checks:
                if amount_obj.get("reason") == "misheard":
                    checks.append("misheard")
                else:
                    checks.append("amount_unclear")

            # V11 & §9.10 name_en / name_kind
            raw_name = raw_ing["name_en"].strip()
            if _is_valid_name_en(raw_name):
                name_en: str | None = raw_name
                if normalize_text(raw_name) == normalize_text(heard):
                    name_kind = "same"
                elif language == "en":
                    name_kind = "normalized"
                else:
                    name_kind = "translation"
            else:
                if raw_name:
                    drop_stats["drop_v11"] += 1
                name_en = None
                name_kind = "same"

            kept_step_ings.append({
                "name_en": name_en,
                "name_kind": name_kind,
                "heard": heard,
                "sentence": sid,
                "step": step_num,
                "amount": amount_obj,
                "check": checks,
                "_raw_amt_norm": normalize_text(raw_amt) if amt_pos != -1 else "",
                "_amt_pos": amt_pos,
                "_ing_pos": ing_pos,
            })

        # V8: shared amounts (same physical occurrence offset) or another ingredient between amount and ingredient
        by_sent: dict[str, list[dict[str, Any]]] = {}
        for item in kept_step_ings:
            by_sent.setdefault(item["sentence"], []).append(item)
        for sid, items in by_sent.items():
            # 1) Same physical amount occurrence (_amt_pos) shared by two ingredients in same sentence
            amt_groups: dict[int, list[dict[str, Any]]] = {}
            for it in items:
                if it["_amt_pos"] != -1:
                    amt_groups.setdefault(it["_amt_pos"], []).append(it)
            for grp in amt_groups.values():
                if len(grp) > 1:
                    for it in grp:
                        if "shared_amount" not in it["check"]:
                            it["check"].append("shared_amount")
            # 2) Another ingredient stands between the amount and its ingredient
            for it in items:
                if it["_amt_pos"] == -1:
                    continue
                lo = min(it["_amt_pos"], it["_ing_pos"])
                hi = max(it["_amt_pos"], it["_ing_pos"])
                for other in items:
                    if other is it:
                        continue
                    if lo < other["_ing_pos"] < hi:
                        for target in (it, other):
                            if "shared_amount" not in target["check"]:
                                target["check"].append("shared_amount")

        for it in kept_step_ings:
            it.pop("_raw_amt_norm", None)
            it.pop("_amt_pos", None)
            it.pop("_ing_pos", None)
            ingredients_out.append(it)

        # Validate step details (V3, V4, V5, V6, V9)
        details_out: dict[str, dict[str, Any]] = {
            "time": {"status": "not_stated"},
            "heat": {"status": "not_stated"},
            "done_when": {"status": "not_stated"},
        }
        used_detail_phrases: dict[str, list[str]] = {"time": [], "heat": [], "done_when": []}

        for raw_det in raw_step["details"]:
            kind = raw_det["kind"]
            sid = raw_det["sentence"]
            heard = raw_det["heard"]
            # V3
            if sid not in step_sid_set:
                drop_stats["drop_v3"] += 1
                continue
            sent = sent_by_id[sid]
            # V4
            det_pos = _find_exact_word_boundary(sent["text"], heard)
            if det_pos == -1:
                drop_stats["drop_v4"] += 1
                continue
            # V5
            if kind == "time" and not _contains_any_word(heard, TIME_UNITS):
                continue
            if kind == "heat" and not (_contains_any_word(heard, HEAT_WORDS) or _contains_any_word(heard, HEAT_LEVEL_WORDS)):
                continue
            # V6
            if v6_by_sid[sid]:
                drop_stats["drop_v6"] += 1
                continue

            if details_out[kind]["status"] == "not_stated":
                details_out[kind] = {
                    "status": "stated",
                    "heard": heard,
                    "sentence": sid,
                }
                used_detail_phrases[kind].append(heard)
                # V7 on details: a word in the shown phrase under 0.6 -> "may be
                # misheard" under Please check. The detail itself is kept as said.
                if _phrase_confidence(sent, det_pos, det_pos + len(heard)) < 0.6:
                    if (sid, "misheard") not in seen_please_check:
                        seen_please_check.add((sid, "misheard"))
                        please_check.append({"sentence": sid, "reason": "misheard"})
            elif kind in ("time", "heat"):
                is_exact_duplicate = (
                    heard == details_out[kind]["heard"]
                    and sid == details_out[kind]["sentence"]
                )
                if not is_exact_duplicate and (sid, "maybe_missed") not in seen_please_check:
                    seen_please_check.add((sid, "maybe_missed"))
                    please_check.append({"sentence": sid, "reason": "maybe_missed"})

        # V9: look for unused time, heat, end-point, or amount words in non-V6 sentences
        non_v6_sents = [sent_by_id[sid] for sid in step_sids if not v6_by_sid[sid]]
        if details_out["time"]["status"] == "not_stated":
            if any(_contains_any_word(s["text"], TIME_UNITS) for s in non_v6_sents):
                details_out["time"] = {"status": "maybe_missed"}
        if details_out["heat"]["status"] == "not_stated":
            if any(_has_heat_cue(s["text"]) for s in non_v6_sents):
                details_out["heat"] = {"status": "maybe_missed"}
        if details_out["done_when"]["status"] == "not_stated":
            if any(_match_whole_phrase(normalize_text(s["text"]), END_POINT_PHRASES) for s in non_v6_sents):
                details_out["done_when"] = {"status": "maybe_missed"}

        for s in non_v6_sents:
            sid = s["id"]
            used_for_sid: list[str] = []
            for it in ingredients_out:
                if it["sentence"] == sid:
                    used_for_sid.append(it["heard"])
                    if it["amount"].get("heard"):
                        used_for_sid.append(it["amount"]["heard"])
            if _has_unused_amount_word(s["text"], used_for_sid, language):
                if (sid, "maybe_missed") not in seen_please_check:
                    seen_please_check.add((sid, "maybe_missed"))
                    please_check.append({"sentence": sid, "reason": "maybe_missed"})

        steps_out.append({
            "n": step_num,
            "sentences": step_sids,
            "start": min(s["start"] for s in step_sents),
            "end": max(s["end"] for s in step_sents),
            "time": details_out["time"],
            "heat": details_out["heat"],
            "done_when": details_out["done_when"],
        })

    tips_out = list(payload["tips"])
    used_sids.update(tips_out)

    # V10: every sentence not in a step or tip goes to other
    other_out = [s["id"] for s in sentences if s["id"] not in used_sids]

    recipe = {
        "version": "h1",
        "organized_by": "ai",
        "language": language,
        "sentences": [{k: v for k, v in s.items() if not k.startswith("_")} for s in sentences],
        "ingredients": ingredients_out,
        "steps": steps_out,
        "tips": tips_out,
        "other": other_out,
        "please_check": please_check,
    }
    return recipe, drop_stats


def check_and_build_recipe(
    sentences: list[dict[str, Any]],
    raw_answer: str | dict[str, Any],
    language: str = "hi_mixed",
) -> dict[str, Any]:
    """Run V1-V11 checks on Gemini output and assemble the validated h1 recipe."""
    recipe, _ = check_and_build_recipe_with_stats(sentences, raw_answer, language=language)
    return recipe
