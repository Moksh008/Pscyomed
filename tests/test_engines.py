"""Unit tests for the statistical, reward, retrieval, ingestion and LLM-provider components."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from packages.ingestion.extractor import IngestionError, parse_items_from_text
from packages.llm.base import AdaptationRequest, ProviderError, ProviderUnsupported
from packages.llm.offline import OfflineProvider
from packages.psychometrics import engine as psy
from packages.rag.knowledge_base import CulturalKnowledgeBase
from packages.rewards.evaluator import MultiDimensionalRewardEngine, soft_f1


# ---------------------------------------------------------------- psychometrics
def test_cronbach_alpha_matches_reference_formula():
    df = psy.synthetic_pilot(n=200, k=6, seed=1)
    x = df.to_numpy(float)
    k = x.shape[1]
    expected = k / (k - 1) * (1 - x.var(0, ddof=1).sum() / x.sum(1).var(ddof=1))
    assert psy.cronbach_alpha(df) == pytest.approx(expected)


def test_alpha_known_value():
    # Hand-computable example: 3 items perfectly correlated -> alpha = 1
    df = pd.DataFrame({"a": [1, 2, 3, 4], "b": [1, 2, 3, 4], "c": [1, 2, 3, 4]})
    assert psy.cronbach_alpha(df) == pytest.approx(1.0)
    lo, hi = psy.alpha_confidence_interval(0.8, n=100, k=10)
    assert lo < 0.8 < hi


def test_omega_parallel_items_close_to_alpha():
    rng = np.random.default_rng(0)
    f = rng.normal(size=2000)
    df = pd.DataFrame({f"i{j}": 0.7 * f + rng.normal(scale=0.7, size=2000) for j in range(6)})
    alpha, omega = psy.cronbach_alpha(df), psy.mcdonald_omega(df)
    assert abs(alpha - omega) < 0.02  # tau-equivalent items: omega ≈ alpha
    loadings = psy.one_factor_loadings(df)
    assert np.allclose(loadings, 0.707, atol=0.05)


def test_item_analysis_flags_bad_item():
    df = psy.synthetic_pilot(n=300, k=5, seed=3)
    df["noise"] = np.random.default_rng(9).integers(0, 4, len(df))
    items = {i["item"]: i for i in psy.item_analysis(df, 0, 3)}
    assert items["noise"]["corrected_item_total_r"] < 0.2 and items["noise"]["flag"]
    assert items["item_1"]["corrected_item_total_r"] > 0.5
    assert items["noise"]["alpha_if_deleted"] > psy.cronbach_alpha(df)


def test_cohen_kappa_matches_sklearn():
    from sklearn.metrics import cohen_kappa_score
    a = ["A", "A", "B", "B", "C", "A", "B", "C", "C", "A"]
    b = ["A", "B", "B", "B", "C", "A", "A", "C", "B", "A"]
    assert psy.cohen_kappa(a, b) == pytest.approx(cohen_kappa_score(a, b))


def test_fleiss_kappa_reference_example():
    # Fleiss (1971) example as reproduced on Wikipedia: kappa = 0.210
    table = [[0, 0, 0, 0, 14], [0, 2, 6, 4, 2], [0, 0, 3, 5, 6], [0, 3, 9, 2, 0], [2, 2, 8, 1, 1],
             [7, 7, 0, 0, 0], [3, 2, 6, 3, 0], [2, 5, 3, 2, 2], [6, 5, 2, 1, 0], [0, 2, 2, 3, 7]]
    assert psy.fleiss_kappa(table) == pytest.approx(0.210, abs=0.001)


def test_content_validity():
    ratings = [{"item": "1", "rating": r} for r in (4, 4, 3, 4)] + [{"item": "2", "rating": r} for r in (4, 2, 4, 1)]
    cvi = psy.content_validity(ratings, relevant_threshold=3)
    by = {i["item"]: i for i in cvi["items"]}
    assert by["1"]["i_cvi"] == 1.0 and by["2"]["i_cvi"] == 0.5
    assert cvi["s_cvi_ave"] == 0.75 and cvi["s_cvi_ua"] == 0.5


def test_prepare_responses_strips_pii():
    df = pd.DataFrame({"Respondent ID": [1, 2], "Phone": ["9", "8"], "q1": [1, 2], "q2": ["2", "x"]})
    clean, dropped = psy.prepare_responses(df)
    assert list(clean.columns) == ["q1", "q2"] and "Respondent ID" in dropped and "Phone" in dropped


# ---------------------------------------------------------------- reward engine
def _score(engine, **kw):
    base = dict(source_text="Feeling nervous, anxious, or on edge", construct="Generalized Anxiety",
                adapted_text="घबराहट, बेचैनी या मन अशांत महसूस होना",
                back_translation="Feeling nervousness, restlessness, or an unsettled mind",
                cultural_rationale="Uses idioms [LEX_HI_ANXIETY]",
                evidence=CulturalKnowledgeBase().search("nervous anxious", "Hindi"), evidence_ids=["LEX_HI_ANXIETY"])
    base.update(kw)
    return engine.evaluate_candidate(**base)


def test_reward_prefers_good_adaptation_over_drift_and_untranslated():
    e = MultiDimensionalRewardEngine()
    good = _score(e)
    drift = _score(e, adapted_text="पैसों और परिवार की वजह से घबराहट होना",
                   back_translation="Feeling nervous because of money and family quarrel")
    untranslated = _score(e, adapted_text="Feeling nervous, anxious, or on edge",
                          back_translation="Feeling nervous, anxious, or on edge")
    assert good["total_reward"] > drift["total_reward"]
    assert good["total_reward"] > untranslated["total_reward"]
    assert drift["penalty_risk"] >= 0.35
    assert any("financial" in f for f in drift["details"]["flags"])
    assert untranslated["score_linguistic"] < 0.5
    for k in ("score_semantic", "score_cultural", "score_linguistic", "score_psychometric", "total_reward"):
        assert 0 <= good[k] <= 1


def test_reward_psychometric_flags():
    e = MultiDimensionalRewardEngine()
    s = _score(e, back_translation="Always feeling nervous, all the time")
    assert s["score_psychometric"] < 1 and any("Absolute" in f for f in s["details"]["flags"])
    neg = _score(e, source_text="Trouble relaxing", back_translation="Feeling relaxed")
    assert any("polarity" in f for f in neg["details"]["flags"])


def test_reward_blends_judge():
    e = MultiDimensionalRewardEngine()
    judge = SimpleNamespace(semantic=0.1, cultural=0.1, linguistic=0.1, psychometric=0.1, drift_risk=0.9,
                            issues=["meaning lost"], verdict="reject")
    with_judge = _score(e, judge=judge)
    assert with_judge["total_reward"] < _score(e)["total_reward"]
    assert with_judge["details"]["judge"]["verdict"] == "reject"


def test_soft_f1_synonyms():
    assert soft_f1("Feeling nervous", "Feeling anxious") == 1.0
    assert soft_f1("Trouble relaxing", "Bananas are yellow") == 0.0


# ---------------------------------------------------------------- retrieval
def test_kb_retrieval_and_language_filter():
    kb = CulturalKnowledgeBase()
    hits = kb.search("Becoming easily annoyed or irritable", target_language="Hindi", top_k=3)
    assert hits[0]["id"] == "LEX_HI_IRRITABILITY_DREAD" and hits[0]["relevance"] == 1.0
    assert all(h["language"] in ("Hindi", "English", "Multilingual") for h in hits)
    assert not kb.search("nervous", target_language="Tamil", source_type="lexicon")
    assert kb.search("zzzz-nonexistent-token") == []


# ---------------------------------------------------------------- ingestion
def test_parse_wrapped_pdf_lines_and_noise():
    text = ("Over the last 2 weeks, how often have you been bothered by:\n"
            "1. Feeling nervous, anxious,\nor on edge 0 1 2 3\n"
            "2) Trouble relaxing\n\nTotal score:\n")
    ext = parse_items_from_text(text, "GAD")
    assert [i.original_text for i in ext.items] == ["Feeling nervous, anxious, or on edge", "Trouble relaxing"]
    with pytest.raises(IngestionError):
        parse_items_from_text("   ")


# ---------------------------------------------------------------- providers
def test_offline_provider_matches_templates_and_refuses_unknown():
    p = OfflineProvider()
    kb = CulturalKnowledgeBase()
    req = AdaptationRequest("Feeling down, depressed, or hopeless", "Depression", num_candidates=2)
    res = p.generate_candidates(req, kb.search(req.source_text, "Hindi"))
    assert len(res.candidates) == 2 and "उदास" in res.candidates[0].adapted_text
    with pytest.raises(ProviderUnsupported):
        p.generate_candidates(AdaptationRequest("I like painting", "Wellbeing"), [])
    with pytest.raises(ProviderUnsupported):
        p.generate_candidates(AdaptationRequest("Trouble relaxing", "Anxiety", target_language="Tamil"), [])


def test_reward_hindi_tokenization_no_false_double_barrel():
    # "या" (or) must not be matched inside "ध्यान"; repeated short function words are not "repeated words"
    e = MultiDimensionalRewardEngine()
    s = _score(e, source_text="Trouble concentrating on things such as reading the newspaper or watching television",
               construct="Depression",
               adapted_text="चीज़ों पर ध्यान लगाने में परेशानी होना, जैसे अख़बार पढ़ते या टीवी देखते समय",
               back_translation="Trouble concentrating on things, such as while reading the newspaper or watching TV")
    assert not any("double-barreled" in f for f in s["details"]["flags"])
    assert not any("Repeated" in f for f in s["details"]["flags"])


def test_settings_parse_comma_and_json_cors(monkeypatch):
    from apps.api.config import Settings
    monkeypatch.setenv("INDOPSYCHE_CORS_ORIGINS", "https://a.org, https://b.org")
    assert Settings().cors_origins == ["https://a.org", "https://b.org"]
    monkeypatch.setenv("INDOPSYCHE_CORS_ORIGINS", '["https://c.org"]')
    assert Settings().cors_origins == ["https://c.org"]


def test_production_rejects_insecure_defaults(monkeypatch):
    from apps.api.config import Settings
    monkeypatch.setenv("INDOPSYCHE_ENVIRONMENT", "production")
    monkeypatch.setenv("INDOPSYCHE_SECRET_KEY", "dev-insecure-change-me")
    with pytest.raises(RuntimeError):
        Settings().validate_for_production()


def test_parse_statement_set_format_ignores_scoring_table():
    # BDI-style layout (own wording): bare number, then score/statement pairs, then a scoring table
    blocks = []
    for n in range(1, 5):
        blocks.append(f"{n}.\n0\nI feel fine about thing {n}.\n1\nI feel somewhat bad about thing {n}.\n"
                      f"2\nI feel bad about thing {n}\nmost of the time.\n3\nI feel terrible about thing {n}.\n")
    text = "Mood Inventory\n" + "\n".join(blocks) + "SCORING\nTotal Score_______Level\n1-10_______Normal\n11-16____Mild\n"
    ext = parse_items_from_text(text, "Mood Inventory")
    assert len(ext.items) == 4 and ext.warnings
    first = ext.items[0]
    assert first.response_type == "Statement set" and len(first.response_options) == 4
    assert first.response_options[2] == "2: I feel bad about thing 1 most of the time."
    assert first.original_text.startswith("0: I feel fine about thing 1.")
    assert not any("Normal" in o for it in ext.items for o in it.response_options)


def test_off_construct_idioms_earn_no_credit_and_add_risk():
    from packages.rewards.evaluator import idiom_matches_source
    assert idiom_matches_source("बेचैनी", "Feeling nervous, anxious, or on edge")
    assert not idiom_matches_source("बेचैनी", "Becoming easily annoyed or irritable")
    assert idiom_matches_source("गुस्सा", "Becoming easily annoyed or irritable")
    e = MultiDimensionalRewardEngine()
    kw = dict(source_text="Becoming easily annoyed or irritable", construct="Irritability",
              back_translation="Getting annoyed easily", evidence=CulturalKnowledgeBase().search("irritable", "Hindi"))
    right = e.evaluate_candidate(adapted_text="आसानी से चिढ़ जाना या गुस्सा आना", **kw)
    wrong = e.evaluate_candidate(adapted_text="बेचैनी और घबराहट महसूस होना", **kw)
    assert right["score_cultural"] > wrong["score_cultural"] and wrong["penalty_risk"] > right["penalty_risk"]
    assert any("does not match the source item" in f for f in wrong["details"]["flags"])
