"""Localization tables for standup headings, empty-block guiding questions, and evidence labels."""

from __future__ import annotations

from standup_ai.draft.models import ALL_BLOCK_KEYS, BlockKey, StandupTemplate

_DEFAULT_HEADINGS: dict[str, dict[BlockKey, str]] = {
    "en": {
        BlockKey.COMPLETED_YESTERDAY: "Completed yesterday",
        BlockKey.PLANNED_TODAY: "Planned today",
        BlockKey.BLOCKERS: "Blockers / approvals / decisions (eng mgmt)",
        BlockKey.AI_NOTE: "AI-specific note",
    },
    "es": {
        BlockKey.COMPLETED_YESTERDAY: "Completado ayer",
        BlockKey.PLANNED_TODAY: "Planificado hoy",
        BlockKey.BLOCKERS: "Bloqueos / aprobaciones / decisiones (eng mgmt)",
        BlockKey.AI_NOTE: "Nota específica de IA",
    },
}

_EMPTY_QUESTIONS: dict[str, dict[BlockKey, str]] = {
    "en": {
        BlockKey.COMPLETED_YESTERDAY: "Did you finish any work outside these sessions yesterday?",
        BlockKey.PLANNED_TODAY: "What are your main priorities for today?",
        BlockKey.BLOCKERS: "Any blockers, approvals, or decisions needed from engineering mgmt?",
        BlockKey.AI_NOTE: "Any agent-assisted changes or research to note?",
    },
    "es": {
        BlockKey.COMPLETED_YESTERDAY: "¿Completaste alguna tarea ayer fuera de estas sesiones?",
        BlockKey.PLANNED_TODAY: "¿Cuáles son tus prioridades principales para hoy?",
        BlockKey.BLOCKERS: "¿Algún bloqueo, aprobación o decisión pendiente de engineering mgmt?",
        BlockKey.AI_NOTE: "¿Algún cambio o investigación asistida por IA que quieras destacar?",
    },
}

_EVIDENCE_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "applied_validated": "applied & validated",
        "applied_pending_review": "applied, pending human review",
        "proposed_research": "proposed / research",
        "prose_only": "prose-only",
    },
    "es": {
        "applied_validated": "aplicado y validado",
        "applied_pending_review": "aplicado, pendiente de revisión humana",
        "proposed_research": "propuesto / investigación",
        "prose_only": "solo en prosa",
    },
}

_OVERFLOW_TEMPLATES: dict[str, str] = {
    "en": "+{count} more item(s) omitted to stay concise.",
    "es": "+{count} elemento(s) adicional(es) omitido(s) para mantener el resumen conciso.",
}


def normalize_language_code(language: str | None) -> str:
    """Normalize common language identifiers (e.g., 'es-ES', 'Spanish') to a lookup key."""
    if not language or not language.strip():
        return "en"
    cleaned = language.strip().lower()
    if cleaned in {"en", "eng", "english"} or cleaned.startswith("en-") or cleaned.startswith("en_"):
        return "en"
    if cleaned in {"es", "spa", "spanish", "español", "espanol"} or cleaned.startswith("es-") or cleaned.startswith("es_"):
        return "es"
    return cleaned


def default_headings(language: str = "en") -> dict[BlockKey, str]:
    code = normalize_language_code(language)
    return dict(_DEFAULT_HEADINGS.get(code, _DEFAULT_HEADINGS["en"]))


def default_template(language: str = "en") -> StandupTemplate:
    return StandupTemplate(
        headings=default_headings(language),
        block_order=ALL_BLOCK_KEYS,
    )


def empty_block_question(block_key: BlockKey, language: str = "en") -> str:
    code = normalize_language_code(language)
    table = _EMPTY_QUESTIONS.get(code, _EMPTY_QUESTIONS["en"])
    return table[block_key]


def evidence_label(evidence_category: str, language: str = "en") -> str:
    code = normalize_language_code(language)
    table = _EVIDENCE_LABELS.get(code, _EVIDENCE_LABELS["en"])
    return table.get(evidence_category, evidence_category)


def overflow_summary_text(omitted_count: int, language: str = "en") -> str:
    code = normalize_language_code(language)
    template = _OVERFLOW_TEMPLATES.get(code, _OVERFLOW_TEMPLATES["en"])
    return template.format(count=omitted_count)
