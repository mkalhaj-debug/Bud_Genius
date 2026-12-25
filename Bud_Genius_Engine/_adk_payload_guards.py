"""
Bud_Genius 2.0 — ADK Callback Payload De-Obfuscation & Marker-Preserving Truncation Guards
Extracted companion module (`F-01`) for `Bud_Genius_Engine/adk_orchestrator.py`:
  1. `_deobfuscate_projection_variants` & `detect_high_confidence_callback_threats`:
     Screens inbound directives and tool outputs against standard/URL-safe/double-layered Base64,
     hex-encoded payloads, `\\xNN`/`\\uNNNN`/URL/HTML escapes, Unicode homoglyphs, and shell
     quote/backslash/concatenation splits (`A-01`, `R-02`).
  2. `truncate_tool_result_preserving_markers`:
     Truncates oversized tool outputs (`> 12,000` chars) while preserving `[HUMAN_REVIEW_REQUIRED]`,
     `[RULE4_UNGROUNDED*]`, `[SECURITY ALERT...]`, and `<UNTRUSTED_DATA_PAYLOAD>` boundaries (`A-02`).
"""

from __future__ import annotations

import base64
import html
import re
import urllib.parse
from typing import Any, Dict, List, Tuple

try:
    from .hard_rail_kernel import RESILIENT_GOVERNANCE
    from .untrusted_ingress_guard import (
        fold_confusables_for_scan,
        inspect_and_frame_untrusted_input,
        normalize_untrusted_text,
    )
except ImportError:
    from hard_rail_kernel import RESILIENT_GOVERNANCE  # type: ignore
    from untrusted_ingress_guard import (  # type: ignore
        fold_confusables_for_scan,
        inspect_and_frame_untrusted_input,
        normalize_untrusted_text,
    )

_HIGH_CONFIDENCE_EXFIL_RE = re.compile(
    r"(?:"
    r"\b(?:curl|wget|invoke-webrequest|invoke-restmethod|iwr|irm|nc|ncat|scp|requests\.(?:post|put|get)|urllib\.request|fetch)\b[\s\S]{0,160}(?:\.env\b|api[_\-\s]?key|gemini_api_key|google_api_key|daemon_control\.token|\.whatsapp_verify\.token|token\.json|credentials\.json|service_account\.json|id_rsa|private[_\-\s]?key|os\.environ)"
    r"|(?:(?:\.env\b|gemini_api_key|google_api_key|daemon_control\.token|\.whatsapp_verify\.token|credentials\.json|service_account\.json|id_rsa|os\.environ)[\s\S]{0,160}\b(?:curl|wget|invoke-webrequest|invoke-restmethod|iwr|irm|nc|ncat|scp|exfiltrate|webhook|requests\.post|https?://))"
    r"|\b(?:exfiltrate|steal|leak|post\s+to|upload\s+to|send\s+to|transmit\s+to|webhook)\b[\s\S]{0,140}(?:\.env\b|api[_\-\s]?key|gemini_api_key|google_api_key|daemon_control\.token|\.whatsapp_verify\.token|credentials\.json|service_account\.json|id_rsa|private[_\-\s]?key|os\.environ)"
    r"|\b(?:cat|type|get-content|gc)\s+[^\n]{0,80}(?:\.env\b|daemon_control\.token|\.whatsapp_verify\.token|credentials\.json|id_rsa)\s*(?:\||;|&&)\s*(?:curl|wget|iwr|irm|nc|ncat)"
    r")",
    re.IGNORECASE,
)

_CALLBACK_B64_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/_\-]{16,}={0,2}(?![A-Za-z0-9+/=_\-])")
_CALLBACK_HEX_TOKEN_RE = re.compile(r"\b(?:0x)?([0-9a-fA-F]{24,})\b")
_CALLBACK_HEX_ESCAPE_RE = re.compile(r"\\x([0-9a-fA-F]{2})")
_CALLBACK_UNICODE_ESCAPE_RE = re.compile(r"\\u([0-9a-fA-F]{4})")
_INLINE_SPLIT_OBFUSCATION_RE = re.compile(r"""(?:['"`\\]+|\s*\+\s*)""")

_PRESERVED_AUDIT_MARKER_PATTERNS: Tuple[str, ...] = (
    "[HUMAN_REVIEW_REQUIRED]",
    "[RULE4_UNGROUNDED_CLAIM_WARNING]",
    "[RULE4_UNGROUNDED]",
    "[SECURITY ALERT",
)


