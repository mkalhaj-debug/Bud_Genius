/* Bud_Genius 2.0 — Self-Contained ES6 Frontend Controller (`ui_web/app.js`)
   Zero CDN dependencies; strict DOM node construction (`createElement` + `textContent` on untrusted payloads). */

(() => {
  "use strict";

  const state = {
    bootstrapped: false,
    busy: false,
    activeJobId: "",
    pollTimer: null,
    elapsedTimer: null,
    jobStartMs: 0,
    attachments: [],
    sidebarAutoCollapsed: false,
  };

  const el = (id) => document.getElementById(id);

  function hasBridge() {
    return Boolean(window.pywebview && window.pywebview.api);
  }

  async function callBridge(method, ...args) {
    if (!hasBridge() || typeof window.pywebview.api[method] !== "function") {
      throw new Error(`Python WebView2 bridge method '${method}' is not connected yet.`);
    }
    return await window.pywebview.api[method](...args);
  }

  function applyResponsiveBreakpoint() {
    const sidebar = el("sidebar");
    const toggleBtn = el("btn-toggle-sidebar");
    if (!sidebar) return;
    if (window.innerWidth < 1040 && !state.sidebarAutoCollapsed) {
      sidebar.classList.add("collapsed");
      state.sidebarAutoCollapsed = true;
      if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "false");
    } else if (window.innerWidth >= 1040 && state.sidebarAutoCollapsed) {
      sidebar.classList.remove("collapsed");
      state.sidebarAutoCollapsed = false;
      if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "true");
    }
  }

  function copyToClipboard(text, btnNode, defaultLabel = "Copy") {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(String(text || "")).then(() => {
      if (btnNode) {
        btnNode.textContent = "Copied ✓";
        setTimeout(() => {
          btnNode.textContent = defaultLabel;
        }, 1400);
      }
    }).catch(() => {});
  }

  /* XSS-Safe Inline & Block Markdown DOM Builder (createElement + textContent ONLY) */
  function appendSafeInlineRuns(parent, text) {
    const raw = String(text || "");
    const tokenRe = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g;
    let lastIdx = 0;
    let match = null;
    while ((match = tokenRe.exec(raw)) !== null) {
      if (match.index > lastIdx) {
        parent.appendChild(document.createTextNode(raw.slice(lastIdx, match.index)));
      }
      const tok = match[0];
      if (tok.startsWith("**") && tok.endsWith("**")) {
        const strong = document.createElement("strong");
        appendSafeInlineRuns(strong, tok.slice(2, -2));
        parent.appendChild(strong);
      } else if (tok.startsWith("`") && tok.endsWith("`")) {
        const code = document.createElement("code");
        code.className = "inline-code";
        code.textContent = tok.slice(1, -1);
        parent.appendChild(code);
      } else if (tok.startsWith("*") && tok.endsWith("*")) {
        const em = document.createElement("em");
        appendSafeInlineRuns(em, tok.slice(1, -1));
        parent.appendChild(em);
      } else if (tok.startsWith("[")) {
        const closeBracket = tok.indexOf("](");
        const label = tok.slice(1, closeBracket);
        const url = tok.slice(closeBracket + 2, -1);
        if (/^https?:\/\//i.test(url)) {
          const anchor = document.createElement("a");
          anchor.href = url;
          anchor.target = "_blank";
          anchor.rel = "noopener noreferrer";
          anchor.textContent = label;
          parent.appendChild(anchor);
        } else {
          parent.appendChild(document.createTextNode(tok));
        }
      }
      lastIdx = tokenRe.lastIndex;
    }
    if (lastIdx < raw.length) {
      parent.appendChild(document.createTextNode(raw.slice(lastIdx)));
    }
  }

  function splitPipeRow(line) {
    let trimmed = line.trim();
    if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
    if (trimmed.endsWith("|")) trimmed = trimmed.slice(0, -1);
    return trimmed.split("|").map((c) => c.trim());
  }

  function isTableDivider(line) {
    return /^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$/.test(line);
  }

  function buildSafeMarkdownFragment(markdownText) {
    const container = document.createElement("div");
    container.className = "md-body";
    const lines = String(markdownText || "").replace(/\r\n/g, "\n").split("\n");
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      // Fenced Code Block
      const fenceMatch = line.match(/^\s*(`{3,})([\w.+-]*)\s*$/);
      if (fenceMatch) {
        const fenceTicks = fenceMatch[1];
        const lang = fenceMatch[2] || "text";
        const codeLines = [];
        i += 1;
        while (i < lines.length && !lines[i].trim().startsWith(fenceTicks)) {
          codeLines.push(lines[i]);
          i += 1;
        }
        if (i < lines.length) i += 1;

        const codeText = codeLines.join("\n");
        const wrap = document.createElement("div");
        wrap.className = "code-block-wrap";
        const bar = document.createElement("div");
        bar.className = "code-block-bar";
        const langSpan = document.createElement("span");
        langSpan.textContent = lang;
        const copyCodeBtn = document.createElement("button");
        copyCodeBtn.type = "button";
        copyCodeBtn.className = "copy-btn";
        copyCodeBtn.textContent = "Copy code";
        copyCodeBtn.setAttribute("aria-label", `Copy ${lang} code block`);
        copyCodeBtn.addEventListener("click", () => copyToClipboard(codeText, copyCodeBtn, "Copy code"));
        bar.appendChild(langSpan);
        bar.appendChild(copyCodeBtn);

        const pre = document.createElement("pre");
        const codeEl = document.createElement("code");
        codeEl.textContent = codeText;
        pre.appendChild(codeEl);
        wrap.appendChild(bar);
        wrap.appendChild(pre);
        container.appendChild(wrap);
        continue;
      }

      // Markdown Pipe Table
      if (line.includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1])) {
        const headers = splitPipeRow(line);
        i += 2;
        const tableWrap = document.createElement("div");
        tableWrap.className = "md-table-wrap";
        const table = document.createElement("table");
        table.className = "md-table";
        const thead = document.createElement("thead");
        const headTr = document.createElement("tr");
        headers.forEach((h) => {
          const th = document.createElement("th");
          appendSafeInlineRuns(th, h);
          headTr.appendChild(th);
        });
        thead.appendChild(headTr);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") {
          const cells = splitPipeRow(lines[i]);
          const tr = document.createElement("tr");
          headers.forEach((_, colIdx) => {
            const td = document.createElement("td");
            appendSafeInlineRuns(td, cells[colIdx] || "");
            tr.appendChild(td);
          });
          tbody.appendChild(tr);
          i += 1;
        }
        table.appendChild(tbody);
        tableWrap.appendChild(table);
        container.appendChild(tableWrap);
        continue;
      }

      // Blank Line
      if (line.trim() === "") {
        i += 1;
        continue;
      }

      // Headings
      const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        const level = Math.min(4, Math.max(2, hMatch[1].length + 1));
        const hNode = document.createElement(`h${level}`);
        appendSafeInlineRuns(hNode, hMatch[2].trim());
        container.appendChild(hNode);
        i += 1;
        continue;
      }

      // Blockquote
      if (line.trimStart().startsWith("> ")) {
        const bq = document.createElement("blockquote");
        appendSafeInlineRuns(bq, line.trimStart().slice(2));
        container.appendChild(bq);
        i += 1;
        continue;
      }

      // Unordered List
      if (/^\s*[-*•]\s+/.test(line)) {
        const ul = document.createElement("ul");
        while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
          const li = document.createElement("li");
          appendSafeInlineRuns(li, lines[i].replace(/^\s*[-*•]\s+/, ""));
          ul.appendChild(li);
          i += 1;
        }
        container.appendChild(ul);
        continue;
      }

      // Ordered List
      if (/^\s*\d+\.\s+/.test(line)) {
        const ol = document.createElement("ol");
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          const li = document.createElement("li");
          appendSafeInlineRuns(li, lines[i].replace(/^\s*\d+\.\s+/, ""));
          ol.appendChild(li);
          i += 1;
        }
        container.appendChild(ol);
        continue;
      }

      // Paragraph
      const p = document.createElement("p");
      appendSafeInlineRuns(p, line);
      container.appendChild(p);
      i += 1;
    }

    return container;
  }

  function appendChatMessage(role, content, metaLabel = "", pendingSpillover = null) {
    const welcome = el("welcome-panel");
    if (welcome) welcome.classList.add("hidden");

    const stream = el("chat-stream");
    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const meta = document.createElement("div");
    meta.className = "msg-meta";
    const who = document.createElement("span");
    who.textContent = role === "user" ? "You" : `Bud_Genius ${metaLabel ? `• ${metaLabel}` : ""}`;
    meta.appendChild(who);

    if (role === "assistant") {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "copy-btn";
      copyBtn.textContent = "Copy reply";
      copyBtn.setAttribute("aria-label", "Copy assistant reply");
      copyBtn.addEventListener("click", () => copyToClipboard(content, copyBtn, "Copy reply"));
      meta.appendChild(copyBtn);
    }

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    if (role === "user") {
      bubble.textContent = String(content || "");
    } else {
      bubble.appendChild(buildSafeMarkdownFragment(content));
      if (pendingSpillover && pendingSpillover.spillover_id) {
        bubble.appendChild(buildHitlActionBar(pendingSpillover));
      }
    }

    row.appendChild(meta);
    row.appendChild(bubble);
    stream.appendChild(row);
    stream.scrollTop = stream.scrollHeight;
  }

  function buildHitlActionBar(pendingSpillover) {
    const bar = document.createElement("div");
    bar.className = "hitl-action-bar";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Paid API spillover approval controls");
    const sid = String(pendingSpillover.spillover_id || "");

    const choices = [
      { label: "Use Paid APK (This Turn Only)", decision: "approve_paid_once", cls: "btn-hitl-paid" },
      { label: "Answer Free on Local Gemma ($0.00)", decision: "use_local_free", cls: "btn-hitl-free" },
      { label: "Stay Free (Cancel)", decision: "cancel", cls: "btn-hitl-cancel" },
    ];

    choices.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = item.cls;
      btn.textContent = item.label;
      btn.setAttribute("aria-label", item.label);
      btn.addEventListener("click", () => submitHitlDecision(sid, item.decision, bar));
      bar.appendChild(btn);
    });
    return bar;
  }

  async function submitHitlDecision(spilloverId, decision, barNode) {
    if (state.busy || !hasBridge()) return;
    if (barNode) {
      Array.from(barNode.querySelectorAll("button")).forEach((b) => {
        b.disabled = true;
      });
    }
    setBusyState(true, "Applying HITL quota choice...");
    try {
      const res = await callBridge("resolve_paid_spillover", spilloverId, decision);
      if (!res || !res.accepted) {
        setBusyState(false);
        appendChatMessage("assistant", `🛑 ${res && res.error ? res.error : "HITL choice rejected."}`);
        return;
      }
      state.activeJobId = res.job_id;
      pollActiveJob(res.job_id);
    } catch (err) {
      setBusyState(false);
      appendChatMessage("assistant", `⚠️ HITL communication error: ${err.message || err}`);
    }
  }

  function setBusyState(busy, stageText = "Routing directive...") {
    state.busy = busy;
    const progRow = el("progress-bar-row");
    const stageEl = el("progress-stage-text");
    const elapsedEl = el("progress-elapsed-text");
    const sendBtn = el("btn-send");

    if (sendBtn) sendBtn.disabled = busy;
    if (stageEl) stageEl.textContent = stageText;

    if (busy) {
      if (progRow) progRow.classList.remove("hidden");
      state.jobStartMs = performance.now();
      clearInterval(state.elapsedTimer);
      state.elapsedTimer = setInterval(() => {
        const ms = Math.round(performance.now() - state.jobStartMs);
        if (elapsedEl) {
          elapsedEl.textContent = ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
        }
      }, 150);
    } else {
      clearInterval(state.elapsedTimer);
      clearTimeout(state.pollTimer);
      if (progRow) progRow.classList.add("hidden");
    }
  }

  function renderAttachments() {
    const strip = el("attachment-strip");
    if (!strip) return;
    strip.textContent = "";
    if (!state.attachments.length) {
      strip.classList.add("hidden");
      return;
    }
    strip.classList.remove("hidden");
    state.attachments.forEach((filePath, idx) => {
      const chip = document.createElement("span");
      chip.className = "att-chip";
      const base = filePath.split(/[\\/]/).pop() || filePath;
      const lbl = document.createElement("span");
      lbl.textContent = `@${base}`;
      lbl.title = filePath;

      const rm = document.createElement("button");
      rm.type = "button";
      rm.className = "att-remove";
      rm.textContent = "✕";
      rm.setAttribute("aria-label", `Remove attachment ${base}`);
      rm.addEventListener("click", () => {
        state.attachments.splice(idx, 1);
        renderAttachments();
      });

      chip.appendChild(lbl);
      chip.appendChild(rm);
      strip.appendChild(chip);
    });
  }

  function updateBootstrapPills(boot) {
    if (!boot) return;
    const modelPill = el("pill-model");
    const quotaPill = el("pill-quota");
    const adkPill = el("pill-adk");
    const drivePill = el("pill-drive");
    const mobPill = el("pill-mobile");
    const kernelPill = el("pill-kernel");
    const regLbl = el("registry-summary-lbl");

    if (modelPill) modelPill.textContent = `Model: ${boot.active_model || "gemini-3.5-flash-lite"}`;
    if (quotaPill && boot.quota_status) {
      const qs = boot.quota_status;
      quotaPill.textContent = qs.pill_label || "Quota: Free Primary ($0.00)";
      quotaPill.classList.toggle("healthy", Boolean(qs.healthy));
      quotaPill.classList.toggle("warn", !qs.healthy);
    }
    if (adkPill) {
      const req = boot.adk_mode || "adk";
      const eff = boot.effective_adk_mode || req;
      adkPill.textContent = req === eff ? `ADK: ${req}` : `ADK: ${req} (${eff})`;
    }
    if (drivePill && boot.drive_partition) {
      const dp = boot.drive_partition;
      const usedGib = Number(dp.current_usage_gib || 0).toFixed(2);
      const capGib = Number(dp.ceiling_gib || 500).toFixed(0);
      drivePill.textContent = dp.mounted ? `Drive: ${usedGib} / ${capGib} GiB` : `Drive: Local WAL (${capGib} GiB Cap)`;
      drivePill.classList.toggle("healthy", Boolean(dp.mounted));
    }
    if (mobPill && boot.mobile_sync) {
      const pend = Number(boot.mobile_sync.pending_ops_count || 0);
      mobPill.textContent = pend > 0 ? `Mobile: ${pend} Queued` : "Mobile: Synced";
    }
    if (kernelPill && boot.kernel_integrity) {
      const ok = Boolean(boot.kernel_integrity.verified);
      kernelPill.textContent = ok ? "DEF-02 Verified" : "DEF-02 Alert";
      kernelPill.classList.toggle("healthy", ok);
    }
    if (regLbl) {
      regLbl.textContent = `${boot.tools_count || 102} MCP Tools • ${boot.skills_count || 102} Skills`;
    }

    const modelSel = el("cfg-model");
    if (modelSel && Array.isArray(boot.selectable_models)) {
      modelSel.textContent = "";
      boot.selectable_models.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        if (m === boot.active_model) opt.selected = true;
        modelSel.appendChild(opt);
      });
    }
  }

  function applyMobileSyncUI(syncRes) {
    if (!syncRes) return;
    const projTxt = el("project-continuity-text");
    const subTxt = el("mobile-sync-detail");
    const drivePill = el("pill-drive");
    const mobPill = el("pill-mobile");

    if (projTxt && syncRes.project_pill) projTxt.textContent = syncRes.project_pill;
    if (subTxt && syncRes.drive_pill) subTxt.textContent = syncRes.drive_pill;
    if (drivePill && syncRes.drive_pill) {
      drivePill.textContent = syncRes.mounted ? syncRes.drive_pill : "Drive: Local WAL (500 GiB Cap)";
      drivePill.classList.toggle("healthy", Boolean(syncRes.mounted));
    }
    if (mobPill) {
      const recN = Number(syncRes.reconciled_count || 0);
      mobPill.textContent = recN > 0 ? `Mobile: +${recN} Reconciled` : "Mobile: Synced";
      mobPill.classList.add("healthy");
    }
  }

  function finalizeJob(job) {
    if (!job || job.job_id !== state.activeJobId) return;
    if (job.status === "running") {
      const stageEl = el("progress-stage-text");
      if (stageEl && job.stage) stageEl.textContent = job.stage;
      return;
    }
    state.activeJobId = "";
    setBusyState(false);
    const elapsedMs = Number(job.elapsed_ms || 0);
    const timeTag = elapsedMs >= 1000 ? `${(elapsedMs / 1000).toFixed(2)} s` : `${Math.round(elapsedMs)} ms`;
    const isHitl = job.status === "awaiting_paid_hitl";
    const metaTag = isHitl ? `HITL Safeguard • ${timeTag}` : `${job.model || "Gemini"} • ${timeTag}`;
    appendChatMessage(
      "assistant",
      job.result || "(No output returned.)",
      metaTag,
      isHitl ? job.pending_spillover : null
    );
    if (hasBridge()) {
      callBridge("get_bootstrap_state").then(updateBootstrapPills).catch(() => {});
    }
  }

  async function pollActiveJob(jobId) {
    if (!jobId || jobId !== state.activeJobId) return;
    try {
      const snap = await callBridge("poll_job", jobId);
      if (snap && snap.found) {
        if (snap.status !== "running") {
          finalizeJob(snap);
          return;
        }
        const stageEl = el("progress-stage-text");
        if (stageEl && snap.stage) stageEl.textContent = snap.stage;
      }
    } catch (_) {
      // Keep polling gently if bridge call was transiently busy
    }
    if (state.activeJobId === jobId) {
      state.pollTimer = setTimeout(() => pollActiveJob(jobId), 260);
    }
  }

  async function submitPrompt(explicitText = null) {
    if (state.busy) return;
    const input = el("prompt-input");
    const promptText = explicitText !== null ? String(explicitText).trim() : String(input ? input.value : "").trim();
    const attached = state.attachments.slice();
    if (!promptText && !attached.length) return;

    const displayUser = attached.length
      ? `${attached.map((p) => `@${p.split(/[\\/]/).pop() || p}`).join(" ")}\n${promptText}`.trim()
      : promptText;
    appendChatMessage("user", displayUser);

    if (explicitText === null && input) {
      input.value = "";
      input.rows = 1;
    }
    state.attachments = [];
    renderAttachments();

    if (!hasBridge()) {
      appendChatMessage("assistant", "Python WebView2 bridge is initializing. Please retry in a moment.");
      return;
    }

    setBusyState(true, "Routing directive...");
    try {
      const res = await callBridge("send_directive", promptText, attached);
      if (!res || !res.accepted) {
        setBusyState(false);
        appendChatMessage("assistant", `🛑 ${res && res.error ? res.error : "Directive rejected."}`);
        return;
      }
      state.activeJobId = res.job_id;
      pollActiveJob(res.job_id);
    } catch (err) {
      setBusyState(false);
      appendChatMessage("assistant", `⚠️ Bridge communication error: ${err.message || err}`);
    }
  }

  async function openSettingsModal() {
    const backdrop = el("settings-backdrop");
    const feedback = el("settings-save-feedback");
    if (feedback) feedback.textContent = "";
    if (backdrop) backdrop.classList.remove("hidden");
    if (!hasBridge()) return;
    try {
      const cfg = await callBridge("get_settings");
      if (cfg) {
        if (el("cfg-model") && cfg.llm_engine) el("cfg-model").value = cfg.llm_engine;
        if (el("cfg-adk-mode") && cfg.adk_mode) el("cfg-adk-mode").value = cfg.adk_mode;
        if (el("cfg-paid-policy") && cfg.paid_spillover_policy) el("cfg-paid-policy").value = cfg.paid_spillover_policy;
        if (el("cfg-tier0-ollama")) el("cfg-tier0-ollama").checked = Boolean(cfg.tier0_local_background);
        if (el("cfg-output-root")) el("cfg-output-root").value = cfg.tool_output_root || "";
        if (el("cfg-drive-dir")) el("cfg-drive-dir").value = cfg.gdrive_partition_dir || "";
        if (el("cfg-free-api-key")) {
          el("cfg-free-api-key").value = "";
          el("cfg-free-api-key").placeholder = cfg.free_api_key_placeholder || "Paste unbilled Free-Tier AI Studio API key ($0.00)";
        }
        if (el("cfg-api-key")) {
          el("cfg-api-key").value = "";
          el("cfg-api-key").placeholder = cfg.api_key_placeholder || "Paste Paid Gemini API key (optional • HITL-gated)";
        }
      }
    } catch (_) {}
  }

  function closeSettingsModal() {
    const backdrop = el("settings-backdrop");
    if (backdrop) backdrop.classList.add("hidden");
  }

  async function initializeFromBridge() {
    if (state.bootstrapped || !hasBridge()) return;
    state.bootstrapped = true;
    try {
      const boot = await callBridge("get_bootstrap_state");
      updateBootstrapPills(boot);
    } catch (_) {}
    try {
      const syncRes = await callBridge("trigger_mobile_sync");
      applyMobileSyncUI(syncRes);
    } catch (_) {}
  }

  function wireEvents() {
    applyResponsiveBreakpoint();
    window.addEventListener("resize", applyResponsiveBreakpoint);

    window.addEventListener("budgenius:job", (ev) => {
      if (ev && ev.detail) finalizeJob(ev.detail);
    });

    const toggleBtn = el("btn-toggle-sidebar");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        const sb = el("sidebar");
        if (!sb) return;
        const isCollapsed = sb.classList.toggle("collapsed");
        toggleBtn.setAttribute("aria-expanded", String(!isCollapsed));
      });
    }

    const newChatBtn = el("btn-new-chat");
    if (newChatBtn) {
      newChatBtn.addEventListener("click", async () => {
        const stream = el("chat-stream");
        const welcome = el("welcome-panel");
        if (stream) {
          Array.from(stream.querySelectorAll(".msg-row")).forEach((n) => n.remove());
        }
        if (welcome) welcome.classList.remove("hidden");
        if (hasBridge()) {
          try {
            await callBridge("new_chat");
          } catch (_) {}
        }
      });
    }

    const syncBtn = el("btn-sidebar-sync");
    if (syncBtn) {
      syncBtn.addEventListener("click", async () => {
        if (!hasBridge()) return;
        syncBtn.disabled = true;
        syncBtn.textContent = "↻ Syncing...";
        try {
          const syncRes = await callBridge("trigger_mobile_sync");
          applyMobileSyncUI(syncRes);
        } finally {
          syncBtn.disabled = false;
          syncBtn.textContent = "↻ Reconcile Mobile Sync";
        }
      });
    }

    document.querySelectorAll(".slash-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const cmd = chip.getAttribute("data-command");
        if (cmd) submitPrompt(cmd);
      });
    });

    document.querySelectorAll(".starter-card").forEach((card) => {
      card.addEventListener("click", () => {
        const prm = card.getAttribute("data-prompt");
        if (prm) submitPrompt(prm);
      });
    });

    const attachBtn = el("btn-attach-file");
    if (attachBtn) {
      attachBtn.addEventListener("click", async () => {
        if (!hasBridge()) return;
        try {
          const chosen = await callBridge("pick_local_file");
          if (chosen && typeof chosen === "string" && !state.attachments.includes(chosen)) {
            state.attachments.push(chosen);
            renderAttachments();
          }
        } catch (err) {
          appendChatMessage("assistant", `🛑 Attachment blocked by Hard-Rail SEC-02: ${err.message || err}`);
        }
      });
    }

    const input = el("prompt-input");
    if (input) {
      input.addEventListener("input", () => {
        const lineCount = (input.value.match(/\n/g) || []).length + 1;
        input.rows = Math.min(6, Math.max(1, lineCount));
      });
      input.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && !ev.shiftKey) {
          ev.preventDefault();
          submitPrompt();
        }
      });
    }

    const form = el("composer-form");
    if (form) {
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        submitPrompt();
      });
    }

    [el("btn-open-settings-top"), el("btn-open-settings-side"), el("pill-model"), el("pill-quota")].forEach((btn) => {
      if (btn) btn.addEventListener("click", openSettingsModal);
    });
    if (el("btn-close-settings")) {
      el("btn-close-settings").addEventListener("click", closeSettingsModal);
    }
    const backdrop = el("settings-backdrop");
    if (backdrop) {
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) closeSettingsModal();
      });
    }

    const settingsForm = el("settings-form");
    if (settingsForm) {
      settingsForm.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (!hasBridge()) return;
        const payload = {
          llm_engine: el("cfg-model") ? el("cfg-model").value : "gemini-3.5-flash-lite",
          adk_mode: el("cfg-adk-mode") ? el("cfg-adk-mode").value : "adk",
          paid_spillover_policy: el("cfg-paid-policy") ? el("cfg-paid-policy").value : "hitl_per_turn",
          tier0_local_background: el("cfg-tier0-ollama") ? el("cfg-tier0-ollama").checked : true,
          gemini_free_api_key: el("cfg-free-api-key") ? el("cfg-free-api-key").value : "",
          gemini_paid_api_key: el("cfg-api-key") ? el("cfg-api-key").value : "",
          tool_output_root: el("cfg-output-root") ? el("cfg-output-root").value : "",
          gdrive_partition_dir: el("cfg-drive-dir") ? el("cfg-drive-dir").value : "",
        };
        const saved = await callBridge("save_settings", payload);
        if (el("cfg-free-api-key")) el("cfg-free-api-key").value = "";
        if (el("cfg-api-key")) el("cfg-api-key").value = "";
        if (el("settings-save-feedback")) {
          el("settings-save-feedback").textContent = saved && saved.saved ? "Saved ✓" : "Save error";
        }
        const boot = await callBridge("get_bootstrap_state");
        updateBootstrapPills(boot);
      });
    }

    const docBtn = el("btn-run-doctor");
    if (docBtn) {
      docBtn.addEventListener("click", async () => {
        if (!hasBridge()) return;
        const outPre = el("doctor-output");
        docBtn.disabled = true;
        if (outPre) outPre.textContent = "Running live capability & Hard-Rail kernel Doctor...";
        try {
          const res = await callBridge("run_doctor");
          if (outPre) {
            outPre.textContent = `${res.markdown || ""}\n\n(Completed in ${res.elapsed_ms || 0} ms)`.trim();
          }
        } catch (err) {
          if (outPre) outPre.textContent = `Doctor error: ${err.message || err}`;
        } finally {
          docBtn.disabled = false;
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    wireEvents();
    initializeFromBridge();
  });
  window.addEventListener("pywebviewready", () => {
    initializeFromBridge();
  });
})();
