"""Optional end-to-end tests against REAL free models (downloads models; needs Ollama for the LLM test).

    INDOPSYCHE_INTEGRATION=1 python -m pytest tests/test_models_integration.py -s
"""
import os

import pytest

pytestmark = pytest.mark.skipif(os.getenv("INDOPSYCHE_INTEGRATION") != "1",
                                reason="set INDOPSYCHE_INTEGRATION=1 to run real-model tests")

EMB = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def test_real_embeddings_separate_faithful_from_drift():
    from packages.embeddings import get_embedder
    e = get_embedder(EMB)
    src = "Feeling nervous, anxious, or on edge"
    good = e.similarity(src, "घबराहट या बेचैनी महसूस करना")
    drift = e.similarity(src, "पैसों की वजह से परेशान रहना")
    unrelated = e.similarity(src, "मुझे खाना बनाना पसंद है")
    assert good > drift > unrelated and good > 0.65


def test_real_translator_round_trip():
    from packages.llm.translator import build_translator
    t = build_translator("auto")
    assert t.supports("English", "Hindi")
    hi = t.translate(["Trouble relaxing"], "English", "Hindi")[0]
    assert any("ऀ" <= ch <= "ॿ" for ch in hi)
    back = t.translate([hi], "Hindi", "English")[0]
    assert back and back.isascii()


def test_real_ollama_pipeline():
    from packages.embeddings import get_embedder
    from packages.agents.orchestrator import AgentOrchestrator
    from packages.llm.base import AdaptationRequest
    from packages.llm.local_providers import OllamaProvider
    from packages.llm.translator import build_translator
    from packages.rag.knowledge_base import CulturalKnowledgeBase
    from packages.rewards.evaluator import MultiDimensionalRewardEngine
    model = os.getenv("INDOPSYCHE_OLLAMA_MODEL", "gemma3:4b")
    provider = OllamaProvider(model=model)
    if not provider.health().get("model_available"):
        pytest.skip(f"Ollama with {model} not available")
    emb = get_embedder(EMB)
    o = AgentOrchestrator(CulturalKnowledgeBase(embedder=emb), provider, MultiDimensionalRewardEngine(embedder=emb),
                          build_translator("auto"))
    res = o.run(AdaptationRequest("Not being able to stop or control worrying", "Uncontrollable Worry",
                                  num_candidates=3))
    for sc in res.candidates:
        c = sc.candidate
        print(f"\n#{sc.rank} [{c.origin}] reward={sc.scores['total_reward']} {c.adapted_text}\n"
              f"   self-BT: {c.back_translation}\n   MT-BT:   {c.independent_back_translation}\n"
              f"   flags: {sc.scores['details']['flags'][:3]}")
    ai = [sc for sc in res.candidates if sc.candidate.origin == "AI"]
    assert ai, "LLM produced no candidates"
    assert all(any("ऀ" <= ch <= "ॿ" for ch in sc.candidate.adapted_text) for sc in ai)
    assert all(sc.candidate.independent_back_translation for sc in res.candidates)
    assert res.critic_used