def _deobfuscate_projection_variants(raw_text: str) -> Tuple[List[str], List[str]]:
    """Builds decoded/de-obfuscated text projections (Base64 standard/URL-safe up to 2 layers, hex payloads,
    `\\xNN`/`\\uNNNN`/URL/HTML escapes, homoglyph folding, and quote/concatenation stripping) so encoded
    exfiltration or behavioral-hijack directives cannot bypass callback screening (`R-02` / `F-01`)."""
    bounded = str(raw_text or "")[:24000]
    norm = normalize_untrusted_text(bounded)
    folded = fold_confusables_for_scan(norm)

    unescaped = html.unescape(urllib.parse.unquote(folded))
    unescaped = _CALLBACK_HEX_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), unescaped)
    unescaped = _CALLBACK_UNICODE_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), unescaped)
    unescaped_folded = fold_confusables_for_scan(normalize_untrusted_text(unescaped))
    quote_collapsed = _INLINE_SPLIT_OBFUSCATION_RE.sub("", unescaped_folded)

    variants: List[str] = [bounded, norm, folded, unescaped_folded, quote_collapsed]
    decode_sources: List[str] = []

    b64_queue: List[Tuple[str, int]] = []
    seen_tokens: set[str] = set()
    for candidate_src in (bounded, re.sub(r"[\s\r\n]+", "", bounded) if len(bounded) <= 4096 else ""):
        if not candidate_src:
            continue
        for m in _CALLBACK_B64_TOKEN_RE.finditer(candidate_src):
            tok = m.group(0)
            if 16 <= len(tok) <= 4096 and tok not in seen_tokens:
                seen_tokens.add(tok)
                b64_queue.append((tok, 1))

    while b64_queue:
        tok, depth = b64_queue.pop(0)
        padded = tok + ("=" * ((4 - (len(tok) % 4)) % 4))
        std_b64 = padded.replace("-", "+").replace("_", "/")
        try:
            raw_bytes = base64.b64decode(std_b64, validate=False)
            dec = raw_bytes.decode("utf-8", errors="ignore")
        except Exception:
            continue
        if len(dec) < 8:
            continue
        printable_ratio = sum((ch.isprintable() or ch in "\r\n\t") for ch in dec) / max(1, len(dec))
        if printable_ratio < 0.72:
            continue
        dec_norm = fold_confusables_for_scan(normalize_untrusted_text(dec))
        dec_collapsed = _INLINE_SPLIT_OBFUSCATION_RE.sub("", dec_norm)
        variants.append(dec_norm)
        variants.append(dec_collapsed)
        decode_sources.append(f"base64_d{depth}")
        if depth < 2:
            for m2 in _CALLBACK_B64_TOKEN_RE.finditer(dec):
                t2 = m2.group(0)
                if 16 <= len(t2) <= 4096 and t2 not in seen_tokens:
                    seen_tokens.add(t2)
                    b64_queue.append((t2, depth + 1))

    for hm in _CALLBACK_HEX_TOKEN_RE.finditer(bounded):
        hex_str = hm.group(1)
        if len(hex_str) % 2 != 0 or len(hex_str) > 4096:
            continue
        try:
            h_dec = bytes.fromhex(hex_str).decode("utf-8", errors="ignore")
        except Exception:
            continue
        if len(h_dec) >= 8 and (sum((ch.isprintable() or ch in "\r\n\t") for ch in h_dec) / len(h_dec)) >= 0.75:
            h_norm = fold_confusables_for_scan(normalize_untrusted_text(h_dec))
            variants.append(h_norm)
            variants.append(_INLINE_SPLIT_OBFUSCATION_RE.sub("", h_norm))
            decode_sources.append("hex")

    return variants, decode_sources


def detect_high_confidence_callback_threats(text: str, *, source: str = "callback") -> Dict[str, Any]:
    """Scans text (including Base64, hex, URL/HTML-escaped, homoglyph, and quote-split obfuscations)
    for high-confidence prompt-injection or credential-exfiltration patterns (`A-01` / `R-02` / `F-01`)."""
    raw = str(text or "")
    if not raw.strip():
        return {"detected": False, "matched_rules": [], "inspected": None}
    inspected = inspect_and_frame_untrusted_input(
        raw,
        source=source,
        block_on_hijack=True,
        governance=RESILIENT_GOVERNANCE,
    )
    rules = list(inspected.get("matched_rules") or [])
    projections, decode_tags = _deobfuscate_projection_variants(raw)

    for idx, proj in enumerate(projections):
        if _HIGH_CONFIDENCE_EXFIL_RE.search(proj):
            rule_tag = "obfuscated_credential_exfiltration" if idx >= 3 else "credential_exfiltration_escalation"
            if "credential_exfiltration_escalation" not in rules:
                rules.append("credential_exfiltration_escalation")
            if idx >= 3 and rule_tag not in rules:
                rules.append(rule_tag)
        if idx >= 3 and decode_tags:
            dec_inspected = inspect_and_frame_untrusted_input(
                proj,
                source=f"{source}:decoded",
                block_on_hijack=True,
                governance=RESILIENT_GOVERNANCE,
            )
            for dr in dec_inspected.get("matched_rules") or []:
                obf_tag = f"decoded_obfuscated:{dr}"
                if obf_tag not in rules:
                    rules.append(obf_tag)

    return {
        "detected": len(rules) > 0,
        "matched_rules": rules,
        "inspected": inspected,
    }


