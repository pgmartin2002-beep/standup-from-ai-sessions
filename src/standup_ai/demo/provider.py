"""Deterministic offline LLMProvider implementation for --demo mode."""

from __future__ import annotations

import time

from standup_ai.providers.guardrails import (
    mask_residual_secrets,
    validate_and_prepare_prompt,
)
from standup_ai.providers.models import (
    AiNoteItem,
    AvailabilityState,
    DraftItem,
    ProviderAvailability,
    ProviderCategory,
    ProviderId,
    RedactedWorkItem,
    StandupSynthesisDraft,
    SynthesisRequest,
    SynthesisResponse,
)

_DEMO_MODEL_NAME = "demo-deterministic-v1"

_ES_TRANSLATIONS: dict[str, dict[str, str]] = {
    "AUTH-412": {
        "completed": "Implementada rotación de refresh tokens OAuth con pruebas unitarias y protección contra replay (PR #418 fusionado).",
        "planned": "Monitorizar métricas de autenticación en staging tras el despliegue de AUTH-412.",
        "ai_note": "Cambios aplicados y validados en token_rotator.py y pruebas asociadas (PR #418 fusionado).",
    },
    "DATA-108": {
        "completed": "Refactorizado el exportador CSV para procesar filas en streaming en src/export/csv_stream.py.",
        "planned": "Completar la revisión local del refactor de streaming CSV y abrir PR.",
        "ai_note": "Ediciones aplicadas en src/export/csv_stream.py pendientes de revisión humana y commit.",
    },
    "PLAT-205": {
        "completed": "Analizadas opciones de invalidación TTL en Redis para claves de idempotencia (propuesta de TTL fijo de 24h).",
        "planned": "Alinear la decisión de TTL en la reunión Payments Architecture Sync.",
        "blocker": "Pendiente aprobación de arquitectura en PR #421 para confirmar el TTL fijo de 24h.",
        "ai_note": "Solo propuesta/investigación en idempotency.py; sin ediciones de código aplicadas.",
    },
    "OPS-99": {
        "completed": "Revisadas posibles causas de la alerta nocturna de timeout del warehouse con hipótesis sobre solapamiento de tareas.",
        "planned": "Validar métricas del pool de conexiones en Analytics SRE Triage Check-in.",
        "ai_note": "Resumen basado solo en conversación sin llamadas a herramientas de edición.",
    },
}


def _normalize_lang(language: str) -> str:
    code = language.strip().lower().replace("_", "-")
    return code.split("-", 1)[0] if code else "en"


def _extract_signal_prefix(signals: tuple[str, ...], prefix: str) -> list[str]:
    found: list[str] = []
    for sig in signals:
        if sig.startswith(prefix):
            value = sig[len(prefix) :].strip()
            if value:
                found.append(value)
    return found


def _short_summary(item: RedactedWorkItem) -> str:
    masked, _ = mask_residual_secrets(item.summary)
    text = " ".join(masked.split()).strip()
    if len(text) > 160:
        return text[:157].rstrip() + "..."
    return text


def _build_en_blocks(
    items: tuple[RedactedWorkItem, ...],
    max_lines: int,
) -> StandupSynthesisDraft:
    completed: list[DraftItem] = []
    planned: list[DraftItem] = []
    blockers: list[DraftItem] = []
    ai_notes: list[AiNoteItem] = []

    seen_planned: set[str] = set()
    seen_blockers: set[str] = set()

    for item in items:
        cat = item.evidence_category or "prose_inferred"
        is_inferred = cat in ("prose_only", "prose_inferred")
        ticket = item.ticket_key
        summary = _short_summary(item)

        if cat == "applied_validated":
            completed.append(DraftItem(text=summary, ticket_key=ticket, inferred=False))
            ai_notes.append(
                AiNoteItem(
                    text=f"Changes applied and validated via commits/PR for {ticket or 'workspace'} ({summary[:90]}).",
                    evidence_category="applied_validated",
                    ticket_key=ticket,
                    inferred=False,
                )
            )
        elif cat == "applied_pending_review":
            completed.append(
                DraftItem(
                    text=f"{summary} (local edits ready for review)",
                    ticket_key=ticket,
                    inferred=False,
                )
            )
            ai_notes.append(
                AiNoteItem(
                    text=f"File edits applied locally for {ticket or 'workspace'}; pending human review and commit.",
                    evidence_category="applied_pending_review",
                    ticket_key=ticket,
                    inferred=False,
                )
            )
        elif cat == "proposed_research":
            completed.append(
                DraftItem(
                    text=f"Researched & proposed approach: {summary}",
                    ticket_key=ticket,
                    inferred=False,
                )
            )
            ai_notes.append(
                AiNoteItem(
                    text=f"Proposed/research session for {ticket or 'workspace'}; no code edits applied.",
                    evidence_category="proposed_research",
                    ticket_key=ticket,
                    inferred=False,
                )
            )
        else:
            completed.append(DraftItem(text=summary, ticket_key=ticket, inferred=True))
            ai_notes.append(
                AiNoteItem(
                    text=f"Discussion-only session for {ticket or 'workspace'} with no file-editing signals.",
                    evidence_category="prose_only",
                    ticket_key=ticket,
                    inferred=True,
                )
            )

        for next_step in _extract_signal_prefix(item.signals, "[jira-next]"):
            if next_step not in seen_planned:
                seen_planned.add(next_step)
                planned.append(DraftItem(text=next_step, ticket_key=ticket, inferred=False))

        for cal_event in _extract_signal_prefix(item.signals, "[calendar-today]"):
            entry = f"Attend {cal_event}"
            if entry not in seen_planned:
                seen_planned.add(entry)
                planned.append(DraftItem(text=entry, ticket_key=ticket, inferred=False))

        for review_note in _extract_signal_prefix(item.signals, "[github-blocker]"):
            if review_note not in seen_blockers:
                seen_blockers.add(review_note)
                blockers.append(DraftItem(text=review_note, ticket_key=ticket, inferred=False))

        if cat == "applied_pending_review" and not any(
            p.ticket_key == ticket for p in planned
        ):
            fallback_plan = f"Review and commit local changes for {ticket or 'active workspace'}"
            if fallback_plan not in seen_planned:
                seen_planned.add(fallback_plan)
                planned.append(DraftItem(text=fallback_plan, ticket_key=ticket, inferred=False))

    return StandupSynthesisDraft(
        completed_yesterday=tuple(completed[:max_lines]),
        planned_today=tuple(planned[:max_lines]),
        blockers_approvals_decisions=tuple(blockers[:max_lines]),
        ai_specific_notes=tuple(ai_notes[:max_lines]),
    )


