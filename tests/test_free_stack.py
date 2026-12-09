"""Tests for the free/local AI stack, background jobs, EFA, training exports and single-container serving.

Model-dependent components are exercised with fakes so the suite runs offline; see test_models_integration.py
for optional tests against real downloaded models / a running Ollama.
"""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from conftest import register
from packages.agents.orchestrator import AgentOrchestrator
from packages.llm.base import AdaptationRequest, ProviderError, ProviderUnsupported
from packages.llm.local_providers import AutoProvider, OllamaProvider
from packages.llm.offline import OfflineProvider
from packages.llm.structured import extract_json
from packages.llm.translator import Translator
from packages.psychometrics import efa as E
from packages.rag.knowledge_base import CulturalKnowledgeBase
from packages.rewards.evaluator import MultiDimensionalRewardEngine


# ---------------------------------------------------------------- fakes
class FakeHTTP:
    """Minimal stand-in for httpx.Client that replays queued responses."""

    def __init__(self, responses=(), tags=("gemma3:4b",), fail=False):
        self.responses = list(responses)
        self.calls = []
        self.tags = tags
        self.fail = fail

    def post(self, url, json=None):
        if self.fail:
            import httpx
            raise httpx.ConnectError("refused")
        self.calls.append((url, json))
        status, content = self.responses.pop(0)
        return SimpleNamespace(status_code=status, text=str(content),
                               json=lambda: {"message": {"role": "assistant", "content": content}})

    def get(self, url, timeout=None):
        self.last_get_timeout = timeout
        if self.fail:
            import httpx
            raise httpx.ConnectError("refused")
        return SimpleNamespace(json=lambda: {"models": [{"name": t, "model": t} for t in self.tags]})


class FakeTranslator(Translator):
    """en->hi returns a fixed literal draft; hi->en returns a fixed back-translation per known text."""
    name = "fake-mt"

    def __init__(self, back=None):
        self.back = back or {}

    def supports(self, src, tgt):
        return {src.lower(), tgt.lower()} == {"english", "hindi"}

    def translate(self, texts, src, tgt):
        if tgt.lower() == "hindi":
            return ["किनारे पर घबराया हुआ महसूस करना" for _ in texts]
        return [self.back.get(t, "Feeling nervous at the edge") for t in texts]


class FakeEmbedder:
    available = True

    def __init__(self, table):
        self.table = table

    def similarity(self, a, b):
        return self.table.get(b, 0.1)

    def encode(self, texts):
        # crude bag-of-concepts vectors so cross-lingual pairs can be matched in retrieval tests
        vocab = ["anx", "sleep", "irrit"]
        vecs = []
        for t in texts:
            low = t.lower()
            v = np.array([("anx" in low or "घबराहट" in t or "nervous" in low) * 1.0, ("sleep" in low or "नींद" in t) * 1.0,
                          ("irrit" in low or "चिड़" in t) * 1.0]) + 0.01
            vecs.append(v / np.linalg.norm(v))
        return np.array(vecs)


GEN_JSON = json.dumps({"candidates": [
    {"adapted_text": "घबराहट या बेचैनी महसूस करना", "back_translation": "Feeling nervous or restless",
     "cultural_rationale": "Common idioms [LEX_HI_ANXIETY]", "risks": [], "evidence_ids": ["LEX_HI_ANXIETY", "MADE_UP"],
     "confidence": 8},
    {"adapted_text": "घबराहट या बेचैनी महसूस करना", "back_translation": "duplicate", "cultural_rationale": "",
     "risks": [], "evidence_ids": [], "confidence": 0.5}]}, ensure_ascii=False)
CRITIC_JSON = json.dumps({"judgements": [{"index": 0, "semantic": 0.9, "cultural": 0.8, "linguistic": 0.9,
                                          "psychometric": 0.85, "drift_risk": 0.05, "issues": [], "verdict": "good"}]})


