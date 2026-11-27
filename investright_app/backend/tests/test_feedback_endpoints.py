PAYLOAD = {
    "overall_rating": 5,
    "voice_feature_rating": 4,
    "text_chat_rating": 5,
    "ai_advisor_rating": 5,
    "user_friendly_rating": 5,
    "document_extraction_rating": 4,
    "multilingual_rating": 5,
    "nps_score": 10,
    "most_valuable_feature": "Regional voice input",
    "suggestions": "Clear explanations of the guardrail.",
}


def test_anyone_can_submit_feedback_anonymously(client):
    res = client.post("/api/feedback", json=PAYLOAD)
    assert res.status_code == 200
    created = res.json()
    assert created["overall_rating"] == 5
    assert created["user_email"] is None
    assert created["user_name"] == "Anonymous"


def test_signed_in_feedback_is_attributed(client, user_headers):
    res = client.post("/api/feedback", json=PAYLOAD, headers=user_headers)
    assert res.status_code == 200
    assert res.json()["user_name"] == "Test User"


def test_reading_feedback_is_admin_only(client, user_headers, admin_headers):
    client.post("/api/feedback", json=PAYLOAD)

    assert client.get("/api/feedback").status_code == 401
    assert client.get("/api/feedback/summary").status_code == 401
    assert client.get("/api/feedback", headers=user_headers).status_code == 403
    assert client.get("/api/feedback/summary", headers=user_headers).status_code == 403

    summary = client.get("/api/feedback/summary", headers=admin_headers).json()
    assert summary["total_feedbacks"] >= 1
    assert summary["average_overall"] > 0
    items = client.get("/api/feedback", headers=admin_headers).json()
    assert len(items) >= 1
