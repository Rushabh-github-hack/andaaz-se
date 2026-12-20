"""Deterministic spoken amount parser for Andaaz Se.

Implements DESIGN_HACKATHON.md §9.5 (24 rules + NFC normalization).
Standard library only.
"""

from __future__ import annotations

from fractions import Fraction
import re
from typing import Any, Callable

from words import (
    ADD_AFTER,
    ARTICLE_WORDS,
    BEFORE_UNIT_ONLY,
    COOKED_STATE_WORDS,
    CORRECTION_WORDS,
    CUT_WORDS,
    DESCRIBING_WORDS,
    HEAT_LEVEL_WORDS,
    HEAT_WORDS,
    HEDGE_PHRASES,
    HUNDRED_WORDS,
    LIMIT_PHRASES,
    NOT_A_NUMBER_IN_EN,
    NUMBER_WORDS,
    OR_WORDS,
    OTHER_USE_AFTER_EK,
    OTHER_USE_PHRASES,
    PAAV_WORDS,
    PART_FRACTIONS,
    PEOPLE_WORDS,
    PLUS_NUMBER,
    RANGE_WORDS,
    SIZE_MAP,
    TIME_UNITS,
    UNIT_MAP,
    VAGUE_PHRASES,
    VAGUE_UNLESS_COUNTED,
    VERB_STEMS,
    WHOLE_FRACTIONS,
    normalize_text,
)

_JOINED_TWO_NUMBERS = frozenset({"23", "34", "45", "56", "67", "78", "89"})


def _result(
    status: str,
    reason: str | None = None,
    heard: str | None = None,
    value: str | None = None,
    value_max: str | None = None,
    unit: str | None = None,
    size: str | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "heard": heard,
        "value": value,
        "value_max": value_max,
        "unit": unit,
        "size": size,
    }


