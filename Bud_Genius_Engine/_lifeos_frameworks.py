"""
Bud_Genius 2.0 — Extracted LifeOS Cognitive Frameworks & Blueprints (`_lifeos_frameworks.py`)
Companion helper module for `lifeos_cherrypick.py` (`C-10` modularization) encapsulating the 6
Pure-Gemini cognitive frameworks (`first_principles`, `red_team`, `council`, `extract_wisdom`,
`root_cause_analysis`, `systems_thinking`), `SEC-02`/`DEF-03` source ingestion, and skill metadata.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict

try:
    from .runtime_security_shields import assert_path_not_secret_or_restricted, get_budgenius_logger
    from .untrusted_ingress_guard import frame_untrusted_payload
except ImportError:
    from runtime_security_shields import assert_path_not_secret_or_restricted, get_budgenius_logger  # type: ignore
    from untrusted_ingress_guard import frame_untrusted_payload  # type: ignore

_FW_LOGGER = get_budgenius_logger("lifeos_frameworks")

_COGNITIVE_FRAMEWORK_SPECS: Dict[str, Dict[str, str]] = {
    "first_principles": {
        "title": "First-Principles Deconstruction & Reconstruction",
        "system": (
            "You are Bud_Genius executing the First-Principles Reasoning framework (Hard-Rail compliant, Pure Gemini). "
            "DO NOT SHOW YOUR WORK. Deliver crisp final synthesis in three parts:\n"
            "1. **Irreducible Function & Parts Breakdown**: state the true outcome independent of current mechanisms.\n"
            "2. **Constraint Classification Table**: classify each element strictly as `HARD` (physics/math/immutable law), "
            "`SOFT` (policy/convention/choice), or `ASSUMPTION` (unvalidated belief) with evidence.\n"
            "3. **Reconstructed Solution**: rebuild the optimal approach from HARD constraints alone and name the single "
            "inherited assumption that was limiting the current approach."
        ),
    },
    "red_team": {
        "title": "Adversarial Red-Team & Stress-Test Analysis",
        "system": (
            "You are Bud_Genius executing Adversarial Red-Team Analysis under Hard-Rail Rules 4-6 (defensive argument/design critique only). "
            "DO NOT SHOW YOUR WORK. Deliver crisp final synthesis:\n"
            "1. **Load-Bearing Atomic Claims**: extract the core claims the plan/idea depends on.\n"
            "2. **Severity-Ranked Vulnerabilities** (Critical / High / Medium): attack each load-bearing claim from distinct adversarial angles "
            "(technical, economic, operational, strategic) — discard nitpicks.\n"
            "3. **Steelman vs. Strongest Counter-Argument**: sharpest case for and against.\n"
            "4. **Constraint-Compliant Remediation**: concrete fixes respecting all legal, IP, and Hard-Rail invariants."
        ),
    },
    "council": {
        "title": "Multi-Perspective Specialist Council Debate",
        "system": (
            "You are Bud_Genius convening a 4-member topic-specific Specialist Council. DO NOT SHOW YOUR WORK. "
            "Create 4 named, topic-specific expert roles with genuinely opposing priorities (e.g., Systems Architect, Risk/Hard-Rail Governor, "
            "Product/Operator Pragmatist, Contrarian Strategist). Show concise high-friction exchanges where experts directly challenge each other's claims, "
            "then close with an actionable **Council Verdict** (`PROCEED` / `RECONSIDER` / `ESCALATE`) that explicitly names unresolved trade-offs."
        ),
    },
    "extract_wisdom": {
        "title": "Content-Adaptive Wisdom & High-Alpha Extraction",
        "system": (
            "You are Bud_Genius executing Content-Adaptive Wisdom Extraction. DO NOT SHOW YOUR WORK. "
            "Extract strictly from the supplied content (never invent claims). Build sections tailored to what the material actually contains, "
            "MUST include a **Contrarian / Non-Consensus Takes** section if present in the source, an **If You Only Have 2 Minutes** ranked list, "
            "and a **One-Sentence Takeaway**. If the caller requested Alpha mode (`alpha` / `ea`), return N short, ranked, net-new highest-alpha bullets."
        ),
    },
    "root_cause_analysis": {
        "title": "Blameless Root Cause Analysis (RCA & Postmortem)",
        "system": (
            "You are Bud_Genius executing Blameless Root Cause Analysis aligned with Hard-Rail Pillar II (50% Non-Zero Diagnostic Floor & ASRS Near-Miss learning). "
            "DO NOT SHOW YOUR WORK. Select the best-fit causal method (Five Whys, Fishbone/Ishikawa, Fault Tree, Kepner-Tregoe Is/Is-Not, or Blameless Postmortem). "
            "Separate verified evidence from hypotheses/gaps, identify systemic contributing factors (never blame an individual), and specify corrective actions "
            "that prevent the entire failure class."
        ),
    },
    "systems_thinking": {
        "title": "Systems Thinking, Feedback Loops & Leverage Points",
        "system": (
            "You are Bud_Genius executing Systems Thinking structural analysis. DO NOT SHOW YOUR WORK. "
            "Analyze the recurring behavior through the structure generating it:\n"
            "1. **Iceberg Layers**: Events -> Patterns -> Underlying Structure -> Mental Models.\n"
            "2. **Causal Feedback Loops**: Reinforcing (R) and Balancing (B) loops plus time delays.\n"
            "3. **Systems Archetype**: identify matching structural archetype (e.g., Fixes That Fail, Shifting the Burden, Limits to Growth) if supported.\n"
            "4. **Meadows Leverage Point & Second-Order Effects**: highest feasible intervention, traced through at least one round of its own feedback."
        ),
    },
}


def _resolve_optional_source_content(raw_input: str) -> str:
    """If the prompt references an existing local file path or YouTube URL, safely screens (`SEC-02`)
    and frames (`DEF-03`) its text."""
    text = (raw_input or "").strip()
    if not text:
        return ""
    for tok in re.findall(r'@([^\s"\'<>|*?]+)', text):
        assert_path_not_secret_or_restricted(tok.rstrip(",;)"), mode="read")
    for sec_cand in re.findall(
        r'(?:[A-Za-z]:[\\/][^\s"\'<>|*?]+|\b(?:credentials\.json|application_default_credentials\.json|daemon_control\.token|mesh_gateway\.token|\.provenance_hmac\.key|id_rsa|id_ed25519)\b|(?:^|(?<=[\s@"\'/\\]))\.env(?:\.[A-Za-z0-9_\-]+)?\b)',
        text,
    ):
        assert_path_not_secret_or_restricted(sec_cand.rstrip(",;)"), mode="read")

    m_path = re.search(
        r'@?((?:[A-Za-z]:[\\/]|(?:\.{1,2}[\\/])?[A-Za-z0-9_\-./\\]*?)[^\s"\'<>|*?]+?\.(?:md|txt|py|json|csv|log|html|env|token|key|pem))',
        text,
    )
    if m_path:
        cand = m_path.group(1).strip()
        assert_path_not_secret_or_restricted(cand, mode="read")
        if os.path.isfile(cand):
            try:
                with open(cand, "r", encoding="utf-8", errors="ignore") as cf:
                    content = cf.read(24000)
                framed_file, _, _ = frame_untrusted_payload(
                    content,
                    source=f"cognitive_source_file:{os.path.basename(cand)}",
                )
                return f"{text}\n\n[ATTACHED SOURCE FILE: {os.path.basename(cand)}]\n{framed_file}"
            except OSError as file_err:
                _FW_LOGGER.debug("Optional cognitive source file read skipped for '%s': %s", cand, file_err)

    yt_m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})", text)
    if yt_m:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            vid = yt_m.group(1)
            api = YouTubeTranscriptApi()
            fetched = api.fetch(vid) if hasattr(api, "fetch") else YouTubeTranscriptApi.get_transcript(vid)
            snippets = [getattr(s, "text", None) or (s.get("text") if isinstance(s, dict) else "") for s in fetched]
            transcript = " ".join(s for s in snippets if s)[:24000]
            if transcript:
                framed_yt, _, _ = frame_untrusted_payload(transcript, source=f"youtube_transcript:{vid}")
                return f"{text}\n\n[YOUTUBE TRANSCRIPT: {vid}]\n{framed_yt}"
        except Exception as yt_err:
            _FW_LOGGER.debug("YouTube transcript enrichment skipped for '%s': %s", yt_m.group(1), yt_err)
    return text


def _offline_structured_fallback(framework: str, title: str, subject: str, depth: str) -> str:
    """Honest 50%-80% Diagnostic Floor structured scaffold when Gemini API is unavailable/offline."""
    clean_sub = (subject or "Unspecified subject").strip()[:300]
    scaffolds = {
        "first_principles": (
            f"1. **Irreducible Function**: Define the bare outcome `{clean_sub}` must deliver independent of legacy tooling.\n"
            f"2. **Constraint Split**: Separate `HARD` (physics/math/legal Hard-Rail limits) from `SOFT` (conventions/vendor defaults) and `ASSUMPTION` (untested beliefs).\n"
            f"3. **Reconstruction**: Design minimal path from `HARD` constraints only and test against current baseline."
        ),
        "red_team": (
            f"1. **Atomic Claims**: Enumerate load-bearing assumptions inside `{clean_sub}`.\n"
            f"2. **Adversarial Vectors**: Stress-test technical failure modes, cost/resource ceilings, security trust boundaries, and operational drift.\n"
            f"3. **Steelman vs. Counter-Argument**: Formulate strongest defense and sharpest falsifier, then attach Hard-Rail-safe remediations."
        ),
        "council": (
            f"1. **Panel**: Systems Architect · Hard-Rail Risk Governor · Operator Pragmatist · Contrarian Strategist debating `{clean_sub}`.\n"
            f"2. **Decision Axes**: Reliability vs. velocity, local sovereignty vs. external dependency, reversible vs. irreversible blast radius.\n"
            f"3. **Next Verdict Gate**: Supply concrete constraints or enable live Gemini API key for full multi-round synthesis."
        ),
        "extract_wisdom": (
            f"1. **Target Material**: `{clean_sub}` (depth=`{depth}`).\n"
            f"2. **Extraction Slots**: Core Thesis · Content-Adaptive Insights · Contrarian Takes · 2-Minute Actionable Takeaways · References.\n"
            f"3. **Offline Notice**: Configure `GEMINI_API_KEY` or run local Ollama/Mesh Gateway for automated full-text distillation."
        ),
        "root_cause_analysis": (
            f"1. **Incident Target**: `{clean_sub}` (Blameless Pillar II RCA).\n"
            f"2. **Causal Method**: Apply Five Whys / Fishbone / Kepner-Tregoe Is-vs-Is-Not against verified logs only.\n"
            f"3. **Systemic Fixes**: Separate confirmed facts from hypotheses; record failure signature to ASRS / `SHARD-03`."
        ),
        "systems_thinking": (
            f"1. **System Target**: `{clean_sub}`.\n"
            f"2. **Structure Map**: Iceberg (Events -> Patterns -> Structure -> Mental Models) + Reinforcing/Balancing feedback loops & delays.\n"
            f"3. **Meadows Leverage**: Target highest feasible structural rule/feedback change and trace second-order side effects."
        ),
    }
    return (
        f"**{title} (Offline Structured Blueprint — 80.0% Safe Diagnostic Mode)**\n"
        f"{scaffolds.get(framework, scaffolds['first_principles'])}\n"
        f"• _Live Gemini synthesis was unavailable on this call; structure preserved cleanly under Hard-Rail Rule 4 / Diagnostic Floor._"
    )


def run_cognitive_framework_impl(
    framework: str,
    subject: str,
    depth: str,
    alpha_count: int,
    *,
    llm_runner: Callable[..., Any],
    handover_recorder: Callable[[str, str, str], Any],
) -> str:
    fw_raw = (framework or "first_principles").strip().lower().replace("-", "_").replace(" ", "_")
    alpha_mode = fw_raw in ("extract_alpha", "alpha", "ea")
    aliases = {
        "fp": "first_principles",
        "firstprinciples": "first_principles",
        "redteam": "red_team",
        "debate": "council",
        "ew": "extract_wisdom",
        "extractwisdom": "extract_wisdom",
        "extract_alpha": "extract_wisdom",
        "alpha": "extract_wisdom",
        "ea": "extract_wisdom",
        "rca": "root_cause_analysis",
        "postmortem": "root_cause_analysis",
        "five_whys": "root_cause_analysis",
        "systems": "systems_thinking",
        "systemsthinking": "systems_thinking",
    }
    fw = aliases.get(fw_raw, fw_raw)
    if fw not in _COGNITIVE_FRAMEWORK_SPECS:
        fw = "first_principles"

    spec = _COGNITIVE_FRAMEWORK_SPECS[fw]
    enriched_subject = _resolve_optional_source_content(subject)
    if not enriched_subject:
        return f"**{spec['title']}**: Please provide a topic, plan, incident, `@filepath`, or URL to analyze."

    depth_clean = (depth or "standard").strip().lower()
    if depth_clean not in ("quick", "standard", "deep"):
        depth_clean = "standard"

    extra_mode = f"Return exactly the top {max(3, min(30, int(alpha_count)))} highest-alpha net-new ideas as crisp ranked bullets." if alpha_mode else f"Depth: {depth_clean}."
    combined_prompt = (
        f"[SYSTEM DIRECTIVE]\n{spec['system']}\n\n"
        f"[TASK]\nFramework: {spec['title']}\n"
        f"Mode: {extra_mode}\n"
        f"Subject / Material:\n{enriched_subject}"
    )

    llm_reply = llm_runner(prompt=combined_prompt, thinking=(depth_clean == "deep"))
    if llm_reply:
        out = f"**{spec['title']}** _(Pure-Gemini • `{depth_clean}`)_\n\n{llm_reply}"
    else:
        out = _offline_structured_fallback(fw, spec["title"], subject, depth_clean)

    handover_recorder(f"{fw}: {subject[:80]}", "execute_cognitive_framework", out)
    return out


LIFEOS_CHERRYPICK_SKILLS: Dict[str, Dict[str, Any]] = {
    "telos-personal-context-spine": {
        "title": "TELOS Personal Context & Current->Ideal State Spine (SIP-10 Mirrored)",
        "category": "Personal Alignment & Strategic Telemetry (LifeOS Cherry-Pick)",
        "summary": "Tracks Current State -> Ideal State across 7 life/work dimensions, Mission, Problems->Goals->Strategies->Projects chains, and personal risk registers with timestamped pre-write backups, changelog, data-sovereignty guard, and live SIP-10 Shard (Shard_1/Shard_2/Shard_7) sync.",
        "commands": ["manage_telos_profile", "/telos"],
    },
    "bud-genius-doctor-and-conflict-scanner": {
        "title": "Bud_Genius Live Doctor, Conflict Scanner & Reversible Quarantine",
        "category": "System Resilience & Self-Diagnostics (LifeOS Cherry-Pick)",
        "summary": "Honest live capability & degradation scorecard with persistent decline registry (/doctor), read-only skill/tool/Pure-Gemini/kernel conflict audit (/scan-conflicts), and move-never-delete reversible quarantine (quarantine_remove_asset).",
        "commands": ["run_bud_genius_doctor", "scan_bud_genius_conflicts", "quarantine_remove_asset", "/doctor", "/scan-conflicts"],
    },
    "estate-defensive-threat-model": {
        "title": "Defensive Estate Threat Model & Scored Risk Register",
        "category": "Resilient Intelligence & Security Governance (LifeOS Cherry-Pick)",
        "summary": "Non-offensive threat modeling of Bud_Genius sensitive data maps, agent prompt-injection surfaces, and Likelihood x Impact (1-25) risk registers stored outside workspace/skills with automatic credential redaction.",
        "commands": ["manage_estate_threat_model", "/threatmodel"],
    },
    "first-principles-reasoning-engine": {
        "title": "First-Principles Deconstruction & Reconstruction (Pure-Gemini)",
        "category": "Doctoral Cognitive Frameworks (LifeOS Cherry-Pick)",
        "summary": "Deconstructs problems to irreducible outcomes, separates HARD constraints from SOFT conventions and unvalidated ASSUMPTIONS, and reconstructs optimal solutions from fundamentals alone.",
        "commands": ["execute_cognitive_framework", "/firstprinciples"],
    },
    "adversarial-redteam-and-council": {
        "title": "Adversarial Red-Team Stress-Testing & 4-Expert Council Debate",
        "category": "Doctoral Cognitive Frameworks (LifeOS Cherry-Pick)",
        "summary": "Attacks load-bearing atomic claims with severity-ranked findings + Steelman/Counter-Argument (/redteam), or convenes 4 opposing topic-briefed specialist personas for high-friction decision synthesis (/council).",
        "commands": ["execute_cognitive_framework", "/redteam", "/council"],
    },
    "extract-wisdom-and-alpha": {
        "title": "Content-Adaptive Wisdom & High-Alpha Distillation (Docs/YouTube/Text)",
        "category": "Doctoral Cognitive Frameworks (LifeOS Cherry-Pick)",
        "summary": "Builds dynamic insight sections around source content with mandatory contrarian takes, 2-minute takeaways (/extractwisdom, /ew), and ranked net-new highest-alpha bullets (/ea).",
        "commands": ["execute_cognitive_framework", "/extractwisdom", "/ew", "/ea"],
    },
    "blameless-rca-and-systems-thinking": {
        "title": "Blameless Root Cause Analysis (RCA) & Systems Thinking Leverage",
        "category": "Doctoral Cognitive Frameworks (LifeOS Cherry-Pick)",
        "summary": "Structured Five Whys / Fishbone / Fault Tree / Kepner-Tregoe blameless postmortems (/rca) paired with Iceberg, Causal Loop feedback diagrams, archetype matching, and Meadows Leverage Points (/systemsthinking).",
        "commands": ["execute_cognitive_framework", "/rca", "/systemsthinking"],
    },
}
