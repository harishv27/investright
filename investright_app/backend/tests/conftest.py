"""Shared test setup.

Each run gets its own SQLite file and a known admin account, so the suite
never touches a developer's real database.
"""
import os
import sys
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="investright-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["ADMIN_EMAIL"] = "admin@test.invalid"
os.environ["ADMIN_PASSWORD"] = "admin-test-password"
os.environ["GROQ_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def _auth(client, email, password):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    return _auth(client, "admin@test.invalid", "admin-test-password")


@pytest.fixture
def user_headers(client):
    """A fresh, empty account."""
    email = f"user_{uuid.uuid4().hex[:10]}@example.com"
    res = client.post("/api/auth/signup", json={"email": email, "password": "password123", "full_name": "Test User"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
def onboarded_headers(client, user_headers):
    """An account with a saved profile and a risk assessment (willingness: Aggressive)."""
    profile = {
        "income": 100000, "expenses": 50000, "savings": 300000,
        "planned_investment": 10000, "goal": "Long-term wealth", "horizon_years": 10,
    }
    assert client.post("/api/profile", json=profile, headers=user_headers).status_code == 200
    assert client.post("/api/risk-assessment", json={"responses": [5] * 8}, headers=user_headers).status_code == 200
    return user_headers