# ---------------------------------------------------------------- Ollama provider
def test_ollama_provider_request_shape_and_parsing():
    http = FakeHTTP([(200, GEN_JSON), (200, CRITIC_JSON)])
    p = OllamaProvider(client=http)
    kb = CulturalKnowledgeBase()
    req = AdaptationRequest("Feeling nervous, anxious, or on edge", "Anxiety", num_candidates=3)
    ev = kb.search(req.source_text, "Hindi")
    res = p.generate_candidates(req, ev)
    url, payload = http.calls[0]
    assert url.endswith("/api/chat") and payload["model"] == "gemma3:4b" and payload["stream"] is False
    assert payload["format"]["required"] == ["candidates"] and payload["think"] is False
    assert len(res.candidates) == 1  # duplicate removed
    c = res.candidates[0]
    assert c.evidence_ids == ["LEX_HI_ANXIETY"] and any("MADE_UP" in r for r in c.risks)
    assert c.confidence == 0.8  # 0-10 scale normalised
    assert res.model_version == "ollama:gemma3:4b"
    j = p.critique(req, res.candidates, ev)
    assert j[0].verdict == "good" and j[0].semantic == 0.9


def test_ollama_retries_bad_json_then_errors_clearly():
    http = FakeHTTP([(200, "not json at all"), (200, GEN_JSON)])
    res = OllamaProvider(client=http).generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert res.candidates and len(http.calls) == 2
    with pytest.raises(ProviderError, match="ollama pull"):
        OllamaProvider(client=FakeHTTP([(404, "model not found")] * 3)).generate_candidates(
            AdaptationRequest("x", "y"), [])
    with pytest.raises(ProviderError, match="ollama serve"):
        OllamaProvider(client=FakeHTTP(fail=True)).generate_candidates(AdaptationRequest("x", "y"), [])


def test_critic_failure_is_non_fatal():
    p = OllamaProvider(client=FakeHTTP([(500, "boom")]))
    assert p.critique(AdaptationRequest("x", "y"), [], []) is None


def test_extract_json_tolerates_noise():
    assert extract_json('<think>hmm</think>```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! Here it is: {"a": {"b": 2}} hope this helps') == {"a": {"b": 2}}
    with pytest.raises(ProviderError):
        extract_json("no braces here")


def test_auto_provider_falls_back_and_recovers():
    down = OllamaProvider(client=FakeHTTP(fail=True))
    auto = AutoProvider(down, OfflineProvider(), recheck_seconds=0)
    assert auto.model_version == "offline-template-v1"
    res = auto.generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert "आराम" in res.candidates[0].adapted_text
    up = OllamaProvider(client=FakeHTTP([(200, GEN_JSON)]))
    auto.ollama = up
    assert auto.model_version == "ollama:gemma3:4b"
    missing_model = OllamaProvider(client=FakeHTTP(tags=("llama3:latest",)))
    assert AutoProvider(missing_model, OfflineProvider(), 0).model_version == "offline-template-v1"


# ---------------------------------------------------------------- orchestrator with MT
def _orch(provider=None, translator=None, embedder=None):
    return AgentOrchestrator(CulturalKnowledgeBase(), provider or OfflineProvider(),
                             MultiDimensionalRewardEngine(embedder=embedder), translator or FakeTranslator())


def test_mt_baseline_and_independent_back_translation():
    o = _orch()
    res = o.run(AdaptationRequest("Feeling nervous, anxious, or on edge", "Anxiety", num_candidates=2))
    origins = [sc.candidate.origin for sc in res.candidates]
    assert origins.count("MT") == 1 and origins.count("AI") == 2
    assert all(sc.candidate.independent_back_translation for sc in res.candidates)
    mt = next(sc for sc in res.candidates if sc.candidate.origin == "MT")
    assert mt.candidate.back_translation == "Feeling nervous at the edge"
    assert res.translator == "fake-mt"
    # the literal MT baseline should not outrank the evidence-grounded adaptations
    assert mt.rank == 3


def test_unknown_item_offline_falls_back_to_mt_draft():
    res = _orch().run(AdaptationRequest("I enjoy social gatherings", "Extraversion"))
    assert len(res.candidates) == 1 and res.candidates[0].candidate.origin == "MT"
    assert any("expert adaptation required" in r for r in res.candidates[0].candidate.risks)
    assert res.notes and "offline generator" in res.notes[0]
    with pytest.raises(ProviderUnsupported):
        _orch(translator=Translator()).run(AdaptationRequest("I enjoy social gatherings", "Extraversion"))


