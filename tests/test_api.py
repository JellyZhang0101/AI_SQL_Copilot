from fastapi.testclient import TestClient

from src.ai_sql_copilot.api import create_app


def test_health_and_schema():
    client = TestClient(create_app())
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["version"] == "1.0.0"

    schema = client.get("/v1/schema")
    assert schema.status_code == 200
    assert "orders" in schema.json()["tables"]


def test_query_api_uses_demo_generator_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = TestClient(create_app())
    response = client.post("/v1/query", json={"question": "订单状态分布情况"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["row_count"] > 0
    assert payload["columns"] == ["status", "order_count"]
    assert payload["referenced_tables"] == ["orders"]
    assert payload["model_metadata"]["provider"] == "offline-demo"
    assert payload["timings"]["total_tokens"] == 0