def _fmt_frac(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


def _tokenize_sentence(sentence: str) -> list[dict[str, Any]]:
    """Split sentence into normalized tokens while retaining original character spans."""
    tokens: list[dict[str, Any]] = []
    # Split on whitespace first, then sub-split attached digits/letters/hyphens/vulgar fracs
    for m in re.finditer(r"\S+", sentence):
        raw_word = m.group(0)
        start, end = m.start(), m.end()
        # Check for comma inside a number (e.g. "dhai," vs "1,000")
        has_comma_in_num = bool(re.search(r"\d,\d", raw_word))
        norm = normalize_text(raw_word)
        if not norm:
            continue
        for sub in norm.split():
            tokens.append({
                "norm": sub,
                "raw": raw_word,
                "start": start,
                "end": end,
                "has_comma_in_num": has_comma_in_num,
            })
    return tokens


def _slice_phrase(sentence: str, tokens: list[dict[str, Any]], i: int, j: int) -> str:
    """Return the exact original substring from token i (inclusive) to j (exclusive)."""
    if i >= j:
        return ""
    s_idx = tokens[i]["start"]
    e_idx = tokens[j - 1]["end"]
    return sentence[s_idx:e_idx].strip(" ,;:!?।\"'")


def _find_sublist(haystack: list[str], needle: list[str]) -> list[int]:
    if not needle:
        return []
    n = len(needle)
    return [i for i in range(len(haystack) - n + 1) if haystack[i : i + n] == needle]


def _is_numeric_literal(tok: str) -> Fraction | None:
    if re.fullmatch(r"\d+", tok):
        return Fraction(int(tok), 1)
    if re.fullmatch(r"\d+\.\d+", tok):
        return Fraction(tok)
    if re.fullmatch(r"\d+/\d+", tok):
        num, den = tok.split("/")
        if int(den) != 0:
            return Fraction(int(num), int(den))
    return None


def _is_amount_token(tok: str, language: str) -> bool:
    if language == "en" and tok in NOT_A_NUMBER_IN_EN:
        return False
    if _is_numeric_literal(tok) is not None:
        return True
    return (
        tok in NUMBER_WORDS
        or tok in HUNDRED_WORDS
        or tok in WHOLE_FRACTIONS
        or tok in PART_FRACTIONS
        or tok in BEFORE_UNIT_ONLY
        or tok in PLUS_NUMBER
        or tok in PAAV_WORDS
        or tok in ARTICLE_WORDS
        or tok in UNIT_MAP
        or tok in SIZE_MAP
        or tok in HEDGE_PHRASES
        or tok in VAGUE_PHRASES
        or tok in LIMIT_PHRASES
    )


def _match_phrase_at(norm_toks: list[str], idx: int, phrase_set: frozenset[str]) -> int:
    """Return length of longest phrase in phrase_set matching at idx, or 0."""
    best = 0
    for length in (4, 3, 2, 1):
        if idx + length <= len(norm_toks):
            cand = " ".join(norm_toks[idx : idx + length])
            if cand in phrase_set:
                best = length
                break
    return best


def _parse_single_number(toks: list[str], language: str) -> tuple[Fraction | None, int, bool]:
    """Parse a single number/fraction expression starting at toks[0].

    Returns (value, tokens_consumed, has_unit_requirement_from_plus).
    """
    if not toks:
        return None, 0, False

    t0 = toks[0]
    if language == "en" and t0 in NOT_A_NUMBER_IN_EN:
        return None, 0, False

    # Check plus_number (+1/4, -1/4, +1/2) before a number
    if t0 in PLUS_NUMBER and len(toks) >= 2:
        t1 = toks[1]
        # Check "sava sau" / "paune sau" (Rule 10)
        if t1 in HUNDRED_WORDS:
            if t0 in BEFORE_UNIT_ONLY:
                frac = Fraction(BEFORE_UNIT_ONLY[t0])
                if frac == Fraction(5, 4):
                    return Fraction(125, 1), 2, False
                if frac == Fraction(3, 4):
                    return Fraction(75, 1), 2, False
            return None, 0, False

        delta = Fraction(PLUS_NUMBER[t0])
        # Rule 9: before sau, fraction is worked out first: saadhe teen sau = 350
        if len(toks) >= 3 and toks[2] in HUNDRED_WORDS and t1 in NUMBER_WORDS:
            base_val = Fraction(NUMBER_WORDS[t1], 1)
            if (delta == Fraction(-1, 4) and base_val < 2) or (delta == Fraction(1, 2) and base_val < 3):
                return None, 0, False
            if len(toks) >= 4 and _parse_single_number(toks[3:], language)[0] is not None:
                return None, 0, False  # "saadhe teen sau saat" -> ambiguous
            return (base_val + delta) * 100, 3, False

        sub_val, sub_len, _ = _parse_single_number(toks[1:], language)
        if sub_val is not None:
            # Rule 9: paune requires number >= 2; saadhe requires number >= 3
            if delta == Fraction(-1, 4) and sub_val < 2:
                return None, 0, False
            if delta == Fraction(1, 2) and sub_val < 3:
                return None, 0, False
            return sub_val + delta, 1 + sub_len, False

    # Rule 11: before_unit_only (sava/paune + unit) and paav + unit = 1/4
    if t0 in PAAV_WORDS and len(toks) >= 2 and toks[1] in UNIT_MAP:
        return Fraction(1, 4), 1, True
    if t0 in BEFORE_UNIT_ONLY:
        if len(toks) >= 2 and toks[1] in UNIT_MAP:
            return Fraction(BEFORE_UNIT_ONLY[t0]), 1, True
        return None, 0, False

    # Whole fractions: aadha (1/2), dedh (3/2), dhai (5/2)
    if t0 in WHOLE_FRACTIONS:
        base = Fraction(WHOLE_FRACTIONS[t0])
        if len(toks) >= 2 and toks[1] in HUNDRED_WORDS:
            if len(toks) >= 3:
                rem, rem_len, _ = _parse_single_number(toks[2:], language)
                if rem is not None and rem < 100:
                    return base * 100 + rem, 2 + rem_len, False
            return base * 100, 2, False
        return base, 1, False

    # Part fractions: tihai (1/3), chauthai (1/4)
    if t0 in PART_FRACTIONS:
        return Fraction(PART_FRACTIONS[t0]), 1, False

    # Numeric literal (int, float, or fraction like 1/2)
    lit = _is_numeric_literal(t0)
    if lit is not None:
        # Check "1 1/2" or "1 ½" (whole + fraction < 1)
        if lit.denominator == 1 and len(toks) >= 2:
            lit2 = _is_numeric_literal(toks[1])
            if lit2 is not None and lit2 < 1 and lit2.denominator > 1:
                return lit + lit2, 2, False
            if toks[1] in HUNDRED_WORDS:
                if len(toks) >= 3:
                    rem, rem_len, _ = _parse_single_number(toks[2:], language)
                    if rem is not None and rem < 100:
                        return lit * 100 + rem, 2 + rem_len, False
                return lit * 100, 2, False
        return lit, 1, False

    # Number word 1-99
    if t0 in NUMBER_WORDS:
        val = Fraction(NUMBER_WORDS[t0], 1)
        if len(toks) >= 2 and toks[1] in PART_FRACTIONS:
            return val * Fraction(PART_FRACTIONS[toks[1]]), 2, False
        if len(toks) >= 2 and toks[1] in HUNDRED_WORDS:
            if len(toks) >= 3:
                rem, rem_len, _ = _parse_single_number(toks[2:], language)
                if rem is not None and rem < 100:
                    return val * 100 + rem, 2 + rem_len, False
            return val * 100, 2, False
        return val, 1, False

    return None, 0, False


def parse_amount(
    sentence: str,
    amount_heard: str | None,
    ingredient_heard: str | None = None,
    language: str = "hi_mixed",
    min_confidence: float = 1.0,
    phrase_confidence_fn: Callable[[int, int], float] | None = None,
) -> dict[str, Any]:
    """Parse spoken amount deterministically according to DESIGN_HACKATHON.md §9.5."""
    if not amount_heard or not amount_heard.strip():
        return _result("not_stated", reason="none")

    tokens = _tokenize_sentence(sentence)
    norm_toks = [t["norm"] for t in tokens]
    needle_toks = normalize_text(amount_heard).split()

    if not needle_toks or not norm_toks:
        return _result("ambiguous", reason="unclear", heard=amount_heard)

    # Rule 1: Find the phrase in the sentence
    matches = _find_sublist(norm_toks, needle_toks)
    if not matches:
        return _result("ambiguous", reason="unclear", heard=amount_heard)

    ing_norm = normalize_text(ingredient_heard or "").split()
    ing_matches = _find_sublist(norm_toks, ing_norm) if ing_norm else []

    chosen_idx = matches[0]
    if len(matches) > 1:
        if ing_matches:
            ing_idx = ing_matches[0]
            before = [m for m in matches if m < ing_idx]
            if before:
                chosen_idx = max(before)
            else:
                dists = [(abs(m - ing_idx), m) for m in matches]
                dists.sort()
                if len(dists) > 1 and dists[0][0] == dists[1][0]:
                    return _result("ambiguous", reason="unclear", heard=amount_heard)
                chosen_idx = dists[0][1]
        else:
            return _result("ambiguous", reason="unclear", heard=amount_heard)

    p_start = chosen_idx
    p_end = chosen_idx + len(needle_toks)

    # Rule 2: Not an amount? Check immediate context before widening
    # Check "saath"
    if any(t in {"saath", "sath", "साथ"} for t in norm_toks[p_start:p_end]):
        if any(t in UNIT_MAP for t in norm_toks[p_start : min(len(norm_toks), p_end + 1)]):
            end_u = p_end + 1 if (p_end < len(norm_toks) and norm_toks[p_end] in UNIT_MAP) else p_end
            return _result("ambiguous", reason="unclear", heard=_slice_phrase(sentence, tokens, p_start, end_u))
        return _result("not_stated", reason="other_use")

    # Check "ek-ek karke" / "one by one" / "ek baar" / "ek taraf" / "ek dum" / "ek saath"
    if _match_phrase_at(norm_toks, p_start, OTHER_USE_PHRASES):
        return _result("not_stated", reason="other_use")
    if p_end < len(norm_toks) and norm_toks[p_start:p_end] == ["ek"] and norm_toks[p_end] in OTHER_USE_AFTER_EK:
        return _result("not_stated", reason="other_use")

    # Check "aadha pak" / "half boil"
    if p_end < len(norm_toks) and norm_toks[p_end] in COOKED_STATE_WORDS:
        return _result("not_stated", reason="other_use")

    # Check time / people / heat words inside or right after phrase
    window_after = norm_toks[p_start : min(len(norm_toks), p_end + 2)]
    if any(t in TIME_UNITS for t in window_after):
        return _result("not_stated", reason="time")
    if any(t in PEOPLE_WORDS for t in window_after):
        return _result("not_stated", reason="people")
    if any(t in HEAT_WORDS for t in window_after) or (
        any(t in HEAT_LEVEL_WORDS for t in norm_toks[p_start:p_end])
        and any(t in HEAT_WORDS for t in norm_toks[max(0, p_start - 1) : min(len(norm_toks), p_end + 2)])
    ):
        return _result("not_stated", reason="heat")
    # Also "on a medium flame" where phrase is "a medium flame"
    if any(t in HEAT_WORDS for t in norm_toks[p_start:p_end]):
        return _result("not_stated", reason="heat")

    # Check "do" / "दो" after verb stem or English "do"
    if norm_toks[p_start:p_end] in (["do"], ["दो"]):
        if language == "en":
            return _result("not_stated", reason="verb")
        if p_start > 0 and norm_toks[p_start - 1] in VERB_STEMS:
            if p_end < len(norm_toks) and (norm_toks[p_end] in UNIT_MAP or (ing_norm and norm_toks[p_end : p_end + len(ing_norm)] == ing_norm)):
                # e.g., "daal do cup paani"
                pass
            else:
                return _result("not_stated", reason="verb")

    # Rule 3: Widen over neighboring amount/unit/size/hedge/limit/vague/range/correction tokens
    ing_set = set(ing_norm)
    stop_words = ing_set | {"aur", "and"}

    def can_widen_left(idx: int) -> int:
        """Return new start index if we can widen left from idx, else idx."""
        # Check multi-word phrases ending at idx
        for length in (4, 3, 2, 1):
            if idx - length >= 0:
                seg = norm_toks[idx - length : idx]
                joined = " ".join(seg)
                if any(w in ing_set for w in seg):
                    continue
                if joined in LIMIT_PHRASES or joined in HEDGE_PHRASES or joined in VAGUE_PHRASES:
                    return idx - length
                if length == 1:
                    t = seg[0]
                    if t in stop_words:
                        return idx
                    if t in PLUS_NUMBER or t in BEFORE_UNIT_ONLY or t in WHOLE_FRACTIONS or t in PART_FRACTIONS:
                        if tokens[idx - 1]["raw"].endswith(","):
                            return idx
                        return idx - 1
                    if t in NUMBER_WORDS or _is_numeric_literal(t) is not None or t in ARTICLE_WORDS or t in UNIT_MAP or t in SIZE_MAP:
                        return idx - 1
                    if t in RANGE_WORDS or t in OR_WORDS or t in CORRECTION_WORDS or t == "-":
                        # Only widen over range/or/correction if an amount token precedes it
                        if idx - 2 >= 0 and _is_amount_token(norm_toks[idx - 2], language):
                            return idx - 1
        return idx

    def can_widen_right(idx: int) -> int:
        """Return new end index if we can widen right from idx, else idx."""
        if idx >= len(norm_toks):
            return idx
        # Check "and a half" / "and a quarter" / "and three quarters"
        for add_list in ADD_AFTER.values():
            for add_p in add_list:
                parts = add_p.split()
                if norm_toks[idx : idx + len(parts)] == parts:
                    return idx + len(parts)
        for length in (4, 3, 2, 1):
            if idx + length <= len(norm_toks):
                seg = norm_toks[idx : idx + length]
                joined = " ".join(seg)
                if any(w in ing_set for w in seg):
                    continue
                if joined in LIMIT_PHRASES or joined in HEDGE_PHRASES or joined in VAGUE_PHRASES or joined in UNIT_MAP or joined in SIZE_MAP:
                    return idx + length
                if length == 1:
                    t = seg[0]
                    if t in stop_words:
                        return idx
                    if t in HUNDRED_WORDS or t in PART_FRACTIONS or t in PAAV_WORDS or t in DESCRIBING_WORDS:
                        return idx + 1
                    if t in NUMBER_WORDS or _is_numeric_literal(t) is not None or t in WHOLE_FRACTIONS:
                        return idx + 1
                    if t in RANGE_WORDS or t in OR_WORDS or t in CORRECTION_WORDS or t == "-":
                        if idx + 1 < len(norm_toks) and _is_amount_token(norm_toks[idx + 1], language):
                            return idx + 1
        return idx

    while True:
        new_s = can_widen_left(p_start)
        if new_s != p_start:
            p_start = new_s
            continue
        new_e = can_widen_right(p_end)
        if new_e != p_end:
            p_end = new_e
            continue
        break

    # Strip trailing describing words if they are not needed
    while p_end > p_start and norm_toks[p_end - 1] in DESCRIBING_WORDS:
        p_end -= 1

    heard_phrase = _slice_phrase(sentence, tokens, p_start, p_end)
    phrase_toks = norm_toks[p_start:p_end]

    # Rule 4: Low confidence (evaluated on the widened phrase span when available)
    effective_conf = min_confidence
    if phrase_confidence_fn is not None and p_start < p_end:
        effective_conf = min(
            min_confidence,
            phrase_confidence_fn(tokens[p_start]["start"], tokens[p_end - 1]["end"]),
        )
    if effective_conf < 0.6:
        return _result("ambiguous", reason="misheard", heard=heard_phrase)

    # Check if verb stem precedes "do" in widened phrase (e.g., "daal do cup")
    if p_start > 0 and norm_toks[p_start - 1] in VERB_STEMS and phrase_toks and phrase_toks[0] == "do":
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Check comma inside number (Rule 20)
    if any(t["has_comma_in_num"] for t in tokens[p_start:p_end]):
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Rule 20: Correction
    if any(t in CORRECTION_WORDS for t in phrase_toks):
        return _result("ambiguous", reason="correction", heard=heard_phrase)

    # Rule 18: Limits
    for i in range(len(phrase_toks)):
        if _match_phrase_at(phrase_toks, i, LIMIT_PHRASES):
            return _result("ambiguous", reason="limit", heard=heard_phrase)

    # Rule 21: Option ("ya" / "or")
    if any(t in OR_WORDS for t in phrase_toks):
        return _result("ambiguous", reason="option", heard=heard_phrase)

    # Rule 22: "ek inch ke tukdon"
    if "inch" in phrase_toks and any(t in CUT_WORDS for t in norm_toks[p_end : min(len(norm_toks), p_end + 3)]):
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Rule 6: Vague phrases (longest match), including standalone "andaaz se"
    _standalone_estimates = {"andaaz se", "andaze se", "andaaze se", "अंदाज से", "अंदाजे से"}
    if " ".join(phrase_toks) in VAGUE_PHRASES or " ".join(phrase_toks) in VAGUE_UNLESS_COUNTED or " ".join(phrase_toks) in _standalone_estimates:
        return _result("vague", heard=heard_phrase)
    # Check if vague word + number mixed (e.g., "thoda sa ek chammach")
    for i in range(len(phrase_toks)):
        vlen = _match_phrase_at(phrase_toks, i, VAGUE_PHRASES)
        if vlen:
            rest = phrase_toks[:i] + phrase_toks[i + vlen :]
            if not rest:
                return _result("vague", heard=heard_phrase)
            return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Rule 17: Hedges
    is_approx = False
    clean_toks: list[str] = []
    idx = 0
    while idx < len(phrase_toks):
        hlen = _match_phrase_at(phrase_toks, idx, HEDGE_PHRASES)
        if hlen:
            is_approx = True
            idx += hlen
        else:
            clean_toks.append(phrase_toks[idx])
            idx += 1

    if not clean_toks:
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Extract optional trailing/embedded size & unit
    # First check "a" / "an" + "medium" etc.
    size_val: str | None = None
    unit_val: str | None = None

    # Rule 19: Same number twice ("do-do", "aadha-aadha")
    if len(clean_toks) >= 3 and clean_toks[1] == "-" and clean_toks[0] == clean_toks[2]:
        return _result("ambiguous", reason="each", heard=heard_phrase)
    if len(clean_toks) >= 2 and clean_toks[0] == clean_toks[1] and _parse_single_number([clean_toks[0]], language)[0] is not None:
        return _result("ambiguous", reason="each", heard=heard_phrase)

    # Check if unit is at the end (1 or 2 tokens)
    def pop_trailing_unit(toks: list[str]) -> tuple[list[str], str | None]:
        for ulen in (2, 1):
            if len(toks) >= ulen:
                cand = " ".join(toks[-ulen:])
                if cand in UNIT_MAP:
                    return toks[:-ulen], UNIT_MAP[cand]
        return toks, None

    # Check for range: "-" or RANGE_WORDS ("se", "to")
    range_sep_idx = None
    for i, t in enumerate(clean_toks):
        if t == "-" or t in RANGE_WORDS:
            range_sep_idx = i
            break

    if range_sep_idx is not None:
        left_part = clean_toks[:range_sep_idx]
        right_part, unit_val = pop_trailing_unit(clean_toks[range_sep_idx + 1 :])
        v1, l1, _ = _parse_single_number(left_part, language)
        v2, l2, _ = _parse_single_number(right_part, language)
        if v1 is not None and v2 is not None and l1 == len(left_part) and l2 == len(right_part) and v1 < v2:
            return _result(
                "approximate",
                heard=heard_phrase,
                value=_fmt_frac(v1),
                value_max=_fmt_frac(v2),
                unit=unit_val,
            )
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Check unit without number (Rule 15)
    if len(clean_toks) == 1 and clean_toks[0] in UNIT_MAP:
        return _result("ambiguous", reason="no_number", heard=heard_phrase)

    # Check "a" / "an" (Rule 13)
    work = list(clean_toks)
    if work[0] in ARTICLE_WORDS:
        # "a cup and a half"
        if len(work) >= 5 and work[1] in UNIT_MAP:
            rest_str = " ".join(work[2:])
            for add_frac, add_list in ADD_AFTER.items():
                if rest_str in add_list:
                    val = Fraction(1, 1) + Fraction(add_frac)
                    return _result("stated", heard=heard_phrase, value=_fmt_frac(val), unit=UNIT_MAP[work[1]])
        # "a quarter cup"
        if len(work) >= 3 and work[1] in PART_FRACTIONS and work[2] in UNIT_MAP:
            return _result("stated", heard=heard_phrase, value=PART_FRACTIONS[work[1]], unit=UNIT_MAP[work[2]])
        # "a dozen eggs" / "a cup" / "a medium onion" / "an onion"
        if len(work) == 1:
            # Check if ingredient follows directly
            if p_end < len(norm_toks) and ing_norm and norm_toks[p_end : p_end + len(ing_norm)] == ing_norm:
                return _result("stated", heard=heard_phrase, value="1")
            return _result("ambiguous", reason="no_unit", heard=heard_phrase)
        work = ["1"] + work[1:]

    # Rule 13 (fraction form): a fraction below 1, then one "a"/"an", then a unit
    # and nothing else ("1/2 a cup", "half a cup", "½ a teaspoon"). The article
    # belongs to the fraction; it is not a second amount.
    if len(work) >= 3 and work[1] in ARTICLE_WORDS:
        unit_toks = work[2:]
        if len(unit_toks) <= 2 and " ".join(unit_toks) in UNIT_MAP:
            f_val, f_len, _ = _parse_single_number(work[:1], language)
            if f_val is not None and f_len == 1 and 0 < f_val < 1:
                return _result(
                    "approximate" if is_approx else "stated",
                    heard=heard_phrase,
                    value=_fmt_frac(f_val),
                    unit=UNIT_MAP[" ".join(unit_toks)],
                )

    # Check "and a half" / "and a quarter" after unit ("1 cup and a half") or before unit ("one and a half cups")
    for add_frac, add_list in ADD_AFTER.items():
        for add_p in add_list:
            parts = add_p.split()
            if len(work) > len(parts) and work[-len(parts) :] == parts:
                work = work[: -len(parts)]
                v_base, v_len, _ = _parse_single_number(work, language)
                if v_base is not None:
                    rem_toks = work[v_len:]
                    _, u = pop_trailing_unit(rem_toks)
                    if u or not rem_toks:
                        return _result("approximate" if is_approx else "stated", heard=heard_phrase, value=_fmt_frac(v_base + Fraction(add_frac)), unit=u)
            # Check "... and a half <unit>"
            for i in range(1, len(work) - len(parts)):
                if work[i : i + len(parts)] == parts:
                    v_base, v_len, _ = _parse_single_number(work[:i], language)
                    _, u = pop_trailing_unit(work[i + len(parts) :])
                    if v_base is not None and v_len == i and u:
                        return _result("approximate" if is_approx else "stated", heard=heard_phrase, value=_fmt_frac(v_base + Fraction(add_frac)), unit=u)

    # Normal single number + optional size + optional unit
    v1, l1, req_unit = _parse_single_number(work, language)
    if v1 is None:
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    rest = work[l1:]

    # Check bare two-number range (Rule 16): e.g. "teen chaar", "do teen chammach", "3 4"
    if len(rest) >= 1 and not req_unit:
        v2, l2, _ = _parse_single_number(rest, language)
        if v2 is not None:
            rem_after_v2 = rest[l2:]
            rem_after_v2_no_unit, u2 = pop_trailing_unit(rem_after_v2)
            same_style = (_is_numeric_literal(work[0]) is not None) == (_is_numeric_literal(rest[0]) is not None)
            if not rem_after_v2_no_unit and same_style and v2 - v1 == 1 and v1.denominator == 1 and v2.denominator == 1 and v2 < 100:
                if not u2 and not ing_norm:
                    return _result("ambiguous", reason="no_unit", heard=heard_phrase)
                return _result("approximate", heard=heard_phrase, value=_fmt_frac(v1), value_max=_fmt_frac(v2), unit=u2)
            if v2 >= 100:
                return _result("ambiguous", reason="unclear", heard=heard_phrase)
            return _result("ambiguous", reason="two_amounts", heard=heard_phrase)

    # Extract size if present in rest
    if rest:
        for slen in (2, 1):
            if len(rest) >= slen and " ".join(rest[:slen]) in SIZE_MAP:
                size_val = SIZE_MAP[" ".join(rest[:slen])]
                rest = rest[slen:]
                break

    # Extract unit if present in rest
    if rest:
        # Check if rest has a leading unit followed by another amount ("do cup do cup", "ek cup 200 gram")
        for ulen in (2, 1):
            if len(rest) > ulen and " ".join(rest[:ulen]) in UNIT_MAP:
                after_u = rest[ulen:]
                if _parse_single_number(after_u, language)[0] is not None:
                    return _result("ambiguous", reason="two_amounts", heard=heard_phrase)
        rest, unit_val = pop_trailing_unit(rest)

    # If leftover unrecognized tokens remain (e.g. "ek aur chammach", "this one 2 cups")
    if rest:
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    if req_unit and not unit_val:
        return _result("ambiguous", reason="no_unit", heard=heard_phrase)

    # Rule 23: 23, 34, 45, 56, 67, 78, 89 without a unit
    if not unit_val and len(work) == 1 and work[0] in _JOINED_TWO_NUMBERS:
        return _result("ambiguous", reason="unclear", heard=heard_phrase)

    # Rule 14: Number without a unit counts only if ingredient follows directly (modulo size/describing word)
    if not unit_val:
        if not ing_norm:
            return _result("ambiguous", reason="no_unit", heard=heard_phrase)
        # Check tokens between p_end and ingredient
        ing_after = _find_sublist(norm_toks[p_end:], ing_norm)
        if not ing_after:
            return _result("ambiguous", reason="no_unit", heard=heard_phrase)
        between = norm_toks[p_end : p_end + ing_after[0]]
        if any(t not in DESCRIBING_WORDS and t not in SIZE_MAP for t in between):
            return _result("ambiguous", reason="no_unit", heard=heard_phrase)

    return _result(
        "approximate" if is_approx else "stated",
        heard=heard_phrase,
        value=_fmt_frac(v1),
        unit=unit_val,
        size=size_val,
    )
