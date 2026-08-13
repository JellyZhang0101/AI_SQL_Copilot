import pytest

from src.ai_sql_copilot.prompts import get_prompt_template, list_prompt_versions


def test_prompt_versions_are_available_and_fingerprinted():
    versions = list_prompt_versions()
    assert versions == ["baseline_v1", "schema_guard_v2"]
    prompt = get_prompt_template("schema_guard_v2")
    assert prompt.fingerprint
    assert "LEFT JOIN" in prompt.system_prompt


def test_unknown_prompt_version_is_rejected():
    with pytest.raises(ValueError):
        get_prompt_template("missing")