def test_reward_prefers_independent_back_translation_and_flags_disagreement():
    engine = MultiDimensionalRewardEngine()
    kw = dict(source_text="Feeling nervous, anxious, or on edge", construct="Generalized Anxiety",
              adapted_text="पैसों की चिंता", back_translation="Feeling nervous, anxious, or on edge",
              cultural_rationale="", evidence=[], evidence_ids=[])
    trusting = engine.evaluate_candidate(**kw)
    independent = engine.evaluate_candidate(**kw, independent_back_translation="Thinking about money")
    assert independent["score_semantic"] < trusting["score_semantic"]
    assert independent["penalty_risk"] > trusting["penalty_risk"]  # financial drift found in the MT back-translation
    assert any("more favourable than the independent" in f for f in independent["details"]["flags"])
    assert any("self-reported back-translation" in f for f in trusting["details"]["flags"])


def test_embedding_similarity_drives_semantic_score():
    emb = FakeEmbedder({"घबराहट या बेचैनी महसूस करना": 0.80, "पैसों की वजह से परेशान रहना": 0.40})
    engine = MultiDimensionalRewardEngine(embedder=emb)
    base = dict(source_text="Feeling nervous, anxious, or on edge", construct="Anxiety", back_translation="",
                independent_back_translation="Feeling nervous or restless")
    good = engine.evaluate_candidate(adapted_text="घबराहट या बेचैनी महसूस करना", **base)
    drift = engine.evaluate_candidate(adapted_text="पैसों की वजह से परेशान रहना", **base)
    assert good["details"]["signals"]["embedding_similarity"] == 1.0
    assert drift["score_semantic"] < good["score_semantic"]
    assert any("cross-lingual similarity" in f for f in drift["details"]["flags"])


def test_hybrid_retrieval_finds_cross_lingual_matches():
    kb = CulturalKnowledgeBase(embedder=FakeEmbedder({}))
    hits = kb.search("नींद", target_language="Hindi", top_k=3)  # Hindi query, no shared tokens with English docs
    assert hits and any("sleep" in (h["content"] + h["title"]).lower() for h in hits)
    assert CulturalKnowledgeBase().search("नींद", target_language="Hindi", top_k=3)[0]["id"] == "LEX_HI_SOMATIC"


# ---------------------------------------------------------------- API: MT, options fallback, jobs, training
@pytest.fixture()
def mt_client(client):
    from apps.api.services import get_ai
    ai = get_ai()
    ai.translator = FakeTranslator()
    ai.orchestrator.translator = ai.translator
    return client


def test_api_adapt_stores_mt_baseline_and_independent_bt(mt_client, admin, project):
    item_id = project["instrument"]["items"][0]["id"]
    r = mt_client.post(f"/api/items/{item_id}/adapt", headers=admin, json={"num_candidates": 2})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["run"]["translator"] == "fake-mt"
    assert {c["origin"] for c in body["candidates"]} == {"AI", "MT"}
    assert all(c["independent_back_translation"] for c in body["candidates"])
    # expert versions are back-translated independently too
    cid = body["candidates"][0]["id"]
    r = mt_client.put(f"/api/adaptations/{cid}", headers=admin, json={"adapted_text": "मन बेचैन रहना"})
    assert r.json()["independent_back_translation"] == "Feeling nervous at the edge"


def test_unknown_item_returns_mt_draft_when_translator_available(mt_client, admin, project):
    pid = project["id"]
    r = mt_client.post(f"/api/projects/{pid}/instruments", headers=admin,
                       json={"name": "Custom", "items": [{"item_number": 1, "original_text": "I enjoy parties"}]})
    item_id = r.json()["items"][0]["id"]
    r = mt_client.post(f"/api/items/{item_id}/adapt", headers=admin, json={})
    assert r.status_code == 201 and r.json()["candidates"][0]["origin"] == "MT"
    assert "offline generator" in r.json()["run"]["critic_summary"]


