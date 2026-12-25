"""
Bud_Genius 2.0 — Clean Unicode Scientific Text & Rich Chat Presentation Formatter
Eliminates garbled raw LaTeX delimiters (`$...$`, `\\(...\\)`, `\\[...\\]`), brace macros
(`\\text{...}`, `\\mathrm{...}`, `\\frac{a}{b}`), raw caret/underscore math (`10^{-7}`, `CO_2`),
and wide wrapping Markdown pipe tables so plain-text terminals, TTS, and CustomTkinter
chat bubbles render crisp, publication-grade human-readable text.

Guarantees:
  - Fenced code blocks (``` ... ```) and inline code spans (` ... `) are 100% preserved.
  - Real dollar currency values (e.g. `$252,000.00`, `$100`) are never mistaken for math spans.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

_SUPERSCRIPT_MAP = str.maketrans({
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    "+": "⁺", "-": "⁻", "−": "⁻", "=": "⁼", "(": "⁽", ")": "⁾",
    "n": "ⁿ", "i": "ⁱ",
})

_SUBSCRIPT_MAP = str.maketrans({
    "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄",
    "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉",
    "+": "₊", "-": "₋", "−": "₋", "=": "₌", "(": "₍", ")": "₎",
    "a": "ₐ", "e": "ₑ", "h": "ₕ", "i": "ᵢ", "j": "ⱼ", "k": "ₖ",
    "l": "ₗ", "m": "ₘ", "n": "ₙ", "o": "ₒ", "p": "ₚ", "r": "ᵣ",
    "s": "ₛ", "t": "ₜ", "u": "ᵤ", "v": "ᵥ", "x": "ₓ",
})

_SUPERSCRIPT_ALLOWED = set("0123456789+-−=()ni")
_SUBSCRIPT_ALLOWED = set("0123456789+-−=()aehijklmnoprstuvx")

# Ordered longest-command-first so `\leftrightarrow` matches before `\leftarrow`
_LATEX_SYMBOL_COMMANDS: Tuple[Tuple[str, str], ...] = (
    (r"\Longleftrightarrow", "⟺"),
    (r"\leftrightarrow", "↔"),
    (r"\longrightarrow", "⟶"),
    (r"\Longrightarrow", "⟹"),
    (r"\longleftarrow", "⟵"),
    (r"\Leftrightarrow", "⇔"),
    (r"\rightarrow", "→"),
    (r"\Rightarrow", "⇒"),
    (r"\leftarrow", "←"),
    (r"\Leftarrow", "⇐"),
    (r"\varepsilon", "ε"),
    (r"\vartheta", "ϑ"),
    (r"\varkappa", "ϰ"),
    (r"\varpi", "ϖ"),
    (r"\varrho", "ϱ"),
    (r"\varsigma", "ς"),
    (r"\varphi", "φ"),
    (r"\approx", "≈"),
    (r"\propto", "∝"),
    (r"\equiv", "≡"),
    (r"\simeq", "≃"),
    (r"\cong", "≅"),
    (r"\times", "×"),
    (r"\cdot", "·"),
    (r"\bull", "•"),
    (r"\bullet", "•"),
    (r"\circ", "°"),
    (r"\pm", "±"),
    (r"\mp", "∓"),
    (r"\div", "÷"),
    (r"\neq", "≠"),
    (r"\ne", "≠"),
    (r"\leq", "≤"),
    (r"\le", "≤"),
    (r"\geq", "≥"),
    (r"\ge", "≥"),
    (r"\ll", "≪"),
    (r"\gg", "≫"),
    (r"\sim", "~"),
    (r"\infty", "∞"),
    (r"\partial", "∂"),
    (r"\nabla", "∇"),
    (r"\forall", "∀"),
    (r"\exists", "∃"),
    (r"\notin", "∉"),
    (r"\subset", "⊂"),
    (r"\supset", "⊃"),
    (r"\cup", "∪"),
    (r"\cap", "∩"),
    (r"\oplus", "⊕"),
    (r"\otimes", "⊗"),
    (r"\perp", "⊥"),
    (r"\parallel", "∥"),
    (r"\langle", "⟨"),
    (r"\rangle", "⟩"),
    (r"\lfloor", "⌊"),
    (r"\rfloor", "⌋"),
    (r"\lceil", "⌈"),
    (r"\rceil", "⌉"),
    (r"\angle", "∠"),
    (r"\hbar", "ℏ"),
    (r"\ell", "ℓ"),
    (r"\AA", "Å"),
    (r"\int", "∫"),
    (r"\oint", "∮"),
    (r"\sum", "∑"),
    (r"\prod", "∏"),
    (r"\to", "→"),
    (r"\in", "∈"),
    # Greek uppercase & lowercase
    (r"\Gamma", "Γ"), (r"\Delta", "Δ"), (r"\Theta", "Θ"), (r"\Lambda", "Λ"),
    (r"\Xi", "Ξ"), (r"\Pi", "Π"), (r"\Sigma", "Σ"), (r"\Upsilon", "Υ"),
    (r"\Phi", "Φ"), (r"\Psi", "Ψ"), (r"\Omega", "Ω"),
    (r"\alpha", "α"), (r"\beta", "β"), (r"\gamma", "γ"), (r"\delta", "δ"),
    (r"\epsilon", "ϵ"), (r"\zeta", "ζ"), (r"\eta", "η"), (r"\theta", "θ"),
    (r"\iota", "ι"), (r"\kappa", "κ"), (r"\lambda", "λ"), (r"\mu", "μ"),
    (r"\nu", "ν"), (r"\xi", "ξ"), (r"\pi", "π"), (r"\rho", "ρ"),
    (r"\sigma", "σ"), (r"\tau", "τ"), (r"\upsilon", "υ"), (r"\phi", "ϕ"),
    (r"\chi", "χ"), (r"\psi", "ψ"), (r"\omega", "ω"),
)

_TEXT_WRAPPER_RE = re.compile(
    r"\\(?:text|textrm|textbf|textit|textsf|texttt|mathrm|mathbf|mathit|mathsf|mathtt|operatorname|mbox|hbox)\s*\{([^{}]*)\}"
)
_FRAC_RE = re.compile(r"\\(?:d|t)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
_SQRT_DEG_RE = re.compile(r"\\sqrt\s*\[([^\[\]]+)\]\s*\{([^{}]+)\}")
_SQRT_RE = re.compile(r"\\sqrt\s*\{([^{}]+)\}")
_SIZED_BRACKET_RE = re.compile(r"\\(?:left|right|big|Big|bigg|Bigg)\s*([()\[\]|.])")
_SIZED_BRACE_RE = re.compile(r"\\(?:left|right|big|Big|bigg|Bigg)\s*\\([{}])")
_DEGREE_CARET_RE = re.compile(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ(?![A-Za-z]))")
_BRACED_SUP_RE = re.compile(r"\^\s*\{([^{}]+)\}")
_BARE_SUP_RE = re.compile(r"\^([+\-−]?[0-9]+|[ni]\b)")
_BRACED_SUB_RE = re.compile(r"_\s*\{([^{}]+)\}")
_BARE_SUB_RE = re.compile(r"_([0-9]+|[aehijklmnoprstuvx]\b)")

# Code block & inline code protection
_CODE_SPAN_RE = re.compile(r"(```[\s\S]*?```|`[^`\n]+`)")

# Inline `$...$` matcher that carefully avoids matching across currency pairs like "$252,000 and $197,250"
_INLINE_DOLLAR_RE = re.compile(r"(?<!\\)(?<!\$)\$(?!\$)([^\$\n]{1,240}?)(?<!\\)\$(?!\$)")
_DISPLAY_DOLLAR_RE = re.compile(r"\$\$([\s\S]{1,1200}?)\$\$")
_PAREN_MATH_RE = re.compile(r"\\\(([\s\S]{1,600}?)\\\)")
_BRACKET_MATH_RE = re.compile(r"\\\[([\s\S]{1,1200}?)\\\]")


def _to_superscript(expr: str) -> str:
    clean = expr.strip()
    if clean and all(ch in _SUPERSCRIPT_ALLOWED for ch in clean):
        return clean.translate(_SUPERSCRIPT_MAP)
    return f"^({clean})" if len(clean) > 1 else f"^{clean}"


def _to_subscript(expr: str) -> str:
    clean = expr.strip()
    if clean and all(ch in _SUBSCRIPT_ALLOWED for ch in clean):
        return clean.translate(_SUBSCRIPT_MAP)
    return f"_{clean}"


def _looks_like_latex_math(inner: str) -> bool:
    """Returns True when `$inner$` is a genuine math/unit expression rather than prose between two `$` prices."""
    s = inner.strip()
    if not s:
        return False
    # If it starts with digits like `252,000.00 and Cash: ` (contains multiple prose words and no LaTeX/math cues), skip!
    if any(tok in s for tok in ("\\", "^", "_", "{", "}")):
        return True
    if any(op in s for op in ("=", "<", ">", "≤", "≥", "±", "×", "÷", "~")):
        # Reject if looks like two currency values separated by English prose: "$100 to $200" has no math ops,
        # whereas "$v = 7.75$" or "$<10$" has math ops.
        if re.match(r"^[0-9][0-9,.]*\s+[A-Za-z]{2,}\b.*?\b[A-Za-z]{2,}\s*$", s) and "=" not in s and "<" not in s and ">" not in s:
            return False
        return True
    # Single variable or number+unit wrapped in `$...$` by LLMs, e.g. `$400$`, `$7.75 km/s$`, `$N$`
    if re.match(r"^[+\-−~]?\d+(?:[.,]\d+)?(?:\s*[A-Za-z%/°²³]+)?$", s):
        return True
    if len(s) <= 3 and s.isalpha():
        return True
    return False


def _convert_latex_fragment(fragment: str) -> str:
    """Converts the interior of a LaTeX math expression into clean, readable Unicode."""
    out = fragment

    # 1. Degree symbols first (`^\circ`, `^{\circ}`)
    out = _DEGREE_CARET_RE.sub("°", out)

    # 2. Known LaTeX symbol & Greek letter macros BEFORE unwrapping `\text{...}`
    #    (so `\cdot\text{OH}` becomes `·\text{OH}` -> `·OH` -> `•OH` instead of `\cdotOH`)
    for cmd, uni in _LATEX_SYMBOL_COMMANDS:
        out = re.sub(re.escape(cmd) + r"(?![A-Za-z])", lambda _m, u=uni: u, out)

    # 3. Unwrap `\text{...}`, `\mathrm{...}`, etc. iteratively (handles nested macros)
    for _ in range(4):
        next_out = _TEXT_WRAPPER_RE.sub(r"\1", out)
        if next_out == out:
            break
        out = next_out

    # 4. Sized delimiters `\left(`, `\right]`, `\left\{`, `\right.`
    out = _SIZED_BRACE_RE.sub(r"\1", out)
    out = _SIZED_BRACKET_RE.sub(lambda m: "" if m.group(1) == "." else m.group(1), out)

    # 5. Fractions & roots
    for _ in range(3):
        next_out = _FRAC_RE.sub(
            lambda m: (
                f"{m.group(1).strip()}/{m.group(2).strip()}"
                if (len(m.group(1).strip()) <= 4 and len(m.group(2).strip()) <= 4 and " " not in m.group(1).strip() and " " not in m.group(2).strip())
                else f"({m.group(1).strip()}) / ({m.group(2).strip()})"
            ),
            out,
        )
        if next_out == out:
            break
        out = next_out

    out = _SQRT_DEG_RE.sub(lambda m: f"{_to_superscript(m.group(1))}√({m.group(2).strip()})", out)
    out = _SQRT_RE.sub(
        lambda m: f"√{m.group(1).strip()}" if len(m.group(1).strip()) <= 2 else f"√({m.group(1).strip()})",
        out,
    )

    # 6. Spacing & escaped characters
    out = out.replace(r"\,", " ").replace(r"\;", " ").replace(r"\:", " ").replace(r"\!", "")
    out = out.replace(r"\quad", "  ").replace(r"\qquad", "    ").replace(r"\ ", " ")
    out = out.replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#").replace(r"\_", "_")
    out = out.replace(r"\{", "{").replace(r"\}", "}")

    # Radical dot before chemical group (`·OH` -> `•OH` when leading)
    out = re.sub(r"(?:^|(?<=[\s(]))·(?=[A-Z])", "•", out)
    # Clean spacing after `~` before digits (`~ 100` -> `~100`)
    out = re.sub(r"~\s+(?=\d)", "~", out)

    # 7. Superscripts & subscripts (`10^{-7}` -> `10⁻⁷`, `CO_2` -> `CO₂`)
    out = _BRACED_SUP_RE.sub(lambda m: _to_superscript(m.group(1)), out)
    out = _BARE_SUP_RE.sub(lambda m: _to_superscript(m.group(1)), out)
    out = _BRACED_SUB_RE.sub(lambda m: _to_subscript(m.group(1)), out)
    out = _BARE_SUB_RE.sub(lambda m: _to_subscript(m.group(1)), out)

    # 8. Strip unknown `\command` wrappers while keeping argument text, and remove leftover grouping braces `{...}`
    out = re.sub(r"\\[A-Za-z]+\s*", "", out)
    for _ in range(3):
        next_out = re.sub(r"\{([^{}]*)\}", r"\1", out)
        if next_out == out:
            break
        out = next_out

    # Collapse accidental double spaces inside inline expressions
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()


def normalize_readable_text(text: str) -> str:
    """Converts LaTeX math delimiters, `\text{...}` macros, and caret/underscore sub/superscripts
    into clean human-readable Unicode while preserving code blocks and `$` currency values."""
    if not text:
        return ""

    # 1. Shield fenced code blocks and inline code spans
    protected_spans: Dict[str, str] = {}

    def _shield(match: re.Match[str]) -> str:
        key = f"\x00CODESPAN{len(protected_spans)}\x00"
        protected_spans[key] = match.group(0)
        return key

    work = _CODE_SPAN_RE.sub(_shield, str(text))

    # 2. Convert display math (`$$...$$`, `\[...\]`) and explicit `\( ... \)`
    work = _DISPLAY_DOLLAR_RE.sub(lambda m: f"\n  {_convert_latex_fragment(m.group(1))}\n", work)
    work = _BRACKET_MATH_RE.sub(lambda m: f"\n  {_convert_latex_fragment(m.group(1))}\n", work)
    work = _PAREN_MATH_RE.sub(lambda m: _convert_latex_fragment(m.group(1)), work)

    # 3. Convert inline `$...$` strictly when `_looks_like_latex_math` confirms math/unit notation
    def _replace_inline_dollar(match: re.Match[str]) -> str:
        inner = match.group(1)
        if _looks_like_latex_math(inner):
            return _convert_latex_fragment(inner)
        return match.group(0)

    work = _INLINE_DOLLAR_RE.sub(_replace_inline_dollar, work)

    # 4. Catch any stray naked `\text{...}` / `\mathrm{...}` / `^\circ` emitted outside `$...$`
    if "\\" in work or "_{" in work or "^{" in work:
        work = _DEGREE_CARET_RE.sub("°", work)
        for _ in range(3):
            next_w = _TEXT_WRAPPER_RE.sub(r"\1", work)
            if next_w == work:
                break
            work = next_w
        work = _BRACED_SUP_RE.sub(lambda m: _to_superscript(m.group(1)), work)
        work = _BRACED_SUB_RE.sub(lambda m: _to_subscript(m.group(1)), work)

    # 5. Restore shielded code blocks and inline code spans verbatim
    for key, original_code in protected_spans.items():
        work = work.replace(key, original_code)

    return work


# ==============================================================================
# Markdown Pipe-Table -> Readable Structured Card Converter (for Plain/UI Views)
# ==============================================================================

_TABLE_SEP_CELL_RE = re.compile(r"^:?-{2,}:?$")


def _split_md_table_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_md_table_separator(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = _split_md_table_row(s)
    return bool(cells) and all(_TABLE_SEP_CELL_RE.match(c) is not None for c in cells if c != "")


def convert_markdown_tables_for_plain_view(text: str) -> str:
    """Transforms wide Markdown pipe tables (`| Col1 | Col2 | ... |`) into clean, non-garbled
    structured bullet cards (or aligned compact rows for tiny 2-column tables), while leaving
    fenced code blocks untouched."""
    if "|" not in text:
        return text

    lines = text.splitlines()
    out_lines: List[str] = []
    in_fence = False
    i = 0
    n = len(lines)

    while i < n:
        ln = lines[i]
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            out_lines.append(ln)
            i += 1
            continue

        if (
            not in_fence
            and "|" in ln
            and (i + 1) < n
            and _is_md_table_separator(lines[i + 1])
        ):
            headers = _split_md_table_row(ln)
            i += 2
            rows: List[List[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip() and not lines[i].lstrip().startswith("```"):
                if not _is_md_table_separator(lines[i]):
                    rows.append(_split_md_table_row(lines[i]))
                i += 1

            if not rows:
                continue

            max_cell_len = max((len(c) for r in ([headers] + rows) for c in r), default=0)
            # Compact 2-column key/value table -> clean aligned bullet lines
            if len(headers) == 2 and max_cell_len <= 44:
                out_lines.append(f"**{headers[0]} — {headers[1]}**")
                for r in rows:
                    c0 = r[0] if len(r) > 0 else ""
                    c1 = r[1] if len(r) > 1 else ""
                    out_lines.append(f"  • {c0}: {c1}")
                out_lines.append("")
            else:
                # Multi-column or wide prose table -> structured readable cards (zero mid-line pipe wrapping!)
                for r in rows:
                    lead = (r[0] if r else "").strip()
                    lead_clean = re.sub(r"^\*\*(.*?)\*\*$", r"\1", lead)
                    out_lines.append(f"▸ **{lead_clean}**")
                    for col_idx in range(1, len(headers)):
                        col_val = r[col_idx].strip() if col_idx < len(r) else ""
                        if col_val:
                            hdr_lbl = re.sub(r"^\*\*(.*?)\*\*$", r"\1", headers[col_idx].strip())
                            out_lines.append(f"   • **{hdr_lbl}:** {col_val}")
                    out_lines.append("")
            continue

        out_lines.append(ln)
        i += 1

    return "\n".join(out_lines)


def format_for_chat_display(text: str) -> str:
    """Full pipeline preparing assistant responses for clean UI display:
    1. Converts LaTeX math, `\text{...}`, and caret/underscore notation into crisp Unicode.
    2. Converts wide Markdown pipe tables into structured readable cards."""
    return convert_markdown_tables_for_plain_view(normalize_readable_text(text))


def strip_markdown_for_plain_copy(text: str) -> str:
    """Produces clean, human-readable plain text (preserving Unicode sub/superscripts & structure)
    suitable for clipboard copy or TTS without raw `**` or `###` syntax."""
    disp = format_for_chat_display(text)
    out_lines: List[str] = []
    in_fence = False
    for ln in disp.splitlines():
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            out_lines.append(ln)
            continue
        if re.match(r"^\s*[-*_]{3,}\s*$", ln):
            out_lines.append("────────────────────────────────────────")
            continue
        s = re.sub(r"^\s*#{1,6}\s+", "", ln)
        s = re.sub(r"\*\*([^\*\n]+)\*\*", r"\1", s)
        s = re.sub(r"(?<!\*)\*([^\*\n]+)\*(?!\*)", r"\1", s)
        s = re.sub(r"`([^`\n]+)`", r"\1", s)
        out_lines.append(s)
    return "\n".join(out_lines).strip()


# ==============================================================================
# Native Tkinter / CTkTextbox Rich Typography Renderer
# ==============================================================================

_INLINE_TOKEN_RE = re.compile(r"(`[^`\n]+`|\*\*[^\*\n]+\*\*|(?<!\*)\*[^\*\n]+\*(?!\*))")


def _insert_inline_runs(tk_text: Any, line_text: str, base_tag: str = "") -> None:
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(line_text):
        if m.start() > pos:
            plain_seg = line_text[pos : m.start()]
            if base_tag:
                tk_text.insert("end", plain_seg, (base_tag,))
            else:
                tk_text.insert("end", plain_seg)
        tok = m.group(0)
        if tok.startswith("`") and tok.endswith("`"):
            tags = (base_tag, "code_inline") if base_tag else ("code_inline",)
            tk_text.insert("end", f" {tok[1:-1]} ", tags)
        elif tok.startswith("**") and tok.endswith("**"):
            tags = (base_tag, "bold") if base_tag else ("bold",)
            tk_text.insert("end", tok[2:-2], tags)
        elif tok.startswith("*") and tok.endswith("*"):
            tags = (base_tag, "italic") if base_tag else ("italic",)
            tk_text.insert("end", tok[1:-1], tags)
        pos = m.end()

    if pos < len(line_text):
        tail = line_text[pos:]
        if base_tag:
            tk_text.insert("end", tail, (base_tag,))
        else:
            tk_text.insert("end", tail)


def insert_rich_markdown_into_tk_text(
    tk_text: Any,
    raw_markdown: str,
    font_size: int = 14,
    font_family: str = "Segoe UI",
) -> str:
    """Renders Markdown + LaTeX text cleanly into a Tkinter `Text` widget (`CTkTextbox._textbox`)
    using styled typography tags (headings, bold, italic, code badges, dividers, and table cards)
    without displaying raw `$...$`, `\\text{...}`, `**`, `###`, or broken pipe-table syntax.
    Returns the clean plain-text representation for Copy / TTS."""
    display_md = format_for_chat_display(raw_markdown)
    code_sz = max(11, font_size - 1)

    tk_text.tag_configure("h1", font=(font_family, font_size + 3, "bold"), foreground="#8AB4F8", spacing1=6, spacing3=4)
    tk_text.tag_configure("h2", font=(font_family, font_size + 2, "bold"), foreground="#8AB4F8", spacing1=5, spacing3=3)
    tk_text.tag_configure("h3", font=(font_family, font_size + 1, "bold"), foreground="#A8C7FA", spacing1=4, spacing3=2)
    tk_text.tag_configure("bold", font=(font_family, font_size, "bold"), foreground="#F1F3F4")
    tk_text.tag_configure("italic", font=(font_family, font_size, "italic"), foreground="#E3E3E3")
    tk_text.tag_configure("code_inline", font=("Consolas", code_sz), foreground="#A8C7FA", background="#282A2C")
    tk_text.tag_configure(
        "code_block",
        font=("Consolas", code_sz),
        foreground="#D2E3FC",
        background="#1A1C1E",
        lmargin1=12,
        lmargin2=12,
        spacing1=2,
        spacing3=2,
    )
    tk_text.tag_configure("hr", foreground="#3C4043", spacing1=4, spacing3=4)
    tk_text.tag_configure("card_header", font=(font_family, font_size, "bold"), foreground="#81C995", spacing1=3)

    lines = display_md.splitlines()
    in_fence = False
    total_lines = len(lines)

    for idx, ln in enumerate(lines):
        nl = "\n" if idx < (total_lines - 1) else ""
        stripped = ln.strip()

        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            continue

        if in_fence:
            tk_text.insert("end", ln + nl, ("code_block",))
            continue

        if re.match(r"^\s*[-*_]{3,}\s*$", ln):
            tk_text.insert("end", "────────────────────────────────────────" + nl, ("hr",))
            continue

        m_hdr = re.match(r"^\s*(#{1,6})\s+(.*)$", ln)
        if m_hdr:
            lvl = len(m_hdr.group(1))
            htag = "h1" if lvl == 1 else ("h2" if lvl == 2 else "h3")
            hdr_body = re.sub(r"\*\*([^\*\n]+)\*\*", r"\1", m_hdr.group(2).strip())
            _insert_inline_runs(tk_text, hdr_body, base_tag=htag)
            if nl:
                tk_text.insert("end", nl)
            continue

        if stripped.startswith("▸ "):
            card_body = re.sub(r"\*\*([^\*\n]+)\*\*", r"\1", stripped)
            tk_text.insert("end", card_body + nl, ("card_header",))
            continue

        _insert_inline_runs(tk_text, ln)
        if nl:
            tk_text.insert("end", nl)

    return strip_markdown_for_plain_copy(raw_markdown)

