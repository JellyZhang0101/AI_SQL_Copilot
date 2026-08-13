from pathlib import Path

from src.ai_sql_copilot.cache import GenerationCache


def test_generation_cache_roundtrip_and_stats(tmp_path: Path):
    cache = GenerationCache(tmp_path / "cache.db")
    assert cache.get("missing") is None
    cache.set("key", {"sql": "SELECT 1", "chart": {"type": "table"}})
    payload = cache.get("key")
    assert payload and payload["sql"] == "SELECT 1"
    assert cache.stats() == {"entries": 1, "hits": 1}
    cache.clear()
    assert cache.stats() == {"entries": 0, "hits": 0}