def _build_es_blocks(
    items: tuple[RedactedWorkItem, ...],
    max_lines: int,
) -> StandupSynthesisDraft:
    completed: list[DraftItem] = []
    planned: list[DraftItem] = []
    blockers: list[DraftItem] = []
    ai_notes: list[AiNoteItem] = []

    seen_planned: set[str] = set()
    seen_blockers: set[str] = set()

    for item in items:
        cat = item.evidence_category or "prose_inferred"
        is_inferred = cat in ("prose_only", "prose_inferred")
        ticket = item.ticket_key
        es_entry = _ES_TRANSLATIONS.get(ticket or "")

        comp_text = es_entry["completed"] if es_entry else _short_summary(item)
        completed.append(DraftItem(text=comp_text, ticket_key=ticket, inferred=is_inferred))

        if es_entry and "planned" in es_entry:
            p_text = es_entry["planned"]
            if p_text not in seen_planned:
                seen_planned.add(p_text)
                planned.append(DraftItem(text=p_text, ticket_key=ticket, inferred=False))
        else:
            for next_step in _extract_signal_prefix(item.signals, "[jira-next]"):
                if next_step not in seen_planned:
                    seen_planned.add(next_step)
                    planned.append(DraftItem(text=next_step, ticket_key=ticket, inferred=False))

        if es_entry and "blocker" in es_entry:
            b_text = es_entry["blocker"]
            if b_text not in seen_blockers:
                seen_blockers.add(b_text)
                blockers.append(DraftItem(text=b_text, ticket_key=ticket, inferred=False))
        else:
            for review_note in _extract_signal_prefix(item.signals, "[github-blocker]"):
                if review_note not in seen_blockers:
                    seen_blockers.add(review_note)
                    blockers.append(DraftItem(text=review_note, ticket_key=ticket, inferred=False))

        note_text = (
            es_entry["ai_note"]
            if es_entry
            else f"Actividad detectada para {ticket or 'espacio de trabajo'} ({cat})."
        )
        ai_notes.append(
            AiNoteItem(
                text=note_text,
                evidence_category=cat,
                ticket_key=ticket,
                inferred=is_inferred,
            )
        )

    return StandupSynthesisDraft(
        completed_yesterday=tuple(completed[:max_lines]),
        planned_today=tuple(planned[:max_lines]),
        blockers_approvals_decisions=tuple(blockers[:max_lines]),
        ai_specific_notes=tuple(ai_notes[:max_lines]),
    )


class DemoOfflineProvider:
    """Built-in deterministic offline synthesizer used by default in --demo mode."""

    @property
    def provider_id(self) -> ProviderId:
        return ProviderId.DEMO_MOCK

    @property
    def category(self) -> ProviderCategory:
        return ProviderCategory.DEMO

    def probe(self) -> ProviderAvailability:
        return ProviderAvailability(
            provider_id=ProviderId.DEMO_MOCK,
            category=ProviderCategory.DEMO,
            state=AvailabilityState.AVAILABLE,
            reason="Built-in deterministic offline demo synthesizer (no credentials or network required).",
            remediation=None,
            detected_models=(_DEMO_MODEL_NAME,),
        )

    def generate_standup(self, request: SynthesisRequest) -> SynthesisResponse:
        return self.synthesize(request)

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        started = time.perf_counter()
        prepared = validate_and_prepare_prompt(request, self.provider_id)

        lang = _normalize_lang(request.language)
        if lang == "es":
            draft = _build_es_blocks(request.payload.items, request.max_lines_per_block)
        else:
            draft = _build_en_blocks(request.payload.items, request.max_lines_per_block)

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        return SynthesisResponse.build(
            draft=draft,
            provider_id=self.provider_id,
            model=_DEMO_MODEL_NAME,
            elapsed_ms=elapsed_ms,
            residual_secrets_masked=prepared.residual_secrets_masked,
        )
