"""JSON schemas and validation for LLM outputs, shared by all local providers."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from packages.llm.base import AdaptationRequest, CriticJudgement, GeneratedCandidate, ProviderError

log = logging.getLogger(__name__)

CANDIDATES_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "adapted_text": {"type": "string"},
                    "back_translation": {"type": "string"},
                    "cultural_rationale": {"type": "string"},
                    "risks": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                },
                # no numeric "confidence": small local models tend to loop on number fields in JSON mode
                "required": ["adapted_text", "back_translation", "cultural_rationale", "risks", "evidence_ids"],
            },
            "maxItems": 5,
        }
    },
    "required": ["candidates"],
}

# Minimal schema for the last retry: fewer fields = fewer ways for a small model to derail.
CANDIDATES_LITE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"candidates": {"type": "array", "maxItems": 5, "items": {
        "type": "object",
        "properties": {"adapted_text": {"type": "string"}, "back_translation": {"type": "string"},
                       "cultural_rationale": {"type": "string"}},
        "required": ["adapted_text", "back_translation", "cultural_rationale"]}}},
    "required": ["candidates"],
}

CRITIC_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "judgements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "semantic": {"type": "number"},
                    "cultural": {"type": "number"},
                    "linguistic": {"type": "number"},
                    "psychometric": {"type": "number"},
                    "drift_risk": {"type": "number"},
                    "issues": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
                    "verdict": {"type": "string"},
                },
                "required": ["index", "semantic", "cultural", "linguistic", "psychometric", "drift_risk", "issues",
                             "verdict"],
            },
        }
    },
    "required": ["judgements"],
}

OPTIONS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"options": {"type": "array", "items": {"type": "string"}}},
    "required": ["options"],
}

JSON_INSTRUCTION = "\n\nRespond with a single JSON object only, matching this JSON schema:\n"


def clamp01(x: Any, default: float = 0.0) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    if v > 1.0 and v <= 10.0:  # small models sometimes answer on a 0-10 scale
        v /= 10.0
    return max(0.0, min(1.0, v))


def _balanced_end(text: str, start: int) -> int:
    """Index of the brace closing the object that opens at `start` (string/escape aware), or -1 if unclosed."""
    depth, in_str, esc = 0, False, False
    for j in range(start, len(text)):
        ch = text[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return j
    return -1


def extract_json(text: str) -> Dict[str, Any]:
    """Parse the JSON object in a model response (tolerates fences, prose, think tags and truncation)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        return json.loads(text, strict=False)  # tolerate raw newlines/tabs inside strings (common in local LLMs)
    except json.JSONDecodeError:
        pass
    first = text.find("{")
    if first != -1:
        end = _balanced_end(text, first)
        if end != -1:
            try:
                return json.loads(text[first:end + 1], strict=False)
            except json.JSONDecodeError:
                pass
        # truncated or partly malformed output: keep the array elements that do parse
        salvaged = salvage_array(text)
        if salvaged is not None:
            log.warning("Recovered %d complete object(s) from imperfect model output",
                        len(next(iter(salvaged.values()))))
            return salvaged
    log.warning("Unparseable model output (%d chars): %r ... %r", len(text), text[:200], text[-120:])
    raise ProviderError("Model returned no valid JSON")


def salvage_array(text: str) -> Optional[Dict[str, Any]]:
    """Recover the complete objects of a truncated `{"key": [ {...}, {...}, {...` response.

    Local models sometimes degenerate (e.g. endless whitespace) and are cut off by the token limit mid-array.
    """
    m = re.search(r'\{\s*"(\w+)"\s*:\s*\[', text)
    if not m:
        return None
    key, i, objs = m.group(1), m.end(), []
    while True:
        start = text.find("{", i)
        if start == -1:
            break
        end = _balanced_end(text, start)
        if end == -1:
            break  # incomplete trailing object
        try:
            objs.append(json.loads(text[start:end + 1], strict=False))
        except json.JSONDecodeError:
            pass
        i = end + 1
    return {key: objs} if objs else None