def test_translate_options_falls_back_to_mt(mt_client, admin, project):
    pid = project["id"]
    # a scale the offline map does not know -> provider raises, MT fallback translates
    r = mt_client.post(f"/api/projects/{pid}/instruments", headers=admin,
                       json={"name": "X", "items": [{"item_number": 1, "original_text": "Trouble relaxing"}],
                             "response_options": ["Rarely (0)", "Usually (1)"]})
    inst_id = r.json()["id"]
    from apps.api.services import get_ai
    get_ai().provider = OllamaProvider(client=FakeHTTP(fail=True))  # LLM down
    r = mt_client.post(f"/api/instruments/{inst_id}/translate-options", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["translated_response_options"][1].endswith("(1)")


def test_background_job_adapts_whole_instrument(client, admin, project):
    from apps.api.jobs import run_pending_once
    inst_id = project["instrument"]["id"]
    r = client.post(f"/api/instruments/{inst_id}/adapt-all", headers=admin, json={})
    assert r.status_code == 202 and r.json()["status"] == "QUEUED" and r.json()["total"] == 7
    job_id = r.json()["id"]
    assert client.post(f"/api/instruments/{inst_id}/adapt-all", headers=admin, json={}).status_code == 409
    assert run_pending_once() is True
    job = client.get(f"/api/jobs/{job_id}", headers=admin).json()
    assert job["status"] == "COMPLETED" and job["done"] == 7 and job["progress"] == 1.0 and job["finished_at"]
    proj = client.get(f"/api/projects/{project['id']}", headers=admin).json()
    assert all(it["candidate_count"] > 0 for it in proj["instruments"][0]["items"])
    # second run skips already-adapted items unless forced
    job2 = client.post(f"/api/instruments/{inst_id}/adapt-all", headers=admin, json={}).json()
    run_pending_once()
    assert client.get(f"/api/jobs/{job2['id']}", headers=admin).json()["skipped"] == 7
    assert run_pending_once() is False
    assert len(client.get(f"/api/projects/{project['id']}/jobs", headers=admin).json()) == 2


def test_job_records_item_failures_and_can_be_cancelled(client, admin, project):
    from apps.api.jobs import run_pending_once
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/instruments", headers=admin, json={"name": "Mixed", "items": [
        {"item_number": 1, "original_text": "Trouble relaxing"},
        {"item_number": 2, "original_text": "I like long walks on the beach"}]})
    inst_id = r.json()["id"]
    job = client.post(f"/api/instruments/{inst_id}/adapt-all", headers=admin, json={}).json()
    run_pending_once()
    job = client.get(f"/api/jobs/{job['id']}", headers=admin).json()
    assert job["status"] == "COMPLETED" and job["done"] == 1 and job["failed"] == 1
    assert job["errors"][0]["item_number"] == 2
    job = client.post(f"/api/instruments/{inst_id}/adapt-all", headers=admin, json={"force": True}).json()
    assert client.post(f"/api/jobs/{job['id']}/cancel", headers=admin).json()["status"] == "CANCELLED"
    assert run_pending_once() is False
    h_out, _ = register(client, "outsider2@example.org")
    assert client.get(f"/api/jobs/{job['id']}", headers=h_out).status_code == 404


def test_stale_running_job_is_requeued(client, admin, project):
    import datetime as dt
    from apps.api import models
    from apps.api.database import SessionLocal
    from apps.api.jobs import requeue_stale
    job = client.post(f"/api/instruments/{project['instrument']['id']}/adapt-all", headers=admin, json={}).json()
    with SessionLocal() as db:
        j = db.get(models.Job, job["id"])
        j.status, j.heartbeat_at = "RUNNING", models.utcnow() - dt.timedelta(hours=1)
        db.commit()
    assert requeue_stale() == 1
    assert client.get(f"/api/jobs/{job['id']}", headers=admin).json()["status"] == "QUEUED"


def test_training_data_exports(client, admin, project):
    items = project["instrument"]["items"]
    for it in items[:2]:
        cands = client.post(f"/api/items/{it['id']}/adapt", headers=admin, json={}).json()["candidates"]
        review = dict(semantic_rating=5, cultural_rating=5, linguistic_rating=5, psychometric_rating=5,
                      overall_rating=5, decision="ACCEPT")
        client.post(f"/api/adaptations/{cands[0]['id']}/review", headers=admin, json=review)
        review.update(overall_rating=2, decision="REJECT")
        client.post(f"/api/adaptations/{cands[1]['id']}/review", headers=admin, json=review)
    r = client.get(f"/api/projects/{project['id']}/training-data", params={"kind": "sft"}, headers=admin)
    sft = [json.loads(line) for line in r.text.splitlines()]
    assert len(sft) == 2 and r.headers["X-Record-Count"] == "2"
    roles = [m["role"] for m in sft[0]["messages"]]
    assert roles == ["system", "user", "assistant"]
    assert json.loads(sft[0]["messages"][2]["content"])["candidates"][0]["adapted_text"]
    assert "JSON schema" in sft[0]["messages"][1]["content"]  # same format as inference
    dpo = [json.loads(line) for line in client.get(f"/api/projects/{project['id']}/training-data",
                                                   params={"kind": "dpo"}, headers=admin).text.splitlines()]
    assert dpo and all(d["chosen_rating"] > d["rejected_rating"] for d in dpo)
    assert dpo[0]["prompt"][0]["role"] == "system" and dpo[0]["chosen"][0]["role"] == "assistant"


