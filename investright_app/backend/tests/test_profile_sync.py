def test_profile_sync_and_patch(client, user_headers):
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
