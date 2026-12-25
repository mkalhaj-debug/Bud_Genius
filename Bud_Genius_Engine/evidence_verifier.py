"""
Bud_Genius 2.0 — Post-Tool Citation Grounding & Structured Document Human-Review Gate (`evidence_verifier.py`)
Implements Upgrade 2 under Hard-Rail Rule 4 (Honest Grounding & Boundary Reporting):
  1. Citation & Grounding Verification (`verify_citations_and_claims`):
     - Cross-checks extracted claims, quotes, figures, dates, and citations returned by
       research/RAG/document tools against the underlying `<UNTRUSTED_DATA_PAYLOAD>` source text.
     - Explicitly flags ungrounded claims, unsupported citations, or conflicting source figures
       with `[RULE4_UNGROUNDED_EVIDENCE_FLAG]` instead of passing them silently.
  2. Invoice / Structured Document Confidence Flagging (`verify_structured_document_extraction`):
     - Validates company/vendor names, invoice numbers, calendar dates, line-item math,
       subtotals, tax rates/amounts, and grand totals for completeness and arithmetic consistency.
     - Routes any record with missing fields, math mismatches, or low confidence into the
       local WAL SQLite `needs_human_review` queue (`sqlite_state_store.py`) and surfaces
       an explicit `[HUMAN_REVIEW_REQUIRED]` flag instead of auto-committing uncertain records.
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from .sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore
except ImportError:
    from sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore  # type: ignore

HUMAN_REVIEW_FLAG = "[HUMAN_REVIEW_REQUIRED]"
RULE4_UNGROUNDED_FLAG = "[RULE4_UNGROUNDED_EVIDENCE_FLAG]"
EVIDENCE_GATE_MARKER = "[EVIDENCE_VERIFIER_GATE:"

EVIDENCE_VERIFIED_TOOLS = frozenset({
    "read_local_file",
    "search_local_files",
    "search_google_web",
    "web_search_gemini_grounded",
    "access_live_internet",
    "execute_scientific_research",
    "read_and_audit_gmail_tasks",
    "perceive_visual_environment",
    "transcribe_audio_sample",
    "audio_voice_reasoning_pipeline",
    "manage_gemini_notebooklm",
    "book_and_search_flights",
    "search_commercial_offices",
})

_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "were", "was", "are", "has", "have",
    "had", "been", "will", "would", "could", "should", "into", "onto", "upon", "over", "under",
    "between", "among", "their", "there", "these", "those", "which", "while", "where", "when",
    "what", "about", "after", "before", "during", "through", "according", "reported", "states",
    "stated", "shows", "showed", "noted", "notes", "source", "citation", "study", "paper",
    "document", "page", "section", "than", "more", "less", "also", "only", "such", "each",
})

_UNTRUSTED_FRAME_RE = re.compile(
    r"<UNTRUSTED_DATA_PAYLOAD\b[^>]*>(.*?)</UNTRUSTED_DATA_PAYLOAD>",
    re.DOTALL | re.IGNORECASE,
)
_EXPLICIT_CITATION_TAG_RE = re.compile(
    r"(?:\[\s*(?:Source|Citation|Ref|Reference)\s*:\s*([^\]]+)\]"
    r"|\(\s*(?:Source|Citation|Ref|Reference)\s*:\s*([^\)]+)\))",
    re.IGNORECASE,
)
_DOI_OR_ID_RE = re.compile(
    r"\b(?:10\.\d{4,9}/[-._;()/:A-Za-z0-9]+|PMID\s*:\s*\d+|arXiv\s*:\s*\d{4}\.\d{4,5}(?:v\d+)?|https?://[^\s\]\)>\"']+)",
    re.IGNORECASE,
)
_AUTHOR_YEAR_RE = re.compile(
    r"\b([A-Z][a-zA-Z\-]{2,})(?:\s+et\s+al\.?)?\s*\(\s*((?:19|20)\d{2}[a-z]?)\s*\)"
    r"|\(\s*([A-Z][a-zA-Z\-]{2,})(?:\s+et\s+al\.?)?\s*,\s*((?:19|20)\d{2}[a-z]?)\s*\)"
)
_BRACKET_INDEX_RE = re.compile(r"\[(\d{1,3})\]")
_REF_DEFINITION_RE = re.compile(r"(?:^|\n)\s*\[(\d{1,3})\]\s+\S+", re.MULTILINE)
_QUOTED_SPAN_RE = re.compile(r"\"([^\"\n]{10,240})\"|“([^”\n]{10,240})”")

# Matches currency ($1,250.50), percentages (42.5%), scaled quantities (4.2M, 3.5 billion), and decimals/integers
_NUMERIC_FIGURE_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])"
    r"(\$?\s*-?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|\$\s*-?\d+(?:\.\d+)?(?:\s*[KMBTkmbt](?:illion)?)?|-?\d+(?:\.\d+)?%|-?\d+(?:\.\d+)?\s*(?:million|billion|trillion|[KMB]\b))"
    r"(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_ISO_OR_SLASH_DATE_RE = re.compile(
    r"\b((?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
    r"|(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:19|20)\d{2})\b"
)
_MONTH_NAME_DATE_RE = re.compile(
    r"\b((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?\s+\d{1,2},?\s+(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_YEAR_TOKEN_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_OCR_UNCERTAINTY_RE = re.compile(r"(?:\[\?+\]|\?\?\?|illegible|unreadable|low[\s_\-]?confidence)", re.IGNORECASE)


def should_verify_tool_evidence(tool_name: str) -> bool:
    """Returns True for document, invoice, OCR, email, and research/search tools."""
    t_low = (tool_name or "").strip().lower()
    if not t_low:
        return False
    if t_low in EVIDENCE_VERIFIED_TOOLS:
        return True
    return any(
        kw in t_low
        for kw in (
            "doc", "invoice", "ocr", "receipt", "pdf", "research", "search",
            "web", "read_local_file", "gmail", "email", "rag", "cite", "citation", "visual",
        )
    )


def extract_untrusted_payload_texts(text: str) -> Tuple[List[str], bool]:
    """Extracts inner payload text(s) from `<UNTRUSTED_DATA_PAYLOAD ...>...</UNTRUSTED_DATA_PAYLOAD>`."""
    raw = str(text or "")
    matches = [m.group(1).strip() for m in _UNTRUSTED_FRAME_RE.finditer(raw) if m.group(1).strip()]
    if matches:
        return matches, True
    return ([raw.strip()] if raw.strip() else []), False


def _normalize_whitespace_lower(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _content_tokens(text: str) -> List[str]:
    clean = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", str(text or ""))
    words = re.findall(r"[A-Za-z][A-Za-z0-9_\-]{2,}", clean.lower())
    return [w for w in words if w not in _STOPWORDS]


def _normalize_figure_value(fig_str: str) -> Optional[Tuple[str, float]]:
    """Normalizes a numeric/currency/percentage token into `(kind, canonical_float)`."""
    s = str(fig_str or "").strip()
    if not s:
        return None
    kind = "number"
    if "$" in s:
        kind = "currency"
    elif "%" in s:
        kind = "percent"
    low = s.lower().replace("$", "").replace("%", "").replace(",", "").strip()
    mult = 1.0
    for suffix, factor in (
        ("trillion", 1e12), ("billion", 1e9), ("million", 1e6),
        ("t", 1e12), ("b", 1e9), ("m", 1e6), ("k", 1e3),
    ):
        if low.endswith(suffix):
             candidate_num = low[: -len(suffix)].strip()
             if re.fullmatch(r"-?\d+(?:\.\d+)?", candidate_num):
                 mult = factor
                 low = candidate_num
                 break
    try:
        val = float(low) * mult
        if not math.isfinite(val):
            return None
        return kind, round(val, 4)
    except ValueError:
        return None


def _extract_normalized_figures(text: str) -> List[Tuple[str, str, float]]:
    """Returns `(raw_match, kind, value)` tuples for figures found in `text`."""
    out: List[Tuple[str, str, float]] = []
    for m in _NUMERIC_FIGURE_RE.finditer(str(text or "")):
        raw_tok = m.group(1).strip()
        parsed = _normalize_figure_value(raw_tok)
        if parsed is not None:
            out.append((raw_tok, parsed[0], parsed[1]))
    return out


def _figure_matches_source(
    kind: str,
    val: float,
    source_figs: Sequence[Tuple[str, str, float]],
    source_lower: str,
    raw_tok: str,
) -> bool:
    raw_clean = _normalize_whitespace_lower(raw_tok)
    if raw_clean and raw_clean in source_lower:
        return True
    for _s_raw, s_kind, s_val in source_figs:
        if s_kind == kind or "number" in (kind, s_kind):
            tol = max(0.01, abs(val) * 0.002)
            if abs(val - s_val) <= tol:
                return True
    return False


def _extract_dates(text: str) -> Set[str]:
    found: Set[str] = set()
    for m in _ISO_OR_SLASH_DATE_RE.finditer(text):
        found.add(m.group(1).strip().lower())
    for m in _MONTH_NAME_DATE_RE.finditer(text):
        found.add(_normalize_whitespace_lower(m.group(1)))
    return found


def _coerce_claim_entries(claims: Any) -> List[Dict[str, Any]]:
    if isinstance(claims, dict):
        if "claims" in claims and isinstance(claims["claims"], list):
            return _coerce_claim_entries(claims["claims"])
        return [dict(claims)]
    if isinstance(claims, (list, tuple)):
        entries: List[Dict[str, Any]] = []
        for item in claims:
            if isinstance(item, dict):
                entries.append(dict(item))
            elif str(item or "").strip():
                entries.append({"claim": str(item).strip()})
        return entries
    raw = str(claims or "").strip()
    if not raw:
        return []
    # Split multi-line bullet claims or sentences
    lines = [ln.strip().lstrip("-*•▸ ").strip() for ln in raw.splitlines() if ln.strip()]
    return [{"claim": ln} for ln in lines if ln]


def verify_citations_and_claims(
    claims: Any,
    source_text: str = "",
    *,
    source_tool: str = "research",
    min_token_overlap: float = 0.30,
) -> Dict[str, Any]:
    """Cross-checks extracted claims, citations, quotes, figures, and dates against `<UNTRUSTED_DATA_PAYLOAD>` source text."""
    payload_blocks, has_untrusted_frame = extract_untrusted_payload_texts(source_text)
    source_corpus = "\n\n".join(payload_blocks)
    source_norm = _normalize_whitespace_lower(source_corpus)
    source_tokens = set(_content_tokens(source_corpus))
    source_figs = _extract_normalized_figures(source_corpus)
    source_dates = _extract_dates(source_corpus)
    source_years = set(_YEAR_TOKEN_RE.findall(source_corpus))
    defined_ref_indices = set(_REF_DEFINITION_RE.findall(source_corpus))
    source_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", source_corpus) if s.strip()]

    claim_entries = _coerce_claim_entries(claims)
    issues: List[Dict[str, Any]] = []
    ungrounded_claims: List[str] = []
    conflicting_figures: List[Dict[str, Any]] = []
    unsupported_citations: List[str] = []

    if claim_entries and not source_norm:
        for entry in claim_entries:
            c_txt = str(entry.get("claim") or entry.get("text") or "").strip()
            if c_txt:
                issues.append({
                    "type": "missing_untrusted_source_payload",
                    "claim": c_txt,
                    "detail": "No underlying `<UNTRUSTED_DATA_PAYLOAD>` source text was available to ground this claim.",
                    "claimed_value": c_txt[:160],
                    "source_evidence": "",
                })
                ungrounded_claims.append(c_txt)
    else:
        for entry in claim_entries:
            claim_txt = str(entry.get("claim") or entry.get("text") or entry.get("statement") or "").strip()
            explicit_cit = str(entry.get("citation") or entry.get("source") or "").strip()
            explicit_quote = str(entry.get("quote") or entry.get("evidence_quote") or "").strip()
            explicit_fig = str(entry.get("figure") or "").strip()
            explicit_date = str(entry.get("date") or "").strip()

            # 1. Explicit citation field check
            if explicit_cit:
                cit_norm = _normalize_whitespace_lower(explicit_cit)
                cit_idx_m = re.fullmatch(r"\[?(\d{1,3})\]?", explicit_cit.strip())
                if cit_idx_m:
                    idx_s = cit_idx_m.group(1)
                    if idx_s not in defined_ref_indices and f"[{idx_s}]" not in source_norm:
                        unsupported_citations.append(explicit_cit)
                        issues.append({
                            "type": "dangling_citation_index",
                            "claim": claim_txt or explicit_cit,
                            "detail": f"Citation index '[{idx_s}]' does not exist in source payload references.",
                            "claimed_value": explicit_cit,
                            "source_evidence": f"defined_indices={sorted(defined_ref_indices)}",
                        })
                elif cit_norm not in source_norm:
                    cit_toks = _content_tokens(explicit_cit)
                    overlap = (sum(1 for t in cit_toks if t in source_tokens) / len(cit_toks)) if cit_toks else 0.0
                    if overlap < 0.75:
                        unsupported_citations.append(explicit_cit)
                        issues.append({
                            "type": "ungrounded_citation",
                            "claim": claim_txt or explicit_cit,
                            "detail": f"Citation '{explicit_cit}' is not grounded in `<UNTRUSTED_DATA_PAYLOAD>` source text.",
                            "claimed_value": explicit_cit,
                            "source_evidence": "",
                        })

            # 2. Inline citation markers (`[Source: ...]`, DOI/URL/PMID, Author (YYYY), `[k]`)
            for m_tag in _EXPLICIT_CITATION_TAG_RE.finditer(claim_txt):
                tag_val = (m_tag.group(1) or m_tag.group(2) or "").strip()
                if tag_val and _normalize_whitespace_lower(tag_val) not in source_norm:
                    tag_toks = _content_tokens(tag_val)
                    overlap = (sum(1 for t in tag_toks if t in source_tokens) / len(tag_toks)) if tag_toks else 0.0
                    if overlap < 0.75:
                        unsupported_citations.append(tag_val)
                        issues.append({
                            "type": "ungrounded_citation",
                            "claim": claim_txt,
                            "detail": f"Cited source '{tag_val}' was not found in `<UNTRUSTED_DATA_PAYLOAD>`.",
                            "claimed_value": tag_val,
                            "source_evidence": "",
                        })

            for m_id in _DOI_OR_ID_RE.finditer(claim_txt):
                cid = m_id.group(0).strip().rstrip(".,;)")
                if cid.lower() not in source_norm:
                    unsupported_citations.append(cid)
                    issues.append({
                        "type": "ungrounded_citation",
                        "claim": claim_txt,
                        "detail": f"Identifier/URL citation '{cid}' does not appear in `<UNTRUSTED_DATA_PAYLOAD>`.",
                        "claimed_value": cid,
                        "source_evidence": "",
                    })

            for m_ay in _AUTHOR_YEAR_RE.finditer(claim_txt):
                author = (m_ay.group(1) or m_ay.group(3) or "").strip()
                year = (m_ay.group(2) or m_ay.group(4) or "").strip()
                if author and year and (author.lower() not in source_norm or year[:4] not in source_years):
                    ay_label = f"{author} ({year})"
                    unsupported_citations.append(ay_label)
                    issues.append({
                        "type": "ungrounded_citation",
                        "claim": claim_txt,
                        "detail": f"Author-year citation '{ay_label}' is absent from `<UNTRUSTED_DATA_PAYLOAD>`.",
                        "claimed_value": ay_label,
                        "source_evidence": "",
                    })

            for m_idx in _BRACKET_INDEX_RE.finditer(claim_txt):
                idx_s = m_idx.group(1)
                if defined_ref_indices and idx_s not in defined_ref_indices:
                    unsupported_citations.append(f"[{idx_s}]")
                    issues.append({
                        "type": "dangling_citation_index",
                        "claim": claim_txt,
                        "detail": f"Reference index '[{idx_s}]' cited in claim is missing from source reference list {sorted(defined_ref_indices)}.",
                        "claimed_value": f"[{idx_s}]",
                        "source_evidence": f"defined_indices={sorted(defined_ref_indices)}",
                    })

            # 3. Direct quote verification
            quotes_to_check = [explicit_quote] if explicit_quote else []
            for qm in _QUOTED_SPAN_RE.finditer(claim_txt):
                q_str = (qm.group(1) or qm.group(2) or "").strip()
                if q_str:
                    quotes_to_check.append(q_str)
            for q_span in quotes_to_check:
                if _normalize_whitespace_lower(q_span) not in source_norm:
                    issues.append({
                        "type": "ungrounded_quote",
                        "claim": claim_txt or q_span,
                        "detail": f'Verbatim quote "{q_span[:120]}" does not match `<UNTRUSTED_DATA_PAYLOAD>` source text.',
                        "claimed_value": q_span,
                        "source_evidence": "",
                    })

            # 4. Numeric figure & conflicting-figure check
            claim_figs = _extract_normalized_figures(f"{claim_txt} {explicit_fig}".strip())
            claim_toks = _content_tokens(claim_txt)
            # Exclude 4-digit years already tracked as years from generic figure mismatch when they match a year pattern
            for raw_fig, f_kind, f_val in claim_figs:
                if f_kind == "number" and re.fullmatch(r"(?:19|20)\d{2}", raw_fig.strip()):
                    continue
                if not _figure_matches_source(f_kind, f_val, source_figs, source_norm, raw_fig):
                    # Check whether a sentence in source shares topic tokens with a different figure
                    best_sent = ""
                    best_overlap = 0
                    for sent in source_sentences:
                        s_toks = set(_content_tokens(sent))
                        ov = sum(1 for t in claim_toks if t in s_toks)
                        if ov > best_overlap and _extract_normalized_figures(sent):
                            best_overlap = ov
                            best_sent = sent
                    issue_type = "conflicting_source_figure" if best_overlap >= 1 else "ungrounded_figure"
                    conflict_rec = {
                        "claim": claim_txt,
                        "claimed_figure": raw_fig,
                        "source_sentence": best_sent[:220],
                    }
                    conflicting_figures.append(conflict_rec)
                    issues.append({
                        "type": issue_type,
                        "claim": claim_txt,
                        "detail": (
                            f"Claimed figure '{raw_fig}' conflicts with source evidence: '{best_sent[:180]}'"
                            if best_sent
                            else f"Claimed figure '{raw_fig}' does not appear anywhere in `<UNTRUSTED_DATA_PAYLOAD>`."
                        ),
                        "claimed_value": raw_fig,
                        "source_evidence": best_sent[:220],
                    })

            # 5. Date & Year check
            claim_dates = _extract_dates(f"{claim_txt} {explicit_date}".strip())
            for c_dt in claim_dates:
                if c_dt not in source_dates and c_dt not in source_norm:
                    issues.append({
                        "type": "ungrounded_date",
                        "claim": claim_txt,
                        "detail": f"Claimed date '{c_dt}' is not supported by `<UNTRUSTED_DATA_PAYLOAD>` source text.",
                        "claimed_value": c_dt,
                        "source_evidence": ", ".join(sorted(source_dates)[:5]),
                    })

            # Strip author-year citations before checking standalone historical/event years in claim prose
            prose_without_cit = _AUTHOR_YEAR_RE.sub("", _EXPLICIT_CITATION_TAG_RE.sub("", claim_txt))
            for yr in _YEAR_TOKEN_RE.findall(prose_without_cit):
                if source_years and yr not in source_years:
                    issues.append({
                        "type": "ungrounded_date",
                        "claim": claim_txt,
                        "detail": f"Claimed year '{yr}' does not match source years {sorted(source_years)}.",
                        "claimed_value": yr,
                        "source_evidence": ", ".join(sorted(source_years)),
                    })

            # 6. Substantive content-word grounding overlap check
            if len(claim_toks) >= 3:
                matched_toks = sum(1 for t in claim_toks if t in source_tokens)
                ratio = matched_toks / max(1, len(claim_toks))
                if ratio < float(min_token_overlap):
                    ungrounded_claims.append(claim_txt)
                    issues.append({
                        "type": "ungrounded_claim",
                        "claim": claim_txt,
                        "detail": (
                            f"Low lexical grounding against `<UNTRUSTED_DATA_PAYLOAD>` "
                            f"({matched_toks}/{len(claim_toks)} content tokens = {ratio:.0%} < {min_token_overlap:.0%})."
                        ),
                        "claimed_value": claim_txt[:180],
                        "source_evidence": "",
                    })

    verified = len(issues) == 0 and (len(claim_entries) == 0 or bool(source_norm))
    advisory = ""
    if not verified:
        bullet_lines = [f"  - [{it['type']}] {it['detail']}" for it in issues[:8]]
        advisory = (
            f"{RULE4_UNGROUNDED_FLAG} Hard-Rail Rule 4 Grounding Alert (`{source_tool}` • 80.0% Safe Boundary): "
            f"{len(issues)} ungrounded or conflicting claim/citation issue(s) detected against `<UNTRUSTED_DATA_PAYLOAD>`:\n"
            + "\n".join(bullet_lines)
        )

    return {
        "verified": verified,
        "source_tool": source_tool,
        "hard_rail_rule": "RULE_4_GROUNDED_OK" if verified else "RULE_4_HONEST_GROUNDING_BOUNDARY",
        "weight_pct": 100.0 if verified else 80.0,
        "untrusted_frame_present": has_untrusted_frame,
        "claims_checked": len(claim_entries),
        "issues": issues,
        "ungrounded_claims": ungrounded_claims,
        "conflicting_figures": conflicting_figures,
        "unsupported_citations": unsupported_citations,
        "flag": "" if verified else RULE4_UNGROUNDED_FLAG,
        "advisory": advisory,
    }


try:
    from ._evidence_invoice_helpers import (  # noqa: F401
        _is_valid_calendar_date,
        _parse_money_float,
        _pick_first,
        try_parse_invoice_from_text_impl,
        verify_structured_document_extraction_impl,
    )
except ImportError:
    from _evidence_invoice_helpers import (  # type: ignore # noqa: F401
        _is_valid_calendar_date,
        _parse_money_float,
        _pick_first,
        try_parse_invoice_from_text_impl,
        verify_structured_document_extraction_impl,
    )


def try_parse_invoice_from_text(raw_text: str) -> Optional[Dict[str, Any]]:
    """Extracts a structured invoice dictionary from JSON or plain-text/OCR invoice blocks, or returns None if not an invoice."""
    return try_parse_invoice_from_text_impl(raw_text, extract_untrusted_payload_texts)


def verify_structured_document_extraction(
    record: Any,
    *,
    source_text: str = "",
    source_tool: str = "document_extractor",
    document_ref: str = "",
    record_type: str = "invoice",
    confidence_threshold: float = 0.85,
    state_store: Optional[SQLiteStateStore] = None,
    enqueue_on_flag: bool = True,
) -> Dict[str, Any]:
    """Validates structured document/invoice fields, dates, line-item math, tax, and totals.
    Routes incomplete, math-mismatched, or low-confidence records to `needs_human_review`."""
    return verify_structured_document_extraction_impl(
        record,
        source_text=source_text,
        source_tool=source_tool,
        document_ref=document_ref,
        record_type=record_type,
        confidence_threshold=confidence_threshold,
        state_store=state_store or SQLITE_STATE_STORE,
        enqueue_on_flag=enqueue_on_flag,
        extract_untrusted_fn=extract_untrusted_payload_texts,
        normalize_ws_fn=_normalize_whitespace_lower,
        extract_figures_fn=_extract_normalized_figures,
        figure_matches_fn=_figure_matches_source,
    )


def _inject_advisory_preserving_def03_frame(raw_output: str, gate_block: str) -> str:
    """Inserts `gate_block` inside `<UNTRUSTED_DATA_PAYLOAD>` if already framed so single-envelope invariant holds."""
    stripped = raw_output.rstrip()
    closing_tag = "</UNTRUSTED_DATA_PAYLOAD>"
    if stripped.startswith("<UNTRUSTED_DATA_PAYLOAD ") and stripped.endswith(closing_tag):
        prefix = stripped[: -len(closing_tag)].rstrip()
        return f"{prefix}\n\n{gate_block}\n{closing_tag}"
    return f"{stripped}\n\n{gate_block}" if stripped else gate_block


def verify_tool_output_evidence(
    tool_name: str,
    tool_output: str,
    *,
    source_text: str = "",
    state_store: Optional[SQLiteStateStore] = None,
) -> Dict[str, Any]:
    """Idempotent post-tool verification middleware wired into `MCP_BRIDGE` and `GearHardRailCallbacks.after_tool_callback`."""
    raw_out = str(tool_output or "")
    if EVIDENCE_GATE_MARKER in raw_out:
        return {
            "checked": True,
            "already_verified": True,
            "verified": (HUMAN_REVIEW_FLAG not in raw_out and RULE4_UNGROUNDED_FLAG not in raw_out),
            "needs_human_review": HUMAN_REVIEW_FLAG in raw_out,
            "ungrounded_flagged": RULE4_UNGROUNDED_FLAG in raw_out,
            "annotated_output": raw_out,
            "citation_report": None,
            "document_report": None,
        }

    if not should_verify_tool_evidence(tool_name) and not source_text:
        return {
            "checked": False,
            "already_verified": False,
            "verified": True,
            "needs_human_review": False,
            "ungrounded_flagged": False,
            "annotated_output": raw_out,
            "citation_report": None,
            "document_report": None,
        }

    payload_blocks, _ = extract_untrusted_payload_texts(raw_out)
    inner_body = "\n\n".join(payload_blocks) if payload_blocks else raw_out
    advisories: List[str] = []
    citation_report: Optional[Dict[str, Any]] = None
    document_report: Optional[Dict[str, Any]] = None

    # 1. Invoice / Structured Document extraction check
    candidate_invoice = try_parse_invoice_from_text(inner_body)
    if candidate_invoice is not None:
        document_report = verify_structured_document_extraction(
            candidate_invoice,
            source_text=source_text,
            source_tool=tool_name,
            state_store=state_store,
            enqueue_on_flag=True,
        )
        if document_report["needs_human_review"] and document_report["advisory"]:
            advisories.append(document_report["advisory"])

    # 2. Citation & Grounding check when claims + source payload are present (or explicit source_text passed)
    if source_text:
        citation_report = verify_citations_and_claims(
            inner_body,
            source_text,
            source_tool=tool_name,
        )
    else:
        # Check structured JSON RAG output (`{"claims": ..., "source_text": ...}`) or inline dangling `[k]` references
        parsed_json: Optional[Dict[str, Any]] = None
        if inner_body.lstrip().startswith("{"):
            try:
                cand_j = json.loads(inner_body)
                if isinstance(cand_j, dict):
                    parsed_json = cand_j
            except Exception:
                parsed_json = None

        if parsed_json and any(k in parsed_json for k in ("claims", "extracted_claims", "answer", "summary")) and any(
            sk in parsed_json for sk in ("source_text", "sources", "source_payload", "context", "passages")
        ):
            claims_val = (
                parsed_json.get("claims")
                or parsed_json.get("extracted_claims")
                or parsed_json.get("answer")
                or parsed_json.get("summary")
            )
            src_val = (
                parsed_json.get("source_text")
                or parsed_json.get("source_payload")
                or parsed_json.get("context")
                or parsed_json.get("sources")
                or parsed_json.get("passages")
            )
            if isinstance(src_val, list):
                src_str = "\n".join(str(x) for x in src_val)
            else:
                src_str = str(src_val or "")
            citation_report = verify_citations_and_claims(claims_val, src_str, source_tool=tool_name)
        else:
            # Check prose + `References:` / `Sources:` split inside research/search output
            split_m = re.split(r"\n+\s*(?:#+\s*)?(?:References|Sources|Citations)\s*:?\s*\n+", inner_body, maxsplit=1, flags=re.IGNORECASE)
            if len(split_m) == 2 and split_m[0].strip() and split_m[1].strip():
                citation_report = verify_citations_and_claims(split_m[0].strip(), split_m[1].strip(), source_tool=tool_name)

    if citation_report is not None and not citation_report["verified"] and citation_report["advisory"]:
        advisories.append(citation_report["advisory"])

    annotated = raw_out
    if advisories:
        gate_header = f"{EVIDENCE_GATE_MARKER} tool={tool_name}]"
        gate_block = gate_header + "\n" + "\n".join(advisories)
        annotated = _inject_advisory_preserving_def03_frame(raw_out, gate_block)

    needs_hr = bool(document_report and document_report.get("needs_human_review"))
    ungrounded = bool(citation_report and not citation_report.get("verified", True))
    return {
        "checked": True,
        "already_verified": False,
        "verified": not (needs_hr or ungrounded),
        "needs_human_review": needs_hr,
        "ungrounded_flagged": ungrounded,
        "annotated_output": annotated,
        "citation_report": citation_report,
        "document_report": document_report,
    }