# ---------------------------------------------------------------- EFA
def _two_factor(n=500, seed=1):
    rng = np.random.default_rng(seed)
    f1, f2 = rng.normal(size=n), rng.normal(size=n)
    return pd.DataFrame({**{f"a{i}": 0.75 * f1 + rng.normal(scale=.6, size=n) for i in range(4)},
                         **{f"b{i}": 0.7 * f2 + rng.normal(scale=.65, size=n) for i in range(4)}})


def test_efa_recovers_two_factor_structure():
    df = _two_factor()
    r = E.efa(df)
    assert r["parallel_analysis"]["suggested_factors"] == 2 and r["n_factors"] == 2
    primaries = [i["primary_factor"] for i in r["items"]]
    assert len(set(primaries[:4])) == 1 and len(set(primaries[4:])) == 1 and primaries[0] != primaries[4]
    assert all(abs(max(i["loadings"], key=abs)) > 0.6 for i in r["items"])
    assert r["bartlett"]["p_value"] < 1e-10 and r["kmo"]["overall"] > 0.7
    assert r["factor_correlations"] is not None and abs(r["factor_correlations"][0][1]) < 0.2


def test_efa_matches_factor_analyzer_reference():
    fa = pytest.importorskip("factor_analyzer")
    df = _two_factor(600)
    _, kmo_ref = fa.calculate_kmo(df)
    chi_ref, _ = fa.calculate_bartlett_sphericity(df)
    assert E.kmo(df)["overall"] == pytest.approx(kmo_ref, abs=1e-3)
    assert E.bartlett_sphericity(df)["chi_square"] == pytest.approx(chi_ref, abs=0.01)


def test_efa_guards_small_samples():
    with pytest.raises(Exception):
        E.efa(_two_factor(n=20))


def test_api_analysis_includes_efa(client, admin, project):
    ds = client.post(f"/api/projects/{project['id']}/datasets/synthetic", headers=admin).json()
    res = client.post("/api/psychometrics/analyze", headers=admin,
                      json={"dataset_id": ds["id"], "rotation": "varimax"}).json()["results"]
    assert res["efa"]["n_factors"] >= 1 and res["efa"]["kmo"]["overall"] > 0.5
    assert len(res["efa"]["items"]) == 7


