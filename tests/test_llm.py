from pathlib import Path
from types import SimpleNamespace

from src.ai_sql_copilot.config import LLMSettings
from src.ai_sql_copilot.llm import SQLLLM


class FakeCompletions:
    def __init__(self):
        self.calls = 0

    def create(self, **_):
        self.calls += 1
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=(
                            '{"sql":"SELECT COUNT(*) AS order_count FROM orders",'
                            '"explanation":"count",'
                            '"assumptions":[],"chart":{"type":"table"}}'
                        )
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=5, completion_tokens=3, total_tokens=8),
        )


class FakeOpenAI:
    last_instance = None

    def __init__(self, **_):
        self.chat = SimpleNamespace(completions=FakeCompletions())
        FakeOpenAI.last_instance = self


def test_sql_llm_tracks_usage_and_reuses_cache(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("src.ai_sql_copilot.llm.OpenAI", FakeOpenAI)
    settings = LLMSettings(
        api_key="test",
        model="fake-model",
        provider="fake-provider",
        prompt_version="schema_guard_v2",
        cache_enabled=True,
        cache_path=tmp_path / "cache.db",
    )
    generator = SQLLLM(settings)
    schema = {"tables": {"orders": {"columns": [{"name": "order_id", "type": "INTEGER"}]}}}

    first = generator.generate("多少订单？", schema)
    second = generator.generate("多少订单？", schema)

    assert first.metadata.cached is False
    assert first.metadata.total_tokens == 8
    assert second.metadata.cached is True
    assert second.metadata.total_tokens == 0
    assert FakeOpenAI.last_instance.chat.completions.calls == 1
