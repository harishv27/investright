def test_profile_sync_and_patch(client, onboarded_headers):
    user_headers = onboarded_headers
    patch_res = client.patch("/api/profile", json={"income": 11600.0, "expenses": 2100.0}, headers=user_headers)
    assert patch_res.status_code == 200
    assert patch_res.json()["income"] == 11600.0
    assert patch_res.json()["expenses"] == 2100.0

    stored = client.get("/api/profile", headers=user_headers).json()
    assert stored["income"] == 11600.0
    assert stored["expenses"] == 2100.0


def test_patch_rejects_values_the_engine_cannot_use(client, onboarded_headers):
    assert client.patch("/api/profile", json={"income": 0}, headers=onboarded_headers).status_code == 422
    assert client.patch("/api/profile", json={"expenses": -5}, headers=onboarded_headers).status_code == 422


def test_patch_without_a_profile_does_not_invent_one(client, user_headers):
    res = client.patch("/api/profile", json={"income": 50000}, headers=user_headers)
    assert res.status_code == 404
    assert client.get("/api/profile", headers=user_headers).status_code == 404


def _extract_stub(monkeypatch, text="Net Pay 9500 Total Deductions 2100"):
    from app.routers import profile_router
    monkeypatch.setattr(profile_router, "extract_media", lambda content, media_type: text)


def test_confirming_evidence_updates_an_existing_profile(client, onboarded_headers, monkeypatch):
    _extract_stub(monkeypatch)
    upload = client.post(
        "/api/profile/extract-media",
        files={"file": ("payslip.pdf", b"%PDF-1.4", "application/pdf")},
        headers=onboarded_headers,
    ).json()
    evidence_id = upload["evidence_ids"]["net_pay"]
    res = client.post(f"/api/profile/evidence/{evidence_id}/confirm", json={"value": 9500}, headers=onboarded_headers)
    assert res.status_code == 200 and res.json()["confirmed"] is True

    profile = client.get("/api/profile", headers=onboarded_headers).json()
    assert profile["income"] == 9500
    assert profile["expenses"] == 50000  # untouched


def test_confirming_evidence_before_onboarding_creates_no_profile(client, user_headers, monkeypatch):
    _extract_stub(monkeypatch)
    upload = client.post(
        "/api/profile/extract-media",
        files={"file": ("payslip.pdf", b"%PDF-1.4", "application/pdf")},
        headers=user_headers,
    ).json()
    evidence_id = upload["evidence_ids"]["net_pay"]
    assert client.post(f"/api/profile/evidence/{evidence_id}/confirm", json={"value": 9500}, headers=user_headers).status_code == 200
    assert client.get("/api/profile", headers=user_headers).status_code == 404


def test_gross_pay_and_deductions_are_evidence_only(client, onboarded_headers, monkeypatch):
    _extract_stub(monkeypatch, "Total Earnings 98000 Total Deductions 13000 Net Pay 85000")
    upload = client.post(
        "/api/profile/extract-media",
        files={"file": ("payslip.pdf", b"%PDF-1.4", "application/pdf")},
        headers=onboarded_headers,
    ).json()
    for field, value in (("gross_earnings", 98000), ("deductions", 13000)):
        res = client.post(f"/api/profile/evidence/{upload['evidence_ids'][field]}/confirm", json={"value": value}, headers=onboarded_headers)
        assert res.status_code == 200
    profile = client.get("/api/profile", headers=onboarded_headers).json()
    assert (profile["income"], profile["expenses"]) == (100000, 50000)
