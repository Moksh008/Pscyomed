"""Agentic adaptation pipeline (PRD §11-12, §26).

Cultural Research Agent  -> retrieves evidence (hybrid BM25 + dense)
Adaptation Agent         -> local LLM (Ollama / transformers) or reviewed offline templates
Baseline agent           -> literal machine translation (PRD Baseline A), for comparison
Back-translation agent   -> INDEPENDENT MT back-translation of every candidate
Critic Agent             -> local LLM judge (if the provider has one)
Evaluators + Ranker      -> multi-dimensional reward engine
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from packages.llm.base import AdaptationRequest, GeneratedCandidate, LLMProvider, ProviderUnsupported
from packages.llm.translator import TranslationUnavailable, Translator
from packages.rag.knowledge_base import CulturalKnowledgeBase
from packages.rewards.evaluator import MultiDimensionalRewardEngine

log = logging.getLogger(__name__)
MT_RATIONALE = ("Literal machine translation baseline (PRD Baseline A), produced by {mt}. Included for comparison; "
                "it does not use cultural evidence and may miss idioms of distress.")


@dataclass
class ScoredCandidate:
    candidate: GeneratedCandidate
    scores: Dict[str, Any]
    rank: int
    critic_notes: Optional[str] = None


@dataclass
class PipelineResult:
    request: AdaptationRequest
    evidence: List[Dict[str, Any]]
    prompt: str
    provider: str
    model_version: str
    candidates: List[ScoredCandidate] = field(default_factory=list)
    critic_used: bool = False
    translator: Optional[str] = None
    notes: List[str] = field(default_factory=list)


class AgentOrchestrator:
    def __init__(self, kb: CulturalKnowledgeBase, provider: LLMProvider, reward_engine: MultiDimensionalRewardEngine,
                 translator: Optional[Translator] = None, evidence_top_k: int = 5, include_mt_baseline: bool = True):
        self.kb = kb
        self.provider = provider
        self.reward_engine = reward_engine
        self.translator = translator or Translator()
        self.evidence_top_k = evidence_top_k
        self.include_mt_baseline = include_mt_baseline

    # ------------------------------------------------------------ agents
    def research(self, req: AdaptationRequest) -> List[Dict[str, Any]]:
        query = f"{req.source_text} {req.construct} {req.instrument_name}"
        evidence = self.kb.search(query, target_language=req.target_language,
                                  target_population=req.target_population, top_k=self.evidence_top_k)
        if not any(d.get("source_type") == "guideline" for d in evidence):
            evidence.extend(self.kb.search(f"adaptation equivalence {req.construct}", source_type="guideline", top_k=1))
        return evidence

    def _mt(self, texts: List[str], src: str, tgt: str) -> Optional[List[str]]:
        if not texts or not self.translator.supports(src, tgt):
            return None
        try:
            return self.translator.translate(texts, src, tgt)
        except TranslationUnavailable as e:
            log.warning("Machine translation unavailable: %s", e)
            return None

    def mt_baseline(self, req: AdaptationRequest) -> Optional[GeneratedCandidate]:
        out = self._mt([req.source_text], req.source_language, req.target_language)
        if not out or not out[0].strip():
            return None
        return GeneratedCandidate(out[0].strip(), "", MT_RATIONALE.format(mt=self.translator.name),
                                  ["Literal translation: verify idiomatic and conceptual equivalence"], [], 0.4,
                                  origin="MT")

    def back_translate(self, req: AdaptationRequest, cands: List[GeneratedCandidate]) -> None:
        bts = self._mt([c.adapted_text for c in cands], req.target_language, req.source_language)
        if not bts:
            return
        for c, bt in zip(cands, bts):
            bt = bt.strip()
            if self._bt_unreliable(c.adapted_text, bt):
                # Small MT models hallucinate on short fragments; a bogus back-translation must not drive scores.
                c.risks.append(f"Independent MT back-translation rejected as unreliable: \"{bt[:120]}\"")
                c.independent_back_translation = None
                continue
            c.independent_back_translation = bt
            if c.origin == "MT" and not c.back_translation:
                c.back_translation = bt

    def _bt_unreliable(self, adapted: str, bt: str) -> bool:
        if not bt:
            return True
        n_src, n_bt = max(1, len(adapted.split())), len(bt.split())
        if n_bt / n_src > 2.5:  # hallucinated continuations are much longer than the source
            return True
        emb = getattr(self.reward_engine, "embedder", None)
        if emb is not None:
            sim = emb.similarity(adapted, bt)
            if sim is not None and sim < 0.5:
                return True
        return False

    def score(self, req: AdaptationRequest, cand: GeneratedCandidate, evidence: List[Dict[str, Any]],
              judge: Any = None) -> Dict[str, Any]:
        return self.reward_engine.evaluate_candidate(
            source_text=req.source_text, construct=req.construct, adapted_text=cand.adapted_text,
            back_translation=cand.back_translation, cultural_rationale=cand.cultural_rationale, evidence=evidence,
            evidence_ids=cand.evidence_ids, target_language=req.target_language, self_reported_risks=cand.risks,
            judge=judge, independent_back_translation=cand.independent_back_translation)

    # ------------------------------------------------------------ pipeline
    def run(self, req: AdaptationRequest) -> PipelineResult:
        evidence = self.research(req)
        notes: List[str] = []
        prompt, model_version = "", self.provider.model_version
        try:
            gen = self.provider.generate_candidates(req, evidence)
            cands, prompt, model_version = list(gen.candidates), gen.prompt, gen.model_version
        except ProviderUnsupported as e:
            # No generator for this item/language: fall back to the MT draft, clearly flagged for experts.
            if not self.translator.supports(req.source_language, req.target_language):
                raise
            notes.append(str(e))
            cands = []
        if self.include_mt_baseline or not cands:
            base = self.mt_baseline(req)
            if base and all(base.adapted_text != c.adapted_text for c in cands):
                if not cands:
                    base.risks.append("No AI adaptation available for this item: expert adaptation required")
                cands.append(base)
        if not cands:
            raise ProviderUnsupported(notes[0] if notes else "No candidates could be generated")
        self.back_translate(req, cands)

        judgements = self.provider.critique(req, cands, evidence) or []
        by_index = {j.index: j for j in judgements}
        scored = [self.score(req, c, evidence, by_index.get(i)) for i, c in enumerate(cands)]
        ranks = self.reward_engine.rank(scored)
        result = PipelineResult(req, evidence, prompt or "(no generator prompt: machine translation only)",
                                self.provider.name, model_version, critic_used=bool(judgements),
                                translator=self.translator.name if self.translator.name != "none" else None,
                                notes=notes)
        for i, (c, s, rk) in enumerate(zip(cands, scored, ranks)):
            j = by_index.get(i)
            result.candidates.append(ScoredCandidate(c, s, rk, j.verdict if j else None))
        result.candidates.sort(key=lambda sc: sc.rank)
        return result
