(() => {
  "use strict";

  const TOKEN_STORAGE_KEY = "standup_ai_launch_token";
  const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const API_KEY_PROVIDERS = new Set(["openai", "anthropic", "github_models", "openai_compatible"]);

  const state = {
    token: null,
    bootstrap: null,
    preview: null,
    selectedSessionIds: null, // null = all matched selected
    outputFormat: "slack",
    draft: null,
    editedBlocks: [],
  };

  function el(id) {
    return document.getElementById(id);
  }

  function showBanner(message, kind = "info") {
    const banner = el("global-banner");
    banner.textContent = message;
    banner.className = `banner ${kind}`;
    banner.classList.remove("hidden");
  }

  function clearBanner() {
    const banner = el("global-banner");
    banner.classList.add("hidden");
    banner.textContent = "";
  }

  function captureLaunchToken() {
    const params = new URLSearchParams(window.location.search);
    const urlToken = params.get("token");
    if (urlToken) {
      state.token = urlToken;
      try {
        window.sessionStorage.setItem(TOKEN_STORAGE_KEY, urlToken);
      } catch (_) {}
      // Strip token from browser address bar so accidental URL sharing does not leak it
      window.history.replaceState({}, document.title, window.location.pathname);
      return urlToken;
    }
    try {
      const saved = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
      if (saved) {
        state.token = saved;
        return saved;
      }
    } catch (_) {}
    return null;
  }

  async function apiRequest(path, options = {}) {
    const headers = Object.assign(
      { "X-Standup-Token": state.token || "" },
      options.body ? { "Content-Type": "application/json" } : {},
      options.headers || {}
    );
    const resp = await fetch(path, Object.assign({}, options, { headers }));
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {}
    if (!resp.ok) {
      const detail = (data && data.detail) || `Request failed (${resp.status})`;
      const err = new Error(detail);
      err.status = resp.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function parseLines(text) {
    return text
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
  }

  function parseHolidays(text) {
    return text
      .split(/[\r\n,]+/)
      .map((item) => item.trim())
      .filter(Boolean);
  }

  function renderWeekdayCheckboxes(container, selectedDays) {
    container.innerHTML = "";
    const selectedSet = new Set(selectedDays || [0, 1, 2, 3, 4]);
    WEEKDAYS.forEach((label, idx) => {
      const chip = document.createElement("label");
      chip.className = "weekday-chip";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = String(idx);
      cb.checked = selectedSet.has(idx);
      chip.appendChild(cb);
      chip.appendChild(document.createTextNode(label));
      container.appendChild(chip);
    });
  }

  function readWeekdayCheckboxes(container) {
    return Array.from(container.querySelectorAll('input[type="checkbox"]:checked')).map((cb) =>
      Number(cb.value)
    );
  }

  function updateLastGeneratedBadge(iso) {
    const badge = el("last-generated-badge");
    badge.textContent = iso ? `Last generated: ${new Date(iso).toLocaleString()}` : "Last generated: Never";
  }

  function renderOnboarding() {
    const { settings, discovered_workspaces, providers } = state.bootstrap;
    el("onboarding-view").classList.remove("hidden");
    el("workspace-view").classList.add("hidden");

    const list = el("onboarding-discovered-list");
    list.innerHTML = "";
    if (!discovered_workspaces.workspaces.length) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No local session roots discovered yet. Add your workspace paths below.";
      list.appendChild(p);
    } else {
      discovered_workspaces.workspaces.forEach((ws) => {
        const row = document.createElement("label");
        row.className = "session-item";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.value = ws.workspace_path;
        cb.checked = ws.status === "allowed";
        const info = document.createElement("div");
        const title = document.createElement("div");
        title.textContent = ws.workspace_path;
        const meta = document.createElement("div");
        meta.className = "session-meta";
        meta.textContent = `${ws.session_count} session(s) • ${ws.agents.join(", ")}`;
        info.appendChild(title);
        info.appendChild(meta);
        row.appendChild(cb);
        row.appendChild(info);
        list.appendChild(row);
      });
    }

    el("onboarding-allowlist-extra").value = "";
    el("onboarding-denylist").value = (settings.privacy.denied_workspaces || []).join("\n");
    renderWeekdayCheckboxes(el("onboarding-working-days"), settings.schedule.working_days);
    el("onboarding-timezone").value = settings.schedule.timezone || "UTC";
    el("onboarding-holidays").value = (settings.schedule.holidays || []).join(", ");

    const providerList = el("onboarding-provider-list");
    providerList.innerHTML = "";
    const defaultProvider = providers.recommended || settings.provider.provider_id || "copilot_cli";
    providers.providers.forEach((prov) => {
      const row = document.createElement("label");
      row.className = "provider-option";
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "onboarding-provider";
      radio.value = prov.provider_id;
      radio.checked = prov.provider_id === defaultProvider;
      radio.addEventListener("change", () => toggleApiKeyField("onboarding", prov.provider_id));
      row.appendChild(radio);
      const text = document.createTextNode(
        ` ${prov.provider_id} (${prov.state})${prov.provider_id === providers.recommended ? " ★ Recommended" : ""} — ${prov.reason}`
      );
      row.appendChild(text);
      providerList.appendChild(row);
    });
    toggleApiKeyField("onboarding", defaultProvider);
    el("onboarding-model").value = settings.provider.model || "";
    el("onboarding-base-url").value = settings.provider.base_url || "";
    el("onboarding-apikey").value = "";
  }

  function toggleApiKeyField(prefix, providerId) {
    const wrap = el(`${prefix}-apikey-wrap`);
    if (API_KEY_PROVIDERS.has(providerId)) {
      wrap.classList.remove("hidden");
    } else {
      wrap.classList.add("hidden");
    }
  }

  async function saveOnboarding() {
    clearBanner();
    const checkedRoots = Array.from(
      el("onboarding-discovered-list").querySelectorAll('input[type="checkbox"]:checked')
    ).map((cb) => cb.value);
    const extraRoots = parseLines(el("onboarding-allowlist-extra").value);
    const allowed = Array.from(new Set([...checkedRoots, ...extraRoots]));
    const denied = parseLines(el("onboarding-denylist").value);
    const workingDays = readWeekdayCheckboxes(el("onboarding-working-days"));
    const timezone = el("onboarding-timezone").value.trim() || "UTC";
    const holidays = parseHolidays(el("onboarding-holidays").value);
    const selectedProviderEl = document.querySelector('input[name="onboarding-provider"]:checked');
    const providerId = selectedProviderEl ? selectedProviderEl.value : "copilot_cli";
    const model = el("onboarding-model").value.trim() || null;
    const baseUrl = el("onboarding-base-url").value.trim() || null;
    const apiKey = el("onboarding-apikey").value.trim() || null;

    if (!allowed.length) {
      showBanner("Please select or enter at least one workspace folder to allowlist.", "error");
      return;
    }

    try {
      const updated = await apiRequest("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          privacy: { allowed_workspaces: allowed, denied_workspaces: denied },
          schedule: { working_days: workingDays, timezone, holidays },
          provider: { provider_id: providerId, model, base_url: baseUrl },
          api_key: apiKey,
        }),
      });
      state.bootstrap.settings = updated;
      state.bootstrap.onboarding_required = updated.onboarding_required;
      el("onboarding-view").classList.add("hidden");
      el("workspace-view").classList.remove("hidden");
      state.selectedSessionIds = null;
      await refreshPreview();
    } catch (err) {
      showBanner(err.message, "error");
    }
  }

  function currentPreviewPayload() {
    const mode = el("window-mode-select").value;
    const body = {
      window_mode: mode,
      selected_session_ids: state.selectedSessionIds,
      enable_local_git: el("enable-local-git-checkbox").checked,
    };
    if (mode === "custom") {
      body.custom_start = el("custom-start-input").value || null;
      body.custom_end = el("custom-end-input").value || null;
    }
    return body;
  }

  async function refreshPreview() {
    clearBanner();
    try {
      const preview = await apiRequest("/api/preview", {
        method: "POST",
        body: JSON.stringify(currentPreviewPayload()),
      });
      state.preview = preview;
      if (state.selectedSessionIds === null) {
        state.selectedSessionIds = preview.sessions.filter((s) => s.selected).map((s) => s.session_id);
      }
      renderPreview(preview);
    } catch (err) {
      showBanner(err.message, "error");
    }
  }

  function renderPreview(preview) {
    updateLastGeneratedBadge(preview.last_generated_at);
    el("active-window-summary").textContent =
      `Window: ${preview.time_window.start} → ${preview.time_window.end} (${preview.time_window.timezone})`;

    // Sources status
    const sourcesEl = el("sources-status-list");
    sourcesEl.innerHTML = "";
    preview.sources.forEach((src) => {
      const card = document.createElement("div");
      card.className = "source-card";
      const header = document.createElement("div");
      header.className = "section-header";
      const name = document.createElement("strong");
      name.textContent = src.source_name;
      const badge = document.createElement("span");
      badge.className = `badge badge-${src.status}`;
      badge.textContent = src.status;
      header.appendChild(name);
      header.appendChild(badge);
      const reason = document.createElement("div");
      reason.className = "muted";
      reason.textContent = src.reason;
      card.appendChild(header);
      card.appendChild(reason);
      sourcesEl.appendChild(card);
    });

    // Warnings
    const warnDetails = el("warnings-details");
    const warnList = el("warnings-list");
    warnList.innerHTML = "";
    if (preview.warnings.length) {
      warnDetails.classList.remove("hidden");
      el("warnings-summary").textContent = `Warnings (${preview.warnings.length})`;
      preview.warnings.forEach((w) => {
        const li = document.createElement("li");
        li.textContent = `[${w.code}] ${w.message}${w.source_path ? ` (${w.source_path})` : ""}`;
        warnList.appendChild(li);
      });
    } else {
      warnDetails.classList.add("hidden");
    }

    // Sessions list with checkboxes
    const sessionsEl = el("sessions-list");
    sessionsEl.innerHTML = "";
    preview.sessions.forEach((sess) => {
      const row = document.createElement("label");
      row.className = "session-item";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = sess.selected;
      cb.addEventListener("change", async () => {
        const current = new Set(state.selectedSessionIds || []);
        if (cb.checked) current.add(sess.session_id);
        else current.delete(sess.session_id);
        state.selectedSessionIds = Array.from(current);
        await refreshPreview();
      });
      const body = document.createElement("div");
      const title = document.createElement("div");
      title.innerHTML = `<strong>${escapeHtml(sess.summary || sess.session_id)}</strong>`;
      const meta = document.createElement("div");
      meta.className = "session-meta";
      meta.textContent =
        `${sess.agent} • ${sess.workspace_path} • ${sess.event_count} events` +
        (sess.redaction_count ? ` • ${sess.redaction_count} secret(s) redacted` : "");
      body.appendChild(title);
      body.appendChild(meta);
      row.appendChild(cb);
      row.appendChild(body);
      sessionsEl.appendChild(row);
    });

    // Payload inspector
    const totalRedacted = preview.redaction_summary.total_redactions || 0;
    el("redaction-badge").textContent = `${totalRedacted} secret(s) redacted`;
    const categories = Object.entries(preview.redaction_summary.counts_by_category || {})
      .map(([k, v]) => `${k}: ${v}`)
      .join(", ");
    el("redaction-breakdown").textContent = categories
      ? `Redacted categories: ${categories}`
      : "No secret patterns detected in matched sessions.";
    el("payload-json-view").textContent = JSON.stringify(preview.payload, null, 2);

    // Empty state
    const emptyPanel = el("empty-state-panel");
    if (preview.empty_state) {
      emptyPanel.classList.remove("hidden");
      el("empty-state-title").textContent = preview.empty_state.title;
      el("empty-state-explanation").textContent = preview.empty_state.explanation;
      el("empty-state-window").textContent =
        `${preview.empty_state.time_window.start} → ${preview.empty_state.time_window.end} (${preview.empty_state.time_window.timezone})`;
      renderBulletList(el("empty-state-paths"), preview.empty_state.searched_paths, "(none)");
      renderBulletList(
        el("empty-state-allowlist"),
        preview.empty_state.allowed_workspaces,
        "(empty allowlist)"
      );
      const actionsEl = el("empty-state-actions");
      actionsEl.innerHTML = "";
      preview.empty_state.actions.forEach((act) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = act.label;
        btn.addEventListener("click", () => handleEmptyStateAction(act));
        actionsEl.appendChild(btn);
      });
    } else {
      emptyPanel.classList.add("hidden");
    }

    const selectedCount = preview.sessions.filter((s) => s.selected).length;
    el("generate-btn").disabled = selectedCount === 0;
  }

  function renderBulletList(ul, items, fallback) {
    ul.innerHTML = "";
    const list = items && items.length ? items : [fallback];
    list.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      ul.appendChild(li);
    });
  }

  async function handleEmptyStateAction(action) {
    if (action.kind === "widen_window" && action.value) {
      el("window-mode-select").value = action.value;
      el("custom-window-inputs").classList.add("hidden");
      state.selectedSessionIds = null;
      await refreshPreview();
    } else if (action.kind === "open_settings") {
      openSettingsModal();
    } else if (action.kind === "open_onboarding") {
      renderOnboarding();
    } else if (action.kind === "select_all") {
      state.selectedSessionIds = null;
      await refreshPreview();
    }
  }

  function activeLanguage() {
    const sel = el("language-select").value;
    if (sel === "custom") {
      return el("custom-language-input").value.trim() || "en";
    }
    return sel;
  }

  async function generateStandup() {
    clearBanner();
    const selected = state.selectedSessionIds || [];
    if (!selected.length) {
      showBanner("Select at least one session before generating.", "error");
      return;
    }
    el("generate-btn").disabled = true;
    el("generate-status").textContent = "Generating standup draft...";
    try {
      const body = Object.assign(currentPreviewPayload(), {
        selected_session_ids: selected,
        language: activeLanguage(),
        output_format: state.outputFormat,
      });
      const draft = await apiRequest("/api/generate", {
        method: "POST",
        body: JSON.stringify(body),
      });
      state.draft = draft;
      state.editedBlocks = draft.blocks.map((b) => Object.assign({}, b, { lines: [...b.lines] }));
      updateLastGeneratedBadge(draft.generated_at);
      renderDraft(draft);
      el("generate-status").textContent = `Draft ready (${draft.elapsed_ms} ms via ${draft.provider_id}).`;
    } catch (err) {
      const remediation = err.payload && err.payload.remediation ? ` ${err.payload.remediation}` : "";
      showBanner(`${err.message}${remediation}`, "error");
      el("generate-status").textContent = "";
    } finally {
      el("generate-btn").disabled = !(state.selectedSessionIds && state.selectedSessionIds.length);
    }
  }

  function renderDraft(draft) {
    el("draft-section").classList.remove("hidden");
    el("draft-meta").textContent =
      `Provider: ${draft.provider_id}${draft.model ? ` (${draft.model})` : ""} • Language: ${draft.language} • Generated: ${new Date(draft.generated_at).toLocaleString()}`;

    const container = el("draft-blocks-editor");
    container.innerHTML = "";
    state.editedBlocks.forEach((block, index) => {
      const card = document.createElement("div");
      card.className = "block-editor-card";
      const label = document.createElement("label");
      label.className = "field";
      const title = document.createElement("span");
      title.textContent = block.heading;
      const ta = document.createElement("textarea");
      ta.rows = 4;
      ta.value = block.lines.length ? block.lines.join("\n") : "";
      ta.placeholder = block.empty_prompt || "One bullet per line (max 6 lines)";
      ta.addEventListener("input", () => {
        state.editedBlocks[index].lines = parseLines(ta.value).slice(0, 6);
        reformatDraft();
      });
      label.appendChild(title);
      label.appendChild(ta);
      card.appendChild(label);
      container.appendChild(card);
    });

    el("formatted-output-textarea").value = draft.editable_text;
    el("active-format-label").textContent =
      state.outputFormat === "slack" ? "Slack mrkdwn" : "Teams Markdown";
  }

  async function reformatDraft() {
    if (!state.draft) return;
    try {
      const result = await apiRequest("/api/format", {
        method: "POST",
        body: JSON.stringify({
          blocks: state.editedBlocks,
          output_format: state.outputFormat,
          language: state.draft.language,
        }),
      });
      el("formatted-output-textarea").value = result.formatted_text;
      el("active-format-label").textContent =
        state.outputFormat === "slack" ? "Slack mrkdwn" : "Teams Markdown";
    } catch (err) {
      showBanner(err.message, "error");
    }
  }

  function setOutputFormat(fmt) {
    state.outputFormat = fmt;
    el("fmt-slack-btn").classList.toggle("active", fmt === "slack");
    el("fmt-teams-btn").classList.toggle("active", fmt === "teams");
    if (state.draft) {
      reformatDraft();
    }
  }

  async function copyFormattedDraft() {
    const ta = el("formatted-output-textarea");
    const text = ta.value;
    let copied = false;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_) {}
    }
    if (!copied) {
      ta.focus();
      ta.select();
      try {
        copied = document.execCommand("copy");
      } catch (_) {}
    }
    const feedback = el("copy-feedback");
    feedback.textContent = copied ? "Copied!" : "Selected — press Ctrl+C";
    feedback.classList.remove("hidden");
    setTimeout(() => feedback.classList.add("hidden"), 2500);
  }

  function openSettingsModal() {
    const { settings, providers } = state.bootstrap;
    el("settings-allowlist").value = (settings.privacy.allowed_workspaces || []).join("\n");
    el("settings-denylist").value = (settings.privacy.denied_workspaces || []).join("\n");
    renderWeekdayCheckboxes(el("settings-working-days"), settings.schedule.working_days);
    el("settings-timezone").value = settings.schedule.timezone || "UTC";
    el("settings-holidays").value = (settings.schedule.holidays || []).join(", ");

    const sel = el("settings-provider-select");
    sel.innerHTML = "";
    providers.providers.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.provider_id;
      const label =
        p.provider_id === "demo_mock" ? "Demo Offline (Deterministic)" : p.provider_id;
      opt.textContent = `${label} (${p.state})`;
      sel.appendChild(opt);
    });
    sel.value = settings.provider.provider_id;
    toggleApiKeyField("settings", sel.value);
    el("settings-model").value = settings.provider.model || "";
    el("settings-base-url").value = settings.provider.base_url || "";
    el("settings-cli-path").value = settings.provider.cli_path || "";
    el("settings-apikey").value = "";
    el("settings-modal").classList.remove("hidden");
  }

  async function saveSettingsModal() {
    clearBanner();
    try {
      const updated = await apiRequest("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          privacy: {
            allowed_workspaces: parseLines(el("settings-allowlist").value),
            denied_workspaces: parseLines(el("settings-denylist").value),
          },
          schedule: {
            working_days: readWeekdayCheckboxes(el("settings-working-days")),
            timezone: el("settings-timezone").value.trim() || "UTC",
            holidays: parseHolidays(el("settings-holidays").value),
          },
          provider: {
            provider_id: el("settings-provider-select").value,
            model: el("settings-model").value.trim() || null,
            base_url: el("settings-base-url").value.trim() || null,
            cli_path: el("settings-cli-path").value.trim() || null,
          },
          api_key: el("settings-apikey").value.trim() || null,
        }),
      });
      state.bootstrap.settings = updated;
      state.bootstrap.onboarding_required = updated.onboarding_required;
      el("settings-modal").classList.add("hidden");
      state.selectedSessionIds = null;
      if (updated.onboarding_required) {
        renderOnboarding();
      } else {
        el("onboarding-view").classList.add("hidden");
        el("workspace-view").classList.remove("hidden");
        await refreshPreview();
      }
      showBanner(
        state.bootstrap.demo_mode
          ? "Demo settings updated in memory (not written to disk)."
          : "Settings saved locally.",
        "success"
      );
    } catch (err) {
      showBanner(err.message, "error");
    }
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function renderDemoBanner(isDemo) {
    el("demo-mode-banner").classList.toggle("hidden", !isDemo);
  }

  async function resetDemoState() {
    clearBanner();
    try {
      const bootstrap = await apiRequest("/api/demo/reset", { method: "POST" });
      state.bootstrap = bootstrap;
      state.selectedSessionIds = null;
      state.draft = null;
      el("draft-card").classList.add("hidden");
      el("onboarding-view").classList.add("hidden");
      el("workspace-view").classList.remove("hidden");
      state.outputFormat = bootstrap.settings.preferences.output_format || "slack";
      setOutputFormat(state.outputFormat);
      el("language-select").value = bootstrap.settings.preferences.language || "en";
      el("custom-language-input").classList.add("hidden");
      updateLastGeneratedBadge(bootstrap.last_generated_at);
      await refreshPreview();
      showBanner("Demo state reset to bundled synthetic defaults.", "success");
    } catch (err) {
      showBanner(err.message, "error");
    }
  }

  function bindEvents() {
    el("reset-demo-btn").addEventListener("click", resetDemoState);
    el("onboarding-save-btn").addEventListener("click", saveOnboarding);
    el("refresh-preview-btn").addEventListener("click", () => {
      state.selectedSessionIds = null;
      refreshPreview();
    });
    el("window-mode-select").addEventListener("change", () => {
      const isCustom = el("window-mode-select").value === "custom";
      el("custom-window-inputs").classList.toggle("hidden", !isCustom);
      if (!isCustom) {
        state.selectedSessionIds = null;
        refreshPreview();
      }
    });
    el("enable-local-git-checkbox").addEventListener("change", refreshPreview);
    el("select-all-btn").addEventListener("click", () => {
      state.selectedSessionIds = null;
      refreshPreview();
    });
    el("unselect-all-btn").addEventListener("click", () => {
      state.selectedSessionIds = [];
      refreshPreview();
    });
    el("language-select").addEventListener("change", () => {
      el("custom-language-input").classList.toggle(
        "hidden",
        el("language-select").value !== "custom"
      );
    });
    el("fmt-slack-btn").addEventListener("click", () => setOutputFormat("slack"));
    el("fmt-teams-btn").addEventListener("click", () => setOutputFormat("teams"));
    el("generate-btn").addEventListener("click", generateStandup);
    el("copy-draft-btn").addEventListener("click", copyFormattedDraft);
    el("open-settings-btn").addEventListener("click", openSettingsModal);
    el("close-settings-btn").addEventListener("click", () => el("settings-modal").classList.add("hidden"));
    el("cancel-settings-btn").addEventListener("click", () => el("settings-modal").classList.add("hidden"));
    el("save-settings-btn").addEventListener("click", saveSettingsModal);
    el("settings-provider-select").addEventListener("change", (e) =>
      toggleApiKeyField("settings", e.target.value)
    );
  }

  async function init() {
    bindEvents();
    const token = captureLaunchToken();
    if (!token) {
      el("auth-error-view").classList.remove("hidden");
      return;
    }
    try {
      const bootstrap = await apiRequest("/api/bootstrap");
      state.bootstrap = bootstrap;
      renderDemoBanner(Boolean(bootstrap.demo_mode));
      state.outputFormat = bootstrap.settings.preferences.output_format || "slack";
      setOutputFormat(state.outputFormat);
      if (["en", "es"].includes(bootstrap.settings.preferences.language)) {
        el("language-select").value = bootstrap.settings.preferences.language;
      } else {
        el("language-select").value = "custom";
        el("custom-language-input").classList.remove("hidden");
        el("custom-language-input").value = bootstrap.settings.preferences.language;
      }
      updateLastGeneratedBadge(bootstrap.last_generated_at);

      if (bootstrap.onboarding_required) {
        renderOnboarding();
      } else {
        el("workspace-view").classList.remove("hidden");
        await refreshPreview();
      }
    } catch (err) {
      if (err.status === 401) {
        el("auth-error-view").classList.remove("hidden");
      } else {
        showBanner(err.message, "error");
      }
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
