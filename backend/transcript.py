"""Transcript sentence splitting and deterministic fallback recipe builder.

Implements DESIGN_HACKATHON.md §9.2 and §9.6. Standard library only.
"""

from __future__ import annotations

import math
from typing import Any

SENTENCE_END_PUNCT = frozenset({".", "?", "!", "।"})
PAUSE_SPLIT_SECONDS = 1.5
MAX_WORDS_PER_SENTENCE = 30
MIN_WORDS_BEFORE_JOIN = 3
NEIGHBOR_ISOLATION_GAP = 3.0
FALLBACK_PAUSE_SECONDS = 3.0
FALLBACK_MAX_SENTENCES_PER_STEP = 4
MAX_SENTENCES_LIMIT = 400


class TranscriptError(ValueError):
    """Base error for invalid or out-of-bounds transcript content."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _parse_float(value: Any, default: float | None = None) -> float | None:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_confidence(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        val = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(val) or val < 0.0 or val > 1.0:
        return 0.0
    return val


def _extract_tokens(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert raw Transcribe items into word tokens with attached trailing punctuation."""
    tokens: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        alts = item.get("alternatives") or []
        content = ""
        conf = 0.0
        if isinstance(alts, list) and alts and isinstance(alts[0], dict):
            content = str(alts[0].get("content") or "")
            conf = _safe_confidence(alts[0].get("confidence"))

        if not content:
            continue

        if item_type == "pronunciation":
            start = _parse_float(item.get("start_time"))
            end = _parse_float(item.get("end_time"))
            tokens.append({
                "word": content,
                "punct": "",
                "start": start,
                "end": end,
                "confidence": conf,
            })
        elif item_type == "punctuation":
            if tokens:
                tokens[-1]["punct"] += content
    return tokens


def _gap(prev_tok: dict[str, Any], next_tok: dict[str, Any]) -> float:
    prev_end = prev_tok.get("end")
    next_start = next_tok.get("start")
    if prev_end is None or next_start is None:
        return 0.0
    return max(0.0, next_start - prev_end)


