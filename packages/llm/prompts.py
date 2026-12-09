"""Prompt construction shared by all providers, so the exact instructions are stored in the audit trail."""
from __future__ import annotations

from typing import Any, Dict, List

from packages.llm.base import AdaptationRequest, GeneratedCandidate

ADAPTATION_SYSTEM = """You are a cross-cultural adaptation specialist working with clinical psychologists and \
psychometricians to adapt psychological assessment items for Indian populations, following the ITC Guidelines \
for Translating and Adapting Tests and Beaton et al. (2000).

Your output is a research candidate for expert review, never a validated clinical instrument.

Rules:
- Preserve the psychological construct of the original item exactly. Do not drift toward financial stress, \
family conflict, social conformity, physical illness, or any other construct.
- Aim for semantic, idiomatic, experiential and conceptual equivalence, not literal translation.
- Use natural, everyday language of the target population at the requested reading level.
- Prefer documented idioms of distress from the supplied evidence; never invent cultural practices or \
stereotypes, and never treat stereotypes as clinical facts.
- Keep the item compatible with the original response options and time frame.
- Avoid leading wording, double-barreled constructions that were not in the original, and stigmatising terms.
- Only cite evidence IDs that appear in the supplied evidence. If no evidence supports a choice, say so in \
the rationale and lower your confidence.
- Make the candidates genuinely different from one another (e.g. literal-leaning, idiomatic, population-specific).
- back_translation must be a faithful English back-translation of adapted_text, not of the original item."""

CRITIC_SYSTEM = """You are a critical reviewer panel (linguist, psychometrician, cultural psychiatrist) \
evaluating candidate adaptations of a psychological assessment item. Be strict and specific; your scores are \
evaluation signals for human experts, not clinical truth.

Score each candidate from 0.0 to 1.0 on:
- semantic: preservation of the original item's meaning and construct
- cultural: resonance with documented expressions of the target population, without stereotypes
- linguistic: grammaticality, naturalness and readability in the target language
- psychometric: absence of leading/double-barreled/ambiguous wording, response-option compatibility
- drift_risk: probability the item now measures a different construct (higher is worse)
List concrete issues. Do not reward unsupported cultural claims."""


def format_evidence(evidence: List[Dict[str, Any]]) -> str:
    if not evidence:
        return "(no evidence retrieved)"
    return "\n\n".join(
        f"[{d['id']}] {d.get('title', '')}\nSource: {d.get('source', '')} | type: {d.get('source_type', '')} | "
        f"language: {d.get('language', '')} | region: {d.get('region', '')}\n{d.get('content', '')}"
        for d in evidence)


def adaptation_user_prompt(req: AdaptationRequest, evidence: List[Dict[str, Any]]) -> str:
    feedback = "\n".join(f"- {f}" for f in req.expert_feedback) or "(none)"
    options = " | ".join(req.response_options) or "(not specified)"
    return f"""Adapt this assessment item.

Instrument: {req.instrument_name or '(unnamed)'}
Original item ({req.source_language}): "{req.source_text}"
Construct to preserve: {req.construct}
Response options: {options}
Target language: {req.target_language}
Target population: {req.target_population}
Region: {req.region}
Reading level: {req.reading_level}

Expert feedback on earlier versions (address it):
{feedback}

Retrieved evidence:
{format_evidence(evidence)}

Produce exactly {req.num_candidates} candidate adaptations. For each give: adapted_text (in {req.target_language}, \
native script), back_translation (English), cultural_rationale (cite evidence IDs in square brackets), risks \
(at most 2 short phrases), evidence_ids (IDs actually relied on), confidence (0.0-1.0).
Keep each cultural_rationale under 40 words. Write adapted_text as a statement in the same form as the original (not a question), without quotation marks, and containing ONLY the item itself (never the response options)."""


def critic_user_prompt(req: AdaptationRequest, candidates: List[GeneratedCandidate],
                       evidence: List[Dict[str, Any]]) -> str:
    listing = "\n\n".join(
        f"Candidate {i}:\nadapted_text: {c.adapted_text}\nback_translation: {c.back_translation}\n"
        f"rationale: {c.cultural_rationale}" for i, c in enumerate(candidates))
    return f"""Original item ({req.source_language}): "{req.source_text}"
Construct: {req.construct}
Target: {req.target_language}, {req.target_population}, {req.region}
Response options: {' | '.join(req.response_options) or '(not specified)'}

Evidence available to the generator:
{format_evidence(evidence)}

{listing}

Return one judgement per candidate, using the candidate index. Keep each issue to one short sentence (max 3 issues)."""
