"""End-to-end API tests covering the PRD MVP user journey (§43) with the offline provider."""
import io
import json

import pandas as pd

from conftest import register


# ---------------------------------------------------------------- auth & access control
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["kb_documents"] >= 10
    assert body["llm_provider"] == "offline-template-v1"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_register_login_and_roles(client):
    h1, u1 = register(client, "first@example.org")
    h2, u2 = register(client, "second@example.org")
    assert u1["role"] == "ADMIN" and u2["role"] == "RESEARCHER"
    assert client.post("/api/auth/register", json={"email": "first@example.org", "password": "password123",
                                                   "full_name": "x"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "first@example.org", "password": "wrong-pass"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "FIRST@example.org", "password": "password123"})
    assert r.status_code == 200 and r.json()["user"]["id"] == u1["id"]
    assert client.get("/api/auth/me", headers=h2).json()["email"] == "second@example.org"
    # only admin lists users / changes roles
    assert client.get("/api/users", headers=h2).status_code == 403
    r = client.patch(f"/api/users/{u2['id']}", headers=h1, json={"role": "CLINICIAN"})
    assert r.status_code == 200 and r.json()["role"] == "CLINICIAN"
    assert client.patch(f"/api/users/{u1['id']}", headers=h1, json={"role": "LINGUIST"}).status_code == 400


def test_weak_password_and_bad_token(client):
    r = client.post("/api/auth/register", json={"email": "a@example.org", "password": "short", "full_name": "A"})
    assert r.status_code == 422
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_project_isolation_and_membership(client, admin, project):
    h_out, _ = register(client, "outsider@example.org")
    pid = project["id"]
    assert client.get(f"/api/projects/{pid}", headers=h_out).status_code == 404
    assert client.get("/api/projects", headers=h_out).json() == []
    item_id = project["instrument"]["items"][0]["id"]
    assert client.post(f"/api/items/{item_id}/adapt", headers=h_out, json={}).status_code == 404
    # owner adds member -> member gains access, but cannot delete the project
    assert client.post(f"/api/projects/{pid}/members", headers=admin, json={"email": "outsider@example.org"}).status_code == 201
    assert client.get(f"/api/projects/{pid}", headers=h_out).status_code == 200
    assert client.delete(f"/api/projects/{pid}", headers=h_out).status_code == 403
    assert len(client.get(f"/api/projects/{pid}/members", headers=h_out).json()) == 2


# ---------------------------------------------------------------- ingestion
def test_sample_instrument_extracted(project):
    inst = project["instrument"]
    assert len(inst["items"]) == 7
    assert inst["items"][0]["original_text"] == "Feeling nervous, anxious, or on edge"
    assert inst["response_options"][0] == "Not at all"


def test_upload_txt_csv_json(client, admin, project):
    pid = project["id"]
    txt = b"PHQ-9\nOver the last 2 weeks...\n1. Little interest or pleasure in doing things\n2. Feeling down, depressed, or hopeless\n"
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("phq.txt", txt, "text/plain")}, data={"name": "PHQ-2"})
    assert r.status_code == 201, r.text
    assert [i["original_text"] for i in r.json()["items"]] == ["Little interest or pleasure in doing things",
                                                               "Feeling down, depressed, or hopeless"]
    assert r.json()["construct"] == "Depression"

    csv_bytes = b"item_number,item_text,construct\n1,Trouble relaxing,Tension\n2,Feeling nervous,Anxiety\n"
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("items.csv", csv_bytes, "text/csv")})
    assert r.status_code == 201 and r.json()["items"][0]["construct"] == "Tension"

    js = json.dumps({"instrument": "Mini", "items": [{"item_text": "Trouble relaxing"}]}).encode()
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("mini.json", js, "application/json")})
    assert r.status_code == 201 and r.json()["name"] == "Mini"