_QUOTES = "\"'`‘’“”«»„‚"


def clean_text(value) -> str:
    """Strip whitespace and wrapping quotes that small models often add (they also confuse MT models)."""
    text = str(value or "").strip()
    while len(text) >= 2 and text[0] in _QUOTES and text[-1] in _QUOTES:
        text = text[1:-1].strip()
    return text.strip(_QUOTES + " ").strip() if text[:1] in _QUOTES or text[-1:] in _QUOTES else text


_STR = r'"((?:[^"\\]|\\.)*)"'


def regex_candidates(text: str) -> Optional[Dict[str, Any]]:
    """Last-resort extraction of candidate fields from badly broken JSON-like output."""
    texts = re.findall(r'"adapted_text"\s*:\s*' + _STR, text or "")
    if not texts:
        return None
    backs = re.findall(r'"back_translation"\s*:\s*' + _STR, text)
    rats = re.findall(r'"cultural_rationale"\s*:\s*' + _STR, text)

    def unesc(v: str) -> str:
        return json.loads('"' + v + '"', strict=False) if v else ""

    out = []
    for i, t in enumerate(texts):
        try:
            out.append({"adapted_text": unesc(t), "back_translation": unesc(backs[i]) if i < len(backs) else "",
                        "cultural_rationale": unesc(rats[i]) if i < len(rats) else "", "risks": [],
                        "evidence_ids": []})
        except json.JSONDecodeError:
            continue
    return {"candidates": out} if out else None


def strip_response_options(text: str) -> str:
    """Remove response-scale text a model appended to the item (e.g. 'item | कुछ दिन | हर दिन')."""
    return text.split("|", 1)[0].strip() if "|" in text else text


def parse_candidates(data: Dict[str, Any], req: AdaptationRequest,
                     evidence: List[Dict[str, Any]]) -> List[GeneratedCandidate]:
    known = {d["id"] for d in evidence}
    out: List[GeneratedCandidate] = []
    seen = set()
    for c in (data.get("candidates") or [])[: req.num_candidates]:
        if not isinstance(c, dict):
            continue
        raw_text = clean_text(c.get("adapted_text"))
        text = clean_text(strip_response_options(raw_text))
        if not text or text in seen or text.lower() == req.source_text.lower():
            continue
        seen.add(text)
        ids = [str(e) for e in (c.get("evidence_ids") or [])]
        risks = [str(r) for r in (c.get("risks") or [])]
        if text != raw_text:
            risks.append("Response options were removed from the generated item text")
        bogus = [e for e in ids if e not in known]
        if bogus:
            risks.append(f"Cited evidence not in retrieved set (removed): {', '.join(bogus)}")
        out.append(GeneratedCandidate(text, clean_text(c.get("back_translation")),
                                      str(c.get("cultural_rationale") or "").strip(), risks,
                                      [e for e in ids if e in known], clamp01(c.get("confidence"), 0.0)))  # 0 = not reported
    if not out:
        raise ProviderError("Model produced no usable candidates")
    return out


def parse_judgements(data: Dict[str, Any], n: int) -> Optional[List[CriticJudgement]]:
    out = []
    for j in data.get("judgements") or []:
        if not isinstance(j, dict):
            continue
        idx = j.get("index")
        if isinstance(idx, float):
            idx = int(idx)
        if not isinstance(idx, int) or not 0 <= idx < n:
            continue
        out.append(CriticJudgement(idx, clamp01(j.get("semantic")), clamp01(j.get("cultural")),
                                   clamp01(j.get("linguistic")), clamp01(j.get("psychometric")),
                                   clamp01(j.get("drift_risk")), [str(i) for i in j.get("issues") or []],
                                   str(j.get("verdict") or "")))
    return out or None
