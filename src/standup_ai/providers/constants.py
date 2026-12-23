"""Shared constants for pluggable LLM provider adapters."""

KEYRING_SERVICE_NAME = "standup-from-ai-sessions"
KEYRING_ACCOUNT_PREFIX = "provider:"

DEFAULT_TIMEOUT_SECONDS = 30.0
GENERATION_BUDGET_SECONDS = 30.0
GENERATION_BUDGET_MS = 30_000
DEFAULT_PROBE_TIMEOUT_SECONDS = 2.0

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"
DEFAULT_GITHUB_MODELS_BASE_URL = "https://models.inference.ai.azure.com"

ALLOWED_OLLAMA_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

INTERNAL_SYNTHESIS_MARKER = "[standup-ai-internal-synthesis]"
INTERNAL_SYNTHESIS_CWD_NAME = "standup-ai-synthesis"

VALID_EVIDENCE_CATEGORIES = frozenset(
    {
        "applied_validated",
        "applied_pending_review",
        "proposed_research",
        "prose_only",
    }
)
