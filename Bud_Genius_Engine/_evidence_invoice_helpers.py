"""
Bud_Genius 2.0 — Structured Document & Invoice Extraction Verification Helpers
Companion module for `Bud_Genius_Engine/evidence_verifier.py` (Consecutive Split 4).
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from .sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore
except ImportError:
    from sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore  # type: ignore

HUMAN_REVIEW_FLAG = "[HUMAN_REVIEW_REQUIRED]"
_OCR_UNCERTAINTY_RE = re.compile(
    r"(?:\[\?+\]|\?\?\?|illegible|unreadable|low[\s_\-]?confidence)",
    re.IGNORECASE,
)


def _parse_money_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return round(float(val), 4) if math.isfinite(float(val)) else None
    s = str(val).strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    cleaned = re.sub(r"[^0-9.\-]", "", s)
    if not cleaned or cleaned in ("-", ".", "-."):
        return None
    try:
        num = float(cleaned)
        if neg and num > 0:
            num = -num
        return round(num, 4) if math.isfinite(num) else None
    except ValueError:
        return None


def _is_valid_calendar_date(date_str: str) -> bool:
    s = str(date_str or "").strip()
    if not s:
        return False
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
    ):
        try:
            _dt.datetime.strptime(re.sub(r"\s+", " ", s.replace(".", "")), fmt)
            return True
        except ValueError:
            continue
    return False


def _pick_first(d: Dict[str, Any], keys: Sequence[str]) -> Any:
    lower_map = {str(k).lower().strip(): v for k, v in d.items()}
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
        if k.lower() in lower_map and lower_map[k.lower()] not in (None, ""):
            return lower_map[k.lower()]
    return None


def try_parse_invoice_from_text_impl(
    raw_text: str,
    extract_untrusted_fn: Callable[[str], Tuple[List[str], bool]],
) -> Optional[Dict[str, Any]]:
    """Extracts a structured invoice dictionary from JSON or plain-text/OCR invoice blocks, or returns None."""
    payload_blocks, _ = extract_untrusted_fn(raw_text)
    body = "\n".join(payload_blocks).strip() if payload_blocks else str(raw_text or "").strip()
    if not body:
        return None

    json_candidates = [body]
    for jm in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", body, re.DOTALL | re.IGNORECASE):
        json_candidates.append(jm.group(1))
    brace_m = re.search(
        r"(\{[^{}]*\"(?:invoice_number|invoice_no|line_items|subtotal|grand_total|tax_amount)\".*\})",
        body,
        re.DOTALL | re.IGNORECASE,
    )
    if brace_m:
        json_candidates.append(brace_m.group(1))

    invoice_json_keys = {
        "invoice_number",
        "invoice_no",
        "invoice_id",
        "inv_no",
        "line_items",
        "subtotal",
        "sub_total",
        "tax_amount",
        "grand_total",
        "amount_due",
    }
    for cand in json_candidates:
        if not cand.lstrip().startswith("{"):
            continue
        try:
            obj = json.loads(cand)
        except Exception:
            continue
        if isinstance(obj, dict):
            low_keys = {str(k).lower() for k in obj.keys()}
            if low_keys & invoice_json_keys or str(obj.get("record_type", "")).lower() in ("invoice", "receipt"):
                return obj

    if any(code_tok in body for code_tok in ("def ", "class ", "import ", "CREATE TABLE ")):
        return None
    low_body = body.lower()
    has_doc_keyword = any(k in low_body for k in ("invoice", "tax receipt", "bill to", "amount due"))
    field_hits = sum(
        1
        for pat in (
            r"\binvoice\s*(?:#|no\.?|number|id)\s*[:#]?",
            r"\bsub[\s\-]?total\s*:",
            r"\b(?:tax|vat|gst)\s*(?:\([^)]*\))?\s*:",
            r"\b(?:grand\s+total|total(?:\s+due|\s+amount)?|amount\s+due)\s*:",
        )
        if re.search(pat, low_body)
    )
    if not (has_doc_keyword and field_hits >= 2):
        return None

    parsed: Dict[str, Any] = {"record_type": "invoice"}
    m_comp = re.search(r"(?:^|\n)\s*(?:Company|Vendor|Supplier|Merchant|Seller|From)\s*:\s*([^\n]+)", body, re.IGNORECASE)
    if m_comp:
        parsed["company_name"] = m_comp.group(1).strip()

    m_inv = re.search(r"\bInvoice\s*(?:#|No\.?|Number|ID)\s*[:#]?\s*([A-Za-z0-9\-_/]+)", body, re.IGNORECASE)
    if m_inv:
        parsed["invoice_number"] = m_inv.group(1).strip()

    m_dt = re.search(r"\b(?:Invoice\s+Date|Issue\s+Date|Date)\s*:\s*([^\n|]+)", body, re.IGNORECASE)
    if m_dt:
        parsed["invoice_date"] = m_dt.group(1).strip()

    m_sub = re.search(r"\bSub[\s\-]?total\s*:\s*(\$?\s*-?[\d,]+(?:\.\d+)?)", body, re.IGNORECASE)
    if m_sub:
        parsed["subtotal"] = _parse_money_float(m_sub.group(1))

    m_tax = re.search(
        r"\b(?:Sales\s+Tax|Tax|VAT|GST)(?:\s*\((\d+(?:\.\d+)?)%\))?\s*:\s*(\$?\s*-?[\d,]+(?:\.\d+)?)",
        body,
        re.IGNORECASE,
    )
    if m_tax:
        if m_tax.group(1):
            parsed["tax_rate"] = float(m_tax.group(1)) / 100.0
        parsed["tax"] = _parse_money_float(m_tax.group(2))

    m_tot = re.search(
        r"(?:^|\n)\s*(?:Grand\s+Total|Total(?:\s+Due|\s+Amount)?|Amount\s+Due)\s*:\s*(\$?\s*-?[\d,]+(?:\.\d+)?)",
        body,
        re.IGNORECASE,
    )
    if m_tot:
        parsed["total"] = _parse_money_float(m_tot.group(1))

    m_conf = re.search(r"\b(?:OCR\s+)?Confidence\s*:\s*(\d+(?:\.\d+)?%?)", body, re.IGNORECASE)
    if m_conf:
        raw_c = m_conf.group(1).strip()
        c_num = float(raw_c.rstrip("%"))
        parsed["confidence"] = (c_num / 100.0) if ("%" in raw_c or c_num > 1.0) else c_num

    line_items: List[Dict[str, Any]] = []
    line_pat = re.compile(
        r"(?:^|\n)\s*[-*•]?\s*([A-Za-z][^\n:=|]{1,60}?)\s*[:|]\s*(\d+(?:\.\d+)?)\s*[x×@]\s*\$?\s*([\d,]+(?:\.\d+)?)\s*(?:=|\||->)\s*\$?\s*([\d,]+(?:\.\d+)?)",
        re.IGNORECASE,
    )
    for lm in line_pat.finditer(body):
        line_items.append({
            "description": lm.group(1).strip(),
            "quantity": _parse_money_float(lm.group(2)),
            "unit_price": _parse_money_float(lm.group(3)),
            "amount": _parse_money_float(lm.group(4)),
        })
    if line_items:
        parsed["line_items"] = line_items
    return parsed


def verify_structured_document_extraction_impl(
    record: Any,
    *,
    source_text: str = "",
    source_tool: str = "document_extractor",
    document_ref: str = "",
    record_type: str = "invoice",
    confidence_threshold: float = 0.85,
    state_store: Optional[SQLiteStateStore] = None,
    enqueue_on_flag: bool = True,
    extract_untrusted_fn: Callable[[str], Tuple[List[str], bool]],
    normalize_ws_fn: Callable[[str], str],
    extract_figures_fn: Callable[[str], Any],
    figure_matches_fn: Callable[..., bool],
) -> Dict[str, Any]:
    """Validates structured document/invoice fields, dates, line-item math, tax, and totals."""
    raw_excerpt = ""
    if isinstance(record, str):
        raw_excerpt = record[:1500]
        parsed_rec = try_parse_invoice_from_text_impl(record, extract_untrusted_fn) or {}
    elif isinstance(record, dict):
        parsed_rec = dict(record)
        raw_excerpt = json.dumps(parsed_rec, ensure_ascii=False, default=str)[:1500]
    else:
        parsed_rec = {}
        raw_excerpt = str(record or "")[:1500]

    reasons: List[str] = []
    company = _pick_first(
        parsed_rec, ("company_name", "vendor", "vendor_name", "supplier", "merchant", "issuer", "seller", "from_company")
    )
    inv_no = _pick_first(
        parsed_rec, ("invoice_number", "invoice_no", "invoice_id", "inv_no", "document_number", "receipt_number")
    )
    inv_date = _pick_first(parsed_rec, ("invoice_date", "date", "issue_date", "billing_date", "document_date"))
    subtotal = _parse_money_float(_pick_first(parsed_rec, ("subtotal", "sub_total", "net_amount")))
    tax_amt = _parse_money_float(_pick_first(parsed_rec, ("tax", "tax_amount", "vat", "sales_tax", "gst")))
    tax_rate_raw = _pick_first(parsed_rec, ("tax_rate", "vat_rate"))
    discount = _parse_money_float(_pick_first(parsed_rec, ("discount", "discount_amount"))) or 0.0
    shipping = _parse_money_float(_pick_first(parsed_rec, ("shipping", "freight", "shipping_amount"))) or 0.0
    total = _parse_money_float(_pick_first(parsed_rec, ("total", "total_amount", "grand_total", "amount_due")))
    raw_items = _pick_first(parsed_rec, ("line_items", "items"))

    if not company or not str(company).strip() or _OCR_UNCERTAINTY_RE.search(str(company)):
        reasons.append("missing_or_uncertain_field: company_name")
    if not inv_no or not str(inv_no).strip() or _OCR_UNCERTAINTY_RE.search(str(inv_no)):
        reasons.append("missing_or_uncertain_field: invoice_number")
    if not inv_date or not str(inv_date).strip():
        reasons.append("missing_or_uncertain_field: invoice_date")
    elif not _is_valid_calendar_date(str(inv_date)):
        reasons.append(f"invalid_calendar_date: '{inv_date}'")
    if total is None:
        reasons.append("missing_or_uncertain_field: total")
    elif total < 0:
        reasons.append(f"negative_invoice_total: {total:.2f}")

    computed_lines_sum: Optional[float] = None
    if isinstance(raw_items, list):
        if len(raw_items) == 0:
            reasons.append("empty_line_items")
        else:
            running_sum = 0.0
            valid_line_totals = 0
            for idx, item in enumerate(raw_items, 1):
                if not isinstance(item, dict):
                    reasons.append(f"malformed_line_item: item #{idx} is not an object")
                    continue
                desc = str(_pick_first(item, ("description", "name", "item", "label")) or f"item #{idx}")
                qty = _parse_money_float(_pick_first(item, ("quantity", "qty", "units")))
                if qty is None:
                    qty = 1.0
                unit_price = _parse_money_float(_pick_first(item, ("unit_price", "price", "rate", "unit_cost")))
                line_total = _parse_money_float(_pick_first(item, ("amount", "line_total", "total", "extended_price")))

                if unit_price is not None and line_total is not None:
                    expected_lt = round(qty * unit_price, 2)
                    if abs(expected_lt - line_total) > 0.02:
                        reasons.append(
                            f"line_item_math_mismatch: '{desc}' ({qty:g} * {unit_price:.2f} = {expected_lt:.2f} != {line_total:.2f})"
                        )
                eff_lt = line_total if line_total is not None else (round(qty * unit_price, 2) if unit_price is not None else None)
                if eff_lt is None:
                    reasons.append(f"missing_line_item_amount: '{desc}'")
                else:
                    running_sum += eff_lt
                    valid_line_totals += 1
            if valid_line_totals > 0:
                computed_lines_sum = round(running_sum, 2)

    if computed_lines_sum is not None and subtotal is not None:
        if abs(computed_lines_sum - subtotal) > 0.02:
            reasons.append(
                f"subtotal_math_mismatch: sum(line_items)={computed_lines_sum:.2f} != stated subtotal={subtotal:.2f}"
            )

    base_subtotal = subtotal if subtotal is not None else computed_lines_sum
    if tax_rate_raw is not None and base_subtotal is not None and tax_amt is not None:
        rate_f = _parse_money_float(tax_rate_raw)
        if rate_f is not None:
            norm_rate = (rate_f / 100.0) if (rate_f > 1.0 or "%" in str(tax_rate_raw)) else rate_f
            expected_tax = round(base_subtotal * norm_rate, 2)
            if abs(expected_tax - tax_amt) > 0.05:
                reasons.append(
                    f"tax_math_mismatch: subtotal({base_subtotal:.2f}) * rate({norm_rate:.4f}) = {expected_tax:.2f} != stated tax({tax_amt:.2f})"
                )

    if base_subtotal is not None and total is not None:
        eff_tax = tax_amt if tax_amt is not None else 0.0
        expected_total = round(base_subtotal + eff_tax + shipping - discount, 2)
        if abs(expected_total - total) > 0.02:
            reasons.append(
                f"total_math_mismatch: expected {expected_total:.2f} "
                f"(subtotal {base_subtotal:.2f} + tax {eff_tax:.2f} + shipping {shipping:.2f} - discount {discount:.2f}) "
                f"!= stated total {total:.2f}"
            )

    if source_text and str(source_text).strip():
        src_blocks, _ = extract_untrusted_fn(source_text)
        src_corpus = "\n".join(src_blocks)
        src_low = normalize_ws_fn(src_corpus)
        src_figs = extract_figures_fn(src_corpus)
        if inv_no and str(inv_no).strip().lower() not in src_low:
            reasons.append(f"ungrounded_invoice_number: '{inv_no}' not found in `<UNTRUSTED_DATA_PAYLOAD>`")
        if total is not None and not figure_matches_fn("currency", total, src_figs, src_low, f"{total:.2f}"):
            reasons.append(f"ungrounded_invoice_total: '{total:.2f}' does not match `<UNTRUSTED_DATA_PAYLOAD>` figures")

    reported_conf_raw = _pick_first(parsed_rec, ("confidence", "confidence_score", "ocr_confidence"))
    if reported_conf_raw is not None:
        rc = _parse_money_float(reported_conf_raw)
        if rc is not None:
            base_conf = (rc / 100.0) if (rc > 1.0 or "%" in str(reported_conf_raw)) else rc
        else:
            base_conf = 0.5
    else:
        base_conf = 0.96

    penalty = 0.0
    for r in reasons:
        if "math_mismatch" in r or "ungrounded_" in r:
            penalty += 0.28
        else:
            penalty += 0.18
    if _OCR_UNCERTAINTY_RE.search(raw_excerpt) or _OCR_UNCERTAINTY_RE.search(str(source_text or "")):
        penalty += 0.20
        if not any("ocr_uncertainty" in r for r in reasons):
            reasons.append("ocr_uncertainty_markers_detected")

    confidence_score = round(max(0.0, min(1.0, base_conf - penalty)), 4)
    if confidence_score < float(confidence_threshold) and not reasons:
        reasons.append(f"low_confidence_score: {confidence_score:.2f} < threshold {confidence_threshold:.2f}")

    needs_review = bool(reasons) or confidence_score < float(confidence_threshold)
    doc_ref = str(document_ref or inv_no or company or "unidentified_document")
    queued_record: Optional[Dict[str, Any]] = None
    review_id = ""

    if needs_review and enqueue_on_flag:
        store = state_store or SQLITE_STATE_STORE
        queued_record = store.enqueue_human_review(
            record_type=record_type,
            source_tool=source_tool,
            document_ref=doc_ref,
            confidence_score=confidence_score,
            reasons=reasons,
            extracted_payload={
                "company_name": company,
                "invoice_number": inv_no,
                "invoice_date": inv_date,
                "subtotal": subtotal,
                "tax": tax_amt,
                "discount": discount,
                "shipping": shipping,
                "total": total,
                "computed_lines_sum": computed_lines_sum,
                "raw_record": parsed_rec,
            },
            raw_excerpt=(str(source_text or "")[:1000] or raw_excerpt),
        )
        review_id = str(queued_record.get("review_id", ""))

    advisory = ""
    if needs_review:
        advisory = (
            f"{HUMAN_REVIEW_FLAG} Hold Gate (`{record_type}` • ref=`{doc_ref}` • review_id=`{review_id or 'PENDING'}` • "
            f"confidence={confidence_score:.2f}): Auto-commit blocked; queued in SQLite `needs_human_review`. "
            f"Reasons: {'; '.join(reasons)}"
        )

    return {
        "verified": not needs_review,
        "needs_human_review": needs_review,
        "auto_commit_allowed": not needs_review,
        "review_id": review_id,
        "queued_record": queued_record,
        "record_type": record_type,
        "source_tool": source_tool,
        "document_ref": doc_ref,
        "confidence_score": confidence_score,
        "reasons": reasons,
        "flag": HUMAN_REVIEW_FLAG if needs_review else "",
        "advisory": advisory,
    }