# ---------------------------------------------------------------- single-container SPA serving
def test_spa_served_from_api(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.main import _mount_spa
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    app = FastAPI()
    _mount_spa(app, str(tmp_path))
    c = TestClient(app)
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/projects/3/workspace").text == "<html>app</html>"  # client-side route
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/favicon.svg").text == "<svg/>"
    assert c.get("/api/nope").status_code == 404
    assert "app" in c.get("/..%2F..%2Fetc%2Fpasswd").text  # traversal falls back to index, never escapes root


def test_health_reports_components(client):
    h = client.get("/api/health").json()
    assert h["llm_provider"] == "offline-template-v1" and h["translator"] == "none" and h["embeddings"] is None


def test_extract_json_tolerates_raw_control_chars_and_kb_scores_are_plain_floats():
    assert extract_json('{"a": "line one\nline two\tTab"}')["a"].startswith("line one")
    hits = CulturalKnowledgeBase(embedder=FakeEmbedder({})).search("nervous anxiety", "Hindi")
    assert all(type(h["score"]) is float and type(h["relevance"]) is float for h in hits)
    json.dumps(hits)  # must be JSON-serialisable (stored in AdaptationRun.evidence)


def test_efa_reports_capped_factor_count():
    r = E.efa(_two_factor(), n_factors=12)
    assert r["n_factors"] == 7 and r["requested_factors"] == 12 and "capped" in r["notes"][0]


def test_ollama_health_probe_uses_short_timeout():
    http = FakeHTTP()
    assert OllamaProvider(client=http).health()["model_available"] is True
    assert http.last_get_timeout is not None and http.last_get_timeout <= 5


def test_candidate_text_is_unquoted():
    from packages.llm.structured import clean_text
    assert clean_text("‘मन अशांत होना’") == "मन अशांत होना"
    assert clean_text('"“घबराहट”"') == "घबराहट"
    assert clean_text("  plain  ") == "plain"
    assert clean_text("it's fine") == "it's fine"  # inner apostrophes untouched


def test_truncated_model_output_is_salvaged():
    truncated = ('{"candidates": [{"adapted_text": "आराम न कर पाना", "back_translation": "Not able to relax", '
                 '"cultural_rationale": "x {braces} \\"quoted\\"", "risks": [], "evidence_ids": [], "confidence": 0.8}, '
                 '{"adapted_text": "सुकून न मिलना", "back_translation": "No peace", "cultural_rationale": "y", '
                 '"risks": [], "evidence_ids": [], "confidence": 0.7}, {"adapted_text": "रिलै')
    data = extract_json(truncated + "\n" * 50)
    assert [c["adapted_text"] for c in data["candidates"]] == ["आराम न कर पाना", "सुकून न मिलना"]
    http = FakeHTTP([(200, truncated)])
    res = OllamaProvider(client=http).generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert len(res.candidates) == 2
    assert http.calls[0][1]["options"]["num_predict"] == 1500


def test_partly_malformed_array_keeps_valid_elements():
    text = ('{"candidates": [{"adapted_text": "ठीक", "back_translation": "ok", "cultural_rationale": "", "risks": [], '
            '"evidence_ids": [], "confidence": 0.5}, {"adapted_text": "टूटा" "missing colon"}]}')
    assert [c["adapted_text"] for c in extract_json(text)["candidates"]] == ["ठीक"]


def test_generation_survives_degenerate_outputs():
    looping = ('{"candidates": [{"adapted_text": "आराम न कर पाना", "back_translation": "Not able to relax", '
               '"cultural_rationale": "x", "risks": [], "evidence_ids": [], "confidence": 0.95 0.95 0.95 0.95')
    broken = '{"candidates": [{"adapted_text": "सुकून न मिलना", "back_translation": "No peace”, "risks": ["a”'
    leaked = json.dumps({"candidates": [{"adapted_text": "बेचैनी महसूस होना | कुछ दिन | हर दिन",
                                         "back_translation": "Feeling restless", "cultural_rationale": "",
                                         "risks": [], "evidence_ids": []}]}, ensure_ascii=False)
    http = FakeHTTP([(200, looping), (200, broken), (200, leaked)])
    p = OllamaProvider(client=http)
    res = p.generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert res.candidates[0].adapted_text == "आराम न कर पाना"  # field extraction rescued the looping output
    res2 = p.generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert res2.candidates[0].adapted_text == "सुकून न मिलना"
    res3 = p.generate_candidates(AdaptationRequest("Feeling nervous", "Anxiety"), [])
    assert res3.candidates[0].adapted_text == "बेचैनी महसूस होना"
    assert any("Response options were removed" in r for r in res3.candidates[0].risks)
    assert "confidence" not in http.calls[0][1]["format"]["properties"]["candidates"]["items"]["required"]


def test_third_attempt_uses_lite_schema():
    http = FakeHTTP([(200, "garbage"), (200, "garbage"), (200, GEN_JSON)])
    OllamaProvider(client=http).generate_candidates(AdaptationRequest("Trouble relaxing", "Tension"), [])
    assert len(http.calls) == 3
    assert set(http.calls[2][1]["format"]["properties"]["candidates"]["items"]["properties"]) == {
        "adapted_text", "back_translation", "cultural_rationale"}


def test_hallucinated_mt_back_translation_is_rejected():
    class HallucinatingMT(FakeTranslator):
        def translate(self, texts, src, tgt):
            if tgt.lower() == "hindi":
                return ["आराम न कर पाना" for _ in texts]
            return ["For example when I was a child I always felt that I was a failure in everything I did and "
                    "nobody around me could ever understand how I felt" for _ in texts]
    o = _orch(translator=HallucinatingMT())
    res = o.run(AdaptationRequest("Trouble relaxing", "Tension", num_candidates=1))
    for sc in res.candidates:
        assert sc.candidate.independent_back_translation is None
        assert any("rejected as unreliable" in r for r in sc.candidate.risks)