def test_upload_pdf_and_docx(client, admin, project):
    import docx
    import fitz
    pid = project["id"]
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "GAD Scale\n1. Feeling nervous, anxious, or on edge\n2. Trouble relaxing\n"
                               "Not at all  Several days  More than half the days  Nearly every day")
    pdf_bytes = doc.tobytes()
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("scale.pdf", pdf_bytes, "application/pdf")})
    assert r.status_code == 201, r.text
    assert len(r.json()["items"]) == 2 and r.json()["original_filename"] == "scale.pdf"

    d = docx.Document()
    d.add_paragraph("1. Becoming easily annoyed or irritable")
    d.add_paragraph("2. Feeling afraid, as if something awful might happen")
    buf = io.BytesIO()
    d.save(buf)
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("scale.docx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 201 and len(r.json()["items"]) == 2


def test_upload_rejects_bad_files(client, admin, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("evil.exe", b"MZ...", "application/octet-stream")})
    assert r.status_code == 422
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("empty.txt", b"", "text/plain")})
    assert r.status_code == 422
    r = client.post(f"/api/projects/{pid}/instruments/upload", headers=admin,
                    files={"file": ("broken.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422


# ---------------------------------------------------------------- adaptation & review journey
def test_full_adaptation_review_journey(client, admin, project):
    pid = project["id"]
    item_id = project["instrument"]["items"][0]["id"]

    r = client.post(f"/api/items/{item_id}/adapt", headers=admin, json={"num_candidates": 3})
    assert r.status_code == 201, r.text
    run, cands = r.json()["run"], r.json()["candidates"]
    assert len(cands) == 3
    assert run["evidence"] and run["prompt"] and run["model_version"] == "offline-template-v1"
    assert sorted(c["rank"] for c in cands) == [1, 2, 3]
    for c in cands:
        assert 0 <= c["total_reward"] <= 1 and c["back_translation"] and c["score_details"]["flags"] is not None
    best = min(cands, key=lambda c: c["rank"])
    assert best["total_reward"] == max(c["total_reward"] for c in cands)

    # expert edit creates a NEW version; the original is untouched
    r = client.put(f"/api/adaptations/{best['id']}", headers=admin,
                   json={"adapted_text": "घबराहट, बेचैनी या मन अशांत रहना"})
    assert r.status_code == 201
    edited = r.json()
    assert edited["origin"] == "EXPERT" and edited["parent_id"] == best["id"] and edited["version"] == 4
    assert client.get(f"/api/adaptations/{best['id']}", headers=admin).json()["adapted_text"] == best["adapted_text"]
    history = client.get(f"/api/adaptations/{edited['id']}/history", headers=admin).json()
    assert [h["id"] for h in history] == [best["id"], edited["id"]]

    # review: request revision, then approve the edited version
    review = dict(semantic_rating=4, cultural_rating=4, linguistic_rating=3, psychometric_rating=4, overall_rating=3,
                  decision="REVISE", flags=["linguistic_concern"], comments="Slightly formal")
    r = client.post(f"/api/adaptations/{best['id']}/review", headers=admin, json=review)
    assert r.status_code == 201 and r.json()["status"] == "REVISION_REQUESTED"
    review.update(decision="ACCEPT", overall_rating=5, psychometric_rating=5, flags=[])
    r = client.post(f"/api/adaptations/{edited['id']}/review", headers=admin, json=review)
    assert r.json()["status"] == "APPROVED"

    # approving another version supersedes the previous approval
    other = next(c for c in cands if c["id"] != best["id"])
    client.post(f"/api/adaptations/{other['id']}/review", headers=admin, json=review)
    detail = client.get(f"/api/items/{item_id}", headers=admin).json()
    statuses = {c["id"]: c["status"] for c in detail["candidates"]}
    assert statuses[edited["id"]] == "SUPERSEDED" and statuses[other["id"]] == "APPROVED"

    # regenerate feeds expert feedback into the next prompt
    r = client.post(f"/api/adaptations/{best['id']}/regenerate", headers=admin, json={})
    assert r.status_code == 201 and "Slightly formal" in r.json()["run"]["prompt"]

    # project overview & stats
    proj = client.get(f"/api/projects/{pid}", headers=admin).json()
    assert proj["project"]["stats"]["approved_items"] == 1
    assert proj["project"]["status"] == "REVIEWING"
    assert "research candidates" in proj["disclaimer"]

    # audit trail has the full sequence
    actions = [a["action"] for a in client.get(f"/api/projects/{pid}/audit", headers=admin).json()]
    for a in ("create", "adapt", "create_expert_version", "review", "supersede"):
        assert a in actions


def test_review_validation_and_roles(client, admin, project):
    item_id = project["instrument"]["items"][1]["id"]
    cand = client.post(f"/api/items/{item_id}/adapt", headers=admin, json={}).json()["candidates"][0]
    bad = dict(semantic_rating=6, cultural_rating=4, linguistic_rating=4, psychometric_rating=4, overall_rating=4,
               decision="ACCEPT")
    assert client.post(f"/api/adaptations/{cand['id']}/review", headers=admin, json=bad).status_code == 422
    bad.update(semantic_rating=4, flags=["made_up_flag"])
    assert client.post(f"/api/adaptations/{cand['id']}/review", headers=admin, json=bad).status_code == 422
    # AI researchers can view but not review
    h_ai, u_ai = register(client, "ml@example.org")
    client.patch(f"/api/users/{u_ai['id']}", headers=admin, json={"role": "AI_RESEARCHER"})
    client.post(f"/api/projects/{project['id']}/members", headers=admin, json={"email": "ml@example.org"})
    bad.pop("flags")
    assert client.post(f"/api/adaptations/{cand['id']}/review", headers=h_ai, json=bad).status_code == 403
    assert client.get(f"/api/adaptations/{cand['id']}/scores", headers=h_ai).status_code == 200


def test_unknown_item_offline_requires_expert(client, admin, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/instruments", headers=admin,
                    json={"name": "Custom", "items": [{"item_number": 1, "original_text": "I enjoy social gatherings"}]})
    item_id = r.json()["items"][0]["id"]
    r = client.post(f"/api/items/{item_id}/adapt", headers=admin, json={})
    assert r.status_code == 422 and r.json()["code"] == "provider_unsupported"
    r = client.post(f"/api/items/{item_id}/candidates", headers=admin,
                    json={"adapted_text": "मुझे सामाजिक मेलजोल में आनंद आता है",
                          "back_translation": "I enjoy social get-togethers"})
    assert r.status_code == 201 and r.json()["origin"] == "EXPERT" and r.json()["total_reward"] > 0


def test_translate_options_and_quick_adapt(client, admin, project):
    inst_id = project["instrument"]["id"]
    r = client.post(f"/api/instruments/{inst_id}/translate-options", headers=admin)
    assert r.status_code == 200
    assert r.json()["translated_response_options"] == ["बिल्कुल नहीं", "कुछ दिन", "आधे से ज़्यादा दिन", "लगभग हर दिन"]
    r = client.post("/api/quick-adapt", headers=admin,
                    json={"raw_text": "1. Trouble relaxing\n2. Something with no template at all"})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items[0]["adapted_text"] and items[0]["scores"]["total_reward"] > 0
    assert items[1]["adapted_text"] is None and "offline generator" in items[1]["error"]


# ---------------------------------------------------------------- knowledge base
def test_knowledge_search_and_contribution(client, admin):
    r = client.get("/api/knowledge/search", params={"q": "nervous on edge ghabrahat", "language": "Hindi"},
                   headers=admin)
    assert r.status_code == 200 and r.json()[0]["id"] == "LEX_HI_ANXIETY"
    doc = {"title": "Local lexicon note", "content": "In this district 'jee ghabrana' is used for anxious unease.",
           "source": "Field notes 2025", "source_type": "lexicon", "language": "Hindi", "keywords": ["jee ghabrana"]}
    r = client.post("/api/knowledge/documents", headers=admin, json=doc)
    assert r.status_code == 201
    hits = client.get("/api/knowledge/search", params={"q": "jee ghabrana"}, headers=admin).json()
    assert hits[0]["id"] == r.json()["id"]
    assert client.delete(f"/api/knowledge/documents/{r.json()['id'].split('_')[1]}", headers=admin).status_code == 204


# ---------------------------------------------------------------- psychometrics & exports
def _review_all(client, headers, project, decision="ACCEPT", rating=5):
    for it in project["instrument"]["items"][:3]:
        cands = client.get(f"/api/items/{it['id']}", headers=headers).json()["candidates"]
        if not cands:
            cands = client.post(f"/api/items/{it['id']}/adapt", headers=headers, json={}).json()["candidates"]
        client.post(f"/api/adaptations/{cands[0]['id']}/review", headers=headers,
                    json=dict(semantic_rating=rating, cultural_rating=rating, linguistic_rating=rating,
                              psychometric_rating=rating, overall_rating=rating, decision=decision))
        if len(cands) > 1:
            client.post(f"/api/adaptations/{cands[1]['id']}/review", headers=headers,
                        json=dict(semantic_rating=2, cultural_rating=2, linguistic_rating=2, psychometric_rating=2,
                                  overall_rating=2, decision="REJECT"))


def test_psychometrics_upload_analyze_and_pii_stripping(client, admin, project):
    pid = project["id"]
    from packages.psychometrics.engine import synthetic_pilot
    df = synthetic_pilot(n=80, k=7)
    df.insert(0, "participant_name", [f"P{i}" for i in range(80)])
    df.insert(1, "email", [f"p{i}@x.org" for i in range(80)])
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    r = client.post("/api/psychometrics/upload", headers=admin, data={"project_id": str(pid)},
                    files={"file": ("pilot.csv", buf.getvalue().encode(), "text/csv")})
    assert r.status_code == 201, r.text
    ds = r.json()
    assert set(ds["dropped_columns"]) == {"participant_name", "email"} and len(ds["columns"]) == 7
    assert ds["n_respondents"] == 80

    r = client.post("/api/psychometrics/analyze", headers=admin, json={"dataset_id": ds["id"]})
    assert r.status_code == 201, r.text
    res = r.json()["results"]
    assert 0.7 < res["reliability"]["cronbach_alpha"] < 1.0
    assert res["reliability"]["mcdonald_omega"] is not None and len(res["items"]) == 7
    assert client.get(f"/api/psychometrics/{r.json()['id']}/report", headers=admin).status_code == 200
    assert client.get(f"/api/projects/{pid}/psychometrics", headers=admin).json()["latest_report"]["id"] == r.json()["id"]

    # data deletion
    assert client.delete(f"/api/psychometrics/datasets/{ds['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/projects/{pid}/datasets", headers=admin).json() == []


def test_psychometrics_rejects_tiny_dataset(client, admin, project):
    csv_bytes = b"a,b\n1,2\n2,3\n"
    ds = client.post("/api/psychometrics/upload", headers=admin, data={"project_id": str(project["id"])},
                     files={"file": ("tiny.csv", csv_bytes, "text/csv")}).json()
    r = client.post("/api/psychometrics/analyze", headers=admin, json={"dataset_id": ds["id"]})
    assert r.status_code == 422


def test_validity_and_agreement(client, admin, project):
    h2, u2 = register(client, "clin@example.org")
    client.patch(f"/api/users/{u2['id']}", headers=admin, json={"role": "CLINICIAN"})
    client.post(f"/api/projects/{project['id']}/members", headers=admin, json={"email": "clin@example.org"})
    _review_all(client, admin, project)
    _review_all(client, h2, project)
    v = client.get(f"/api/projects/{project['id']}/validity", headers=admin).json()
    assert v["content_validity"]["s_cvi_ave"] == 1.0
    assert v["decision_agreement"]["method"] == "cohen" and v["decision_agreement"]["kappa"] == 1.0


def test_report_exports_and_preferences(client, admin, project):
    _review_all(client, admin, project)
    pid = project["id"]
    r = client.get(f"/api/projects/{pid}/report", headers=admin)
    assert r.status_code == 200
    rep = r.json()
    assert rep["instruments"][0]["items"][0]["final_adaptation"]["status"] == "APPROVED"
    assert "disclaimer" in rep

    r = client.get(f"/api/projects/{pid}/report", params={"format": "csv"}, headers=admin)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    rows = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")))
    assert len(rows) == 7 and rows.loc[0, "status"] == "APPROVED"

    r = client.get(f"/api/projects/{pid}/report", params={"format": "markdown"}, headers=admin)
    assert r.text.startswith("# Adaptation Report") and "research candidates" in r.text

    r = client.get(f"/api/projects/{pid}/preferences", headers=admin)
    pairs = [json.loads(line) for line in r.text.splitlines() if line]
    assert pairs and all(p["chosen_rating"] > p["rejected_rating"] for p in pairs)
    assert {"prompt", "chosen", "rejected"} <= set(pairs[0])


def test_experiment_summary(client, admin, project):
    _review_all(client, admin, project)
    s = client.get("/api/experiments/summary", headers=admin).json()
    assert s["total_reviews"] >= 3
    assert s["models"][0]["model_version"] == "offline-template-v1"
    assert "overall" in s["calibration"]


def test_delete_project_cascades(client, admin, project):
    pid = project["id"]
    item_id = project["instrument"]["items"][0]["id"]
    client.post(f"/api/items/{item_id}/adapt", headers=admin, json={})
    assert client.delete(f"/api/projects/{pid}", headers=admin).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=admin).status_code == 404
    assert client.get(f"/api/items/{item_id}", headers=admin).status_code == 404


def test_knowledge_base_syncs_across_workers(client, admin):
    """A document added via one worker process must be visible to another worker's in-memory index."""
    from apps.api.config import get_settings
    from apps.api.database import SessionLocal
    from apps.api.services import AIServices
    other_worker = AIServices(get_settings())
    with SessionLocal() as db:
        other_worker.sync_knowledge(db)
    doc = {"title": "Worker sync note", "content": "The phrase 'dil baith jana' describes sinking dread in some regions.",
           "source": "Field notes", "language": "Hindi", "keywords": ["dil baith jana"]}
    assert client.post("/api/knowledge/documents", headers=admin, json=doc).status_code == 201
    assert not other_worker.kb.search("dil baith jana")
    with SessionLocal() as db:
        other_worker.sync_knowledge(db)
    assert other_worker.kb.search("dil baith jana")[0]["title"] == "Worker sync note"


def test_timestamps_are_utc_aware_and_audit_has_names(client, admin, project):
    created = client.get(f"/api/projects/{project['id']}", headers=admin).json()["project"]["created_at"]
    assert created.endswith("Z") or created.endswith("+00:00")
    entry = client.get(f"/api/projects/{project['id']}/audit", headers=admin).json()[0]
    assert entry["user_name"] == "Admin"