def _split_long_chunk(chunk: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Recursively split chunks exceeding MAX_WORDS_PER_SENTENCE at the largest gap."""
    if len(chunk) <= MAX_WORDS_PER_SENTENCE:
        return [chunk]
    best_idx = 1
    best_gap = -1.0
    for i in range(1, len(chunk)):
        g = _gap(chunk[i - 1], chunk[i])
        if g > best_gap:
            best_gap = g
            best_idx = i
    # If all gaps are 0.0, split near the middle to avoid degenerate 1-word splits.
    if best_gap == 0.0:
        best_idx = len(chunk) // 2
    return _split_long_chunk(chunk[:best_idx]) + _split_long_chunk(chunk[best_idx:])


def _merge_short_chunks(chunks: list[list[dict[str, Any]]]) -> list[list[dict[str, Any]]]:
    """Join chunks under MIN_WORDS_BEFORE_JOIN to the neighbor with the shorter gap."""
    if len(chunks) <= 1:
        return chunks

    changed = True
    while changed and len(chunks) > 1:
        changed = False
        for i, chunk in enumerate(chunks):
            if len(chunk) >= MIN_WORDS_BEFORE_JOIN:
                continue
            left_gap = _gap(chunks[i - 1][-1], chunk[0]) if i > 0 else float("inf")
            right_gap = _gap(chunk[-1], chunks[i + 1][0]) if i + 1 < len(chunks) else float("inf")

            if left_gap >= NEIGHBOR_ISOLATION_GAP and right_gap >= NEIGHBOR_ISOLATION_GAP:
                continue

            if left_gap <= right_gap and i > 0:
                chunks[i - 1] = chunks[i - 1] + chunk
                chunks.pop(i)
                changed = True
                break
            elif i + 1 < len(chunks):
                chunks[i + 1] = chunk + chunks[i + 1]
                chunks.pop(i)
                changed = True
                break
    return chunks


def _format_sentence_text(chunk: list[dict[str, Any]]) -> str:
    return " ".join(f"{t['word']}{t['punct']}" for t in chunk)


def build_sentences(transcript_data: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split Transcribe output into numbered sentences preserving exact words and times.

    Accepts either the full Transcribe JSON dict (`results.items`) or a raw items list.
    Returns a list of sentence dicts: {id, start, end, text, confidence}.
    """
    if isinstance(transcript_data, dict):
        results = transcript_data.get("results") or {}
        items = results.get("items") or []
    elif isinstance(transcript_data, list):
        items = transcript_data
    else:
        raise TranscriptError("TRANSCRIPT_UNAVAILABLE", "Invalid transcript structure")

    if not isinstance(items, list):
        raise TranscriptError("TRANSCRIPT_UNAVAILABLE", "Transcript items must be a list")

    tokens = _extract_tokens(items)
    if not tokens:
        return []

    raw_chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for idx, tok in enumerate(tokens):
        if current:
            if _gap(current[-1], tok) >= PAUSE_SPLIT_SECONDS:
                raw_chunks.append(current)
                current = []
        current.append(tok)
        if any(ch in SENTENCE_END_PUNCT for ch in tok["punct"]):
            raw_chunks.append(current)
            current = []
    if current:
        raw_chunks.append(current)

    sized_chunks: list[list[dict[str, Any]]] = []
    for ch in raw_chunks:
        sized_chunks.extend(_split_long_chunk(ch))

    merged_chunks = _merge_short_chunks(sized_chunks)

    sentences: list[dict[str, Any]] = []
    for idx, ch in enumerate(merged_chunks, start=1):
        starts = [t["start"] for t in ch if t["start"] is not None]
        ends = [t["end"] for t in ch if t["end"] is not None]
        confs = [t["confidence"] for t in ch]
        word_confs: list[dict[str, Any]] = []
        pos = 0
        for w_idx, tok in enumerate(ch):
            if w_idx > 0:
                pos += 1
            w_start = pos
            w_end = w_start + len(tok["word"])
            word_confs.append({
                "start": w_start,
                "end": w_end,
                "word": tok["word"],
                "confidence": tok["confidence"],
            })
            pos = w_end + len(tok["punct"])
        sentences.append({
            "id": f"u{idx}",
            "start": starts[0] if starts else 0.0,
            "end": ends[-1] if ends else (starts[-1] if starts else 0.0),
            "text": _format_sentence_text(ch),
            "confidence": min(confs) if confs else 0.0,
            "_word_confs": word_confs,
        })
    return sentences


def build_fallback_recipe(sentences: list[dict[str, Any]], language: str = "hi_mixed") -> dict[str, Any]:
    """Build deterministic code-only fallback recipe (§9.6, §12.2).

    Starts a new step at a pause of 3.0 s or more, or after 4 sentences.
    """
    steps: list[dict[str, Any]] = []
    if sentences:
        groups: list[list[dict[str, Any]]] = []
        cur: list[dict[str, Any]] = []
        for s in sentences:
            if cur:
                pause = max(0.0, float(s.get("start", 0.0)) - float(cur[-1].get("end", 0.0)))
                if pause >= FALLBACK_PAUSE_SECONDS or len(cur) >= FALLBACK_MAX_SENTENCES_PER_STEP:
                    groups.append(cur)
                    cur = []
            cur.append(s)
        if cur:
            groups.append(cur)

        for step_num, grp in enumerate(groups, start=1):
            steps.append({
                "n": step_num,
                "sentences": [s["id"] for s in grp],
                "start": grp[0]["start"],
                "end": grp[-1]["end"],
                "time": {"status": "not_stated"},
                "heat": {"status": "not_stated"},
                "done_when": {"status": "not_stated"},
            })

    public_sentences = [{k: v for k, v in s.items() if not k.startswith("_")} for s in sentences]
    return {
        "version": "h1",
        "organized_by": "code",
        "language": language,
        "sentences": public_sentences,
        "ingredients": [],
        "steps": steps,
        "tips": [],
        "other": [],
        "please_check": [],
    }
