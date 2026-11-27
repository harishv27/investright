import io
import zipfile

import pytest


def test_evaluation_endpoints_require_admin(client, user_headers):
    for method, path in [
        ("get", "/api/evaluation/benchmark-5-users"),
        ("get", "/api/evaluation/paper-latex"),
        ("get", "/api/evaluation/export-zip"),
        ("post", "/api/evaluation/re-evaluate"),
    ]:
        assert getattr(client, method)(path).status_code == 401
        assert getattr(client, method)(path, headers=user_headers).status_code == 403


def test_get_benchmark_5_users(client, admin_headers):
    res = client.get("/api/evaluation/benchmark-5-users", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["n_users"] == 5
    assert "mean_latency_sec" in data
    assert "p50_latency_sec" in data
    assert len(data["users"]) == 5


def test_re_evaluate_needs_a_live_advisor(client, admin_headers):
    """The benchmark must not invent numbers when there is no model to call."""
    before = client.get("/api/evaluation/benchmark-5-users", headers=admin_headers).json()
    res = client.post("/api/evaluation/re-evaluate", headers=admin_headers)
    assert res.status_code == 503
    assert "GROQ_API_KEY" in res.json()["detail"]
    assert client.get("/api/evaluation/benchmark-5-users", headers=admin_headers).json() == before


def test_latency_stats():
    from app.routers.evaluation_router import _latency_stats

    stats = _latency_stats([2.0, 1.0, 3.0])
    assert stats["mean_latency_sec"] == 2.0
    assert stats["p50_latency_sec"] == 2.0
    assert stats["min_latency_sec"] == 1.0
    assert stats["max_latency_sec"] == 3.0


def test_paper_latex(client, admin_headers):
    res = client.get("/api/evaluation/paper-latex", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()
    assert "begin{table" in data["latex"]
    assert "Priya Sharma" in data["latex"]


def test_export_zip(client, admin_headers):
    res = client.get("/api/evaluation/export-zip", headers=admin_headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(res.content)).namelist()
    for expected in (
        "benchmark_summary.json", "benchmark_5_users_table.csv", "paper_table.tex",
        "lexical_rag_comparison.csv", "user_feedbacks.csv", "README_RESEARCH_EVALUATION.md",
    ):
        assert expected in names
