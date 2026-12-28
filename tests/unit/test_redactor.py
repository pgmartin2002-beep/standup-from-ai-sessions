import json
from pathlib import Path

from standup_ai.privacy.models import SecretCategory
from standup_ai.privacy.redactor import contains_secret, redact_text


def test_redacts_each_secret_category_without_returning_values():
    source = (
        "-----BEGIN PRIVATE KEY-----\nsynthetic-private-material\n-----END PRIVATE KEY----- "
        "postgres://demo:synthetic-password@db.example.test/app "
        "Authorization: Bearer synthetic-bearer-token "
        "eyJabcdefgh.eyJabcdefgh.synthetic-signature "
        "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ "
        "password=synthetic-password"
    )
    redacted, counts = redact_text(source)
    assert "[REDACTED:PRIVATE_KEY]" in redacted
    assert "[REDACTED:CONNECTION_STRING]" in redacted
    assert "[REDACTED:BEARER_TOKEN]" in redacted
    assert "[REDACTED:JWT]" in redacted
    assert "[REDACTED:API_KEY]" in redacted
    assert "[REDACTED:PASSWORD]" in redacted
    assert sum(counts.values()) == 6
    assert set(counts) == set(SecretCategory)
    for raw in ("synthetic-private-material", "synthetic-password", "synthetic-bearer-token", "synthetic-signature", "ghp_"):
        assert raw not in redacted
    assert contains_secret(source)
    assert not contains_secret(redacted)
    embedded, _ = redact_text("dirty_ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ.py")
    assert "ghp_" not in embedded


def test_redacts_embedded_uri_credentials_and_basic_auth():
    source = "url=https://alice:synthetic-pass@example.test/path Authorization: Basic c3ludGhldGlj"
    redacted, counts = redact_text(source)
    assert "alice:[REDACTED:CONNECTION_STRING]@example.test" in redacted
    assert "Authorization: Basic [REDACTED:BEARER_TOKEN]" in redacted
    assert counts[SecretCategory.CONNECTION_STRING] == 1
    assert counts[SecretCategory.BEARER_TOKEN] == 1


def test_clean_engineering_text_has_no_false_positives():
    clean = r"C:\work\project /work/project 0123456789abcdef0123456789abcdef01234567 PROJ-123 https://example.test/path"
    redacted, counts = redact_text(clean)
    assert redacted == clean
    assert not any(counts.values())


def test_synthetic_fixture_redacts_secrets_and_preserves_clean_engineering():
    fixtures = Path(__file__).parents[1] / "fixtures" / "privacy"
    leak = json.loads((fixtures / "secret_leaks_claude.jsonl").read_text(encoding="utf-8"))
    clean = json.loads((fixtures / "clean_engineering_claude.jsonl").read_text(encoding="utf-8"))
    leaked_text = leak["message"]["content"]
    redacted, counts = redact_text(leaked_text)
    assert all(counts[category] >= 1 for category in SecretCategory)
    assert "synthetic-" not in redacted
    clean_text = clean["message"]["content"]
    assert redact_text(clean_text) == (clean_text, {category: 0 for category in SecretCategory})


import pytest


@pytest.mark.parametrize(
    ("source", "raw_value", "category"),
    [
        ("DB_PASSWORD=synthetic-pass-01", "synthetic-pass-01", SecretCategory.PASSWORD),
        ("export GITHUB_TOKEN=synthetictoken0001", "synthetictoken0001", SecretCategory.API_KEY),
        (
            "AZURE_OPENAI_API_KEY=3f9a1c2b4d5e6f708192a3b4c5d6e7f8",
            "3f9a1c2b4d5e6f708192a3b4c5d6e7f8",
            SecretCategory.API_KEY,
        ),
        ('{"password": "synthetic-pass-02"}', "synthetic-pass-02", SecretCategory.PASSWORD),
        ("{'client_secret': 'synthetic-pass-03'}", "synthetic-pass-03", SecretCategory.PASSWORD),
        (
            "DefaultEndpointsProtocol=https;AccountName=demo;AccountKey=c3ludGhldGljLWtleS0wMQ==;",
            "c3ludGhldGljLWtleS0wMQ==",
            SecretCategory.API_KEY,
        ),
        ("app-secret: synthetic-pass-04", "synthetic-pass-04", SecretCategory.PASSWORD),
    ],
)
def test_redacts_env_style_json_and_azure_secrets(source, raw_value, category):
    redacted, counts = redact_text(source)
    assert raw_value not in redacted
    assert f"[REDACTED:{category.name}]" in redacted
    assert sum(counts.values()) == 1


def test_token_usage_fields_and_prose_are_not_redacted():
    clean = '{"input_tokens": 123456, "output_tokens": 654321, "cache_read_input_tokens": 1000000} tokens: plenty'
    assert redact_text(clean)[0] == clean
