from app.snapshot import build_snapshot

BASE = {"income": 100000, "expenses": 50000, "savings": 300000, "planned_investment": 10000, "horizon_years": 10}


def test_snapshot_applies_the_capacity_guardrail():
    strong = build_snapshot(100000, 50000, 300000, 10000, 10, "Aggressive")
    assert strong["capacity_category"] == "Strong"
    assert strong["decision_risk_category"] == "Aggressive"

    thin = build_snapshot(100000, 90000, 0, 5000, 10, "Aggressive")
    assert thin["capacity_category"] == "Limited"
    assert thin["decision_risk_category"] == "Conservative"
    assert thin["recommended_category"] == "Conservative Hybrid / Debt Funds"


def test_snapshot_without_a_risk_assessment_has_no_recommendation():
    snapshot = build_snapshot(100000, 50000, 300000, 10000, 10)
    assert "recommended_category" not in snapshot
    assert snapshot["monthly_savings"] == 50000


def test_preview_matches_the_saved_dashboard_and_saves_nothing(client, onboarded_headers):
    saved = client.get("/api/dashboard", headers=onboarded_headers).json()
    preview = client.post("/api/dashboard/preview", json=BASE, headers=onboarded_headers).json()
    for key in ("capacity_score", "decision_risk_category", "recommended_category", "monthly_savings"):
        assert preview[key] == saved[key]

    # Cutting savings and raising expenses changes the preview but not the stored profile.
    squeezed = client.post(
        "/api/dashboard/preview",
        json={**BASE, "expenses": 95000, "savings": 10000},
        headers=onboarded_headers,
    ).json()
    assert squeezed["capacity_category"] == "Limited"
    assert squeezed["decision_risk_category"] == "Conservative"
    assert client.get("/api/profile", headers=onboarded_headers).json()["expenses"] == 50000
    assert client.get("/api/dashboard", headers=onboarded_headers).json()["capacity_category"] == "Strong"


def test_preview_validates_input(client, onboarded_headers):
    assert client.post("/api/dashboard/preview", json={**BASE, "income": 0}, headers=onboarded_headers).status_code == 422
    assert client.post("/api/dashboard/preview", json={**BASE, "expenses": -1}, headers=onboarded_headers).status_code == 422
    assert client.post("/api/dashboard/preview", json=BASE).status_code == 401


def test_dashboard_reports_the_numbers_it_was_built_from(client, onboarded_headers):
    saved = client.get("/api/dashboard", headers=onboarded_headers).json()
    assert (saved["income"], saved["expenses"], saved["savings"]) == (100000, 50000, 300000)
    assert saved["horizon_years"] == 10
    assert (saved["risk_score"], saved["risk_max_score"]) == (40, 40)


def test_signing_up_as_admin_does_not_grant_admin(client):
    for email in ("admin@gmail.com", "admin@investright.com"):
        token = client.post("/api/auth/signup", json={"email": email, "password": "password123"}).json()
        if "access_token" in token:
            me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token['access_token']}"}).json()
            assert me["is_admin"] is False


def test_admin_is_identified_by_configuration(client, admin_headers):
    assert client.get("/api/auth/me", headers=admin_headers).json()["is_admin"] is True


def test_admin_alias_logs_in_with_the_configured_account(client):
    res = client.post("/api/auth/login", json={"email": "admin", "password": "admin-test-password"})
    assert res.status_code == 200


def test_deleting_an_account_removes_its_data(client, onboarded_headers):
    client.post("/api/feedback", json={"overall_rating": 4}, headers=onboarded_headers)
    assert client.delete("/api/auth/me", headers=onboarded_headers).status_code == 204

    # The token no longer resolves to anyone, and nothing is left to read.
    assert client.get("/api/auth/me", headers=onboarded_headers).status_code == 401
    assert client.get("/api/profile", headers=onboarded_headers).status_code == 401


def test_deleted_users_feedback_is_kept_but_anonymised(client, user_headers, admin_headers):
    client.post("/api/feedback", json={"overall_rating": 3, "suggestions": "keep-me"}, headers=user_headers)
    client.delete("/api/auth/me", headers=user_headers)
    kept = [f for f in client.get("/api/feedback", headers=admin_headers).json() if f["suggestions"] == "keep-me"]
    assert kept and kept[0]["user_email"] is None


def test_the_admin_account_cannot_be_deleted_in_app(client, admin_headers):
    assert client.delete("/api/auth/me", headers=admin_headers).status_code == 400
