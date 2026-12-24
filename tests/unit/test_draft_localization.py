"""Unit tests for Spec 005 localization tables and language normalization."""

from __future__ import annotations

from standup_ai.draft.localization import (
    default_headings,
    default_template,
    empty_block_question,
    evidence_label,
    normalize_language_code,
    overflow_summary_text,
)
from standup_ai.draft.models import BlockKey


def test_normalize_language_code() -> None:
    assert normalize_language_code("en") == "en"
    assert normalize_language_code("en-US") == "en"
    assert normalize_language_code("English") == "en"
    assert normalize_language_code("es") == "es"
    assert normalize_language_code("es-ES") == "es"
    assert normalize_language_code("Spanish") == "es"
    assert normalize_language_code("Español") == "es"
    assert normalize_language_code("fr") == "fr"
    assert normalize_language_code(None) == "en"


def test_localized_headings_questions_and_evidence_labels() -> None:
    en_headings = default_headings("en")
    es_headings = default_headings("es")
    assert en_headings[BlockKey.COMPLETED_YESTERDAY] == "Completed yesterday"
    assert es_headings[BlockKey.COMPLETED_YESTERDAY] == "Completado ayer"
    assert es_headings[BlockKey.AI_NOTE] == "Nota específica de IA"

    for key in BlockKey:
        assert empty_block_question(key, "en").endswith("?")
        assert empty_block_question(key, "es").endswith("?")
        assert empty_block_question(key, "en") != empty_block_question(key, "es")

    assert evidence_label("applied_validated", "en") == "applied & validated"
    assert evidence_label("applied_pending_review", "es") == "aplicado, pendiente de revisión humana"
    assert "3" in overflow_summary_text(3, "en")
    assert "3" in overflow_summary_text(3, "es")


def test_custom_language_falls_back_cleanly_for_default_template() -> None:
    tpl = default_template("de")
    assert tpl.headings[BlockKey.COMPLETED_YESTERDAY] == "Completed yesterday"
    assert empty_block_question(BlockKey.BLOCKERS, "de").endswith("?")
