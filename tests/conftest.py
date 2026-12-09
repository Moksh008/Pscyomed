import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="indopsyche-test-")
os.environ["INDOPSYCHE_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["INDOPSYCHE_ENVIRONMENT"] = "test"
os.environ["INDOPSYCHE_SECRET_KEY"] = "test-secret-key-0123456789abcdef"
os.environ["INDOPSYCHE_LLM_PROVIDER"] = "offline"
os.environ["INDOPSYCHE_TRANSLATOR"] = "none"       # no model downloads in the default test run
os.environ["INDOPSYCHE_EMBEDDING_MODEL"] = ""
os.environ["INDOPSYCHE_RUN_JOB_WORKER"] = "false"  # tests drive jobs synchronously
os.environ.pop("INDOPSYCHE_BOOTSTRAP_ADMIN_EMAIL", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from apps.api.config import get_settings  # noqa: E402
from apps.api.database import Base, engine  # noqa: E402
from apps.api.main import app  # noqa: E402
from apps.api.services import AIServices, set_ai  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    set_ai(AIServices(get_settings()))
    with TestClient(app) as c:
        yield c
    set_ai(None)


def register(client, email, password="password123", name="Test User"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
    assert r.status_code == 201, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


@pytest.fixture()
def admin(client):
    headers, user = register(client, "admin@example.org", name="Admin")
    assert user["role"] == "ADMIN"
    return headers


@pytest.fixture()
def project(client, admin):
    r = client.post("/api/projects", headers=admin, json={"name": "Hindi GAD-7", "target_language": "Hindi",
                                                         "target_population": "Indian university students"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = client.post(f"/api/projects/{pid}/instruments/sample", headers=admin)
    assert r.status_code == 201, r.text
    return {"id": pid, "instrument": r.json()}