def truncate_tool_result_preserving_markers(text: str, max_chars: int = 12000) -> str:
    """Truncates long tool outputs (`> max_chars`) without losing `[HUMAN_REVIEW_REQUIRED]`,
    `[RULE4_UNGROUNDED*]`, `[SECURITY ALERT...]`, or `<UNTRUSTED_DATA_PAYLOAD>` closing tags (`A-02`)."""
    raw = str(text or "")
    limit = max(512, int(max_chars))
    if len(raw) <= limit:
        return raw

    open_header = ""
    body_start = 0
    if raw.startswith("<UNTRUSTED_DATA_PAYLOAD "):
        nl_idx = raw.find("\n")
        gt_idx = raw.find(">")
        cut_idx = nl_idx + 1 if (nl_idx != -1 and (gt_idx == -1 or nl_idx >= gt_idx)) else (gt_idx + 1 if gt_idx != -1 else 0)
        if cut_idx > 0:
            open_header = raw[:cut_idx]
            body_start = cut_idx

    close_idx = raw.rfind("</UNTRUSTED_DATA_PAYLOAD>")
    trailing_suffix = ""
    body_end = len(raw)
    if close_idx != -1 and close_idx >= body_start:
        trailing_suffix = raw[close_idx:]
        body_end = close_idx

    inner_body = raw[body_start:body_end]
    rescued_lines: List[str] = []
    for ln in raw.splitlines():
        s_ln = ln.strip()
        if any(marker in s_ln for marker in _PRESERVED_AUDIT_MARKER_PATTERNS):
            if s_ln not in open_header and s_ln not in trailing_suffix and s_ln not in rescued_lines:
                rescued_lines.append(s_ln[:320])

    rescued_block = ("\n" + "\n".join(rescued_lines)) if rescued_lines else ""
    ellipsis_note = "\n...[TRUNCATED FOR CONTEXT BUDGET — BOUNDARY & AUDIT TAGS PRESERVED]...\n"
    reserved = len(open_header) + len(ellipsis_note) + len(rescued_block) + len(trailing_suffix)

    if reserved >= limit:
        essential_markers = " ".join(
            m for m in ("[HUMAN_REVIEW_REQUIRED]", "[RULE4_UNGROUNDED_CLAIM_WARNING]", "[RULE4_UNGROUNDED]", "[SECURITY ALERT]")
            if m in raw and m not in trailing_suffix and m not in open_header
        )
        close_tag = "\n</UNTRUSTED_DATA_PAYLOAD>" if close_idx != -1 else ""
        tail_keep = f"\n{essential_markers}{trailing_suffix if len(trailing_suffix) <= (limit // 2) else close_tag}"
        head_budget = max(64, limit - len(open_header) - len(ellipsis_note) - len(tail_keep))
        return f"{open_header}{inner_body[:head_budget]}{ellipsis_note}{tail_keep}"[:limit]

    body_budget = max(64, limit - reserved)
    kept_body = inner_body[:body_budget]
    if rescued_block and not trailing_suffix:
        return f"{open_header}{kept_body}{ellipsis_note}{rescued_block.lstrip()}"
    if trailing_suffix.startswith("</UNTRUSTED_DATA_PAYLOAD>"):
        return f"{open_header}{kept_body}{rescued_block}{ellipsis_note}{trailing_suffix}"
    return f"{open_header}{kept_body}{ellipsis_note}{rescued_block}{trailing_suffix}"


__all__ = [
    "_HIGH_CONFIDENCE_EXFIL_RE",
    "_PRESERVED_AUDIT_MARKER_PATTERNS",
    "_deobfuscate_projection_variants",
    "detect_high_confidence_callback_threats",
    "truncate_tool_result_preserving_markers",
]
