"""Clause Drift Watch engine: split contract versions into clauses, align them, and flag meaning changes."""
from __future__ import annotations

import difflib
import html
import io
import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- loading


def docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf8", "ignore")
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        runs = re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S)
        paras.append(html.unescape("".join(runs)))
    return "\n".join(paras)


def load_text(name: str, data: bytes) -> str:
    low = name.lower()
    if low.endswith(".docx"):
        return docx_text(data)
    if low.endswith(".pdf"):
        import shutil
        import subprocess
        import tempfile

        if not shutil.which("pdftotext"):
            raise ValueError("PDF needs the 'pdftotext' tool (poppler). Save the contract as .docx or .txt instead.")
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(data)
            f.flush()
            return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, check=True).stdout
    return data.decode("utf-8", "replace")


def load_file(path: str | Path) -> str:
    p = Path(path)
    return load_text(p.name, p.read_bytes())


# ---------------------------------------------------------------- clause splitting

HEADING_SPAN = re.compile(r'<span([^>]*class="header_\d"[^>]*)>(.*?)</span>', re.S)
SPAN_ID = re.compile(r'id="([\d.]+)"')
NUM_RE = re.compile(r"^\s*(?:#+\s*)?(?:(?:section|article|clause)\s+)?(\d+(?:\.\d+)*)[.)]?\s+(.*)$", re.I)
LIST_RE = re.compile(r"^(\s*)(\d+)\.\s+(.*)$")


@dataclass
class Clause:
    number: str
    title: str
    text: str
    order: int

    @property
    def key(self) -> str:
        return norm_title(self.title) or f"#{self.number}"


def norm_title(t: str) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def clean_inline(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[*_`]+", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def split_clauses(raw: str) -> list[Clause]:
    """Split a contract into numbered clauses. Handles plain numbered text, markdown lists and Common Paper style spans."""
    lines = raw.replace("\r", "").split("\n")
    clauses: list[Clause] = []
    stack: list[int] = []  # nested list counters for markdown list numbering
    indent_levels: list[int] = []
    cur: Clause | None = None

    def flush():
        if cur and (cur.text.strip() or cur.title.strip()):
            cur.text = re.sub(r"\s+", " ", cur.text).strip()
            clauses.append(cur)

    for line in lines:
        span = HEADING_SPAN.search(line)
        num = None
        title = ""
        body = line
        if span:
            idm = SPAN_ID.search(span.group(1))
            num = idm.group(1) if idm else None
            title = clean_inline(span.group(2)).lstrip("# ").rstrip(".")
            body = line[span.end():]
            if not num:
                m = re.match(r"^\s*(?:#+\s*)?(\d+(?:\.\d+)*)\.?\s", clean_inline(line[: span.start()]) + " ")
                if m:
                    num = m.group(1)
            if not num:
                lm = LIST_RE.match(line)
                if lm:
                    num = _list_number(lm, stack, indent_levels)
            num = num or str(len(clauses) + 1)
        else:
            text = clean_inline(line)
            m = NUM_RE.match(text)
            if m and len(m.group(2)) > 0 and not re.match(r"^\d", m.group(2)):
                num = m.group(1)
                rest = m.group(2)
                # A short leading phrase ending in a period is a heading ("Fees. Customer will pay...")
                hm = re.match(r"^([A-Z][^.]{1,70})\.\s*(.*)$", rest)
                if hm and len(hm.group(1).split()) <= 8:
                    title, body = hm.group(1), hm.group(2)
                elif len(rest.split()) <= 8 and not rest.endswith("."):
                    title, body = rest.lstrip("# "), ""
                else:
                    title, body = "", rest
            else:
                body = text
        if num is not None:
            flush()
            cur = Clause(number=num, title=title, text=clean_inline(body), order=len(clauses))
        else:
            if cur is None:
                if not body.strip():
                    continue
                cur = Clause(number="0", title="Preamble", text="", order=0)
            cur.text += " " + clean_inline(body)
    flush()
    # A heading-only parent (e.g. "1. Service") with no body is kept but marked by empty text.
    return clauses


def _list_number(lm, stack, indent_levels) -> str:
    indent = len(lm.group(1).replace("\t", "    "))
    while indent_levels and indent < indent_levels[-1]:
        indent_levels.pop()
        stack.pop()
    if not indent_levels or indent > indent_levels[-1]:
        indent_levels.append(indent)
        stack.append(0)
    stack[-1] += 1
    return ".".join(str(n) for n in stack)


# ---------------------------------------------------------------- alignment


def tokens(s: str) -> list[str]:
    return re.findall(r"\$?\d[\d,]*(?:\.\d+)?%?|[A-Za-z]+(?:'[a-z]+)?|[^\sA-Za-z0-9]", s)


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, tokens(a.lower()), tokens(b.lower()), autojunk=False).ratio()


def align(old: list[Clause], new: list[Clause]) -> list[tuple[Clause | None, Clause | None]]:
    pairs: list[tuple[Clause | None, Clause | None]] = []
    used_new: set[int] = set()
    by_key: dict[str, list[int]] = {}
    for i, c in enumerate(new):
        if c.title:
            by_key.setdefault(c.key, []).append(i)
    matched_old: dict[int, int] = {}
    for oi, c in enumerate(old):
        if c.title and c.key in by_key:
            cands = [i for i in by_key[c.key] if i not in used_new]
            if cands:
                best = max(cands, key=lambda i: similarity(c.text, new[i].text) - 0.001 * abs(i - oi))
                matched_old[oi] = best
                used_new.add(best)
    # second pass: similarity for the rest
    for oi, c in enumerate(old):
        if oi in matched_old:
            continue
        best, score = None, 0.0
        for ni, n in enumerate(new):
            if ni in used_new:
                continue
            s = similarity(c.title + " " + c.text, n.title + " " + n.text)
            if s > score:
                best, score = ni, s
        if best is not None and score >= 0.55:
            matched_old[oi] = best
            used_new.add(best)
    for oi, c in enumerate(old):
        pairs.append((c, new[matched_old[oi]] if oi in matched_old else None))
    for ni, n in enumerate(new):
        if ni not in used_new:
            pairs.append((None, n))
    return pairs


# ---------------------------------------------------------------- meaning checks

STRONG = {"shall", "must", "will", "agrees", "required", "requires"}
WEAK = {"may", "can", "should", "might", "could"}
NEGATIONS = {"not", "no", "never", "without", "neither", "nor", "none", "cannot", "won't", "don't", "doesn't", "isn't"}
QUALIFIERS = {
    "reasonable": "reasonableness standard",
    "reasonably": "reasonableness standard",
    "material": "materiality threshold",
    "materially": "materiality threshold",
    "sole": "sole-discretion / exclusivity language",
    "solely": "exclusivity language",
    "only": "limiting word 'only'",
    "exclusively": "exclusivity language",
    "unless": "exception ('unless')",
    "except": "exception ('except')",
    "notwithstanding": "override ('notwithstanding')",
    "promptly": "timing standard ('promptly')",
    "immediately": "timing standard ('immediately')",
    "best": "effort standard ('best efforts')",
    "commercially": "effort standard ('commercially reasonable')",
    "discretion": "discretion language",
    "perpetual": "duration ('perpetual')",
    "irrevocable": "irrevocability",
    "exclusive": "exclusivity",
    "non-exclusive": "exclusivity",
    "all": "scope word 'all'",
    "any": "scope word 'any'",
    "including": "inclusion list",
}
RISK_TERMS = {
    "indemnify": "indemnity", "indemnifies": "indemnity", "indemnification": "indemnity", "indemnified": "indemnity",
    "liable": "liability", "liability": "liability", "damages": "damages", "consequential": "consequential damages",
    "cap": "liability cap", "warranty": "warranty", "warrants": "warranty", "terminate": "termination",
    "termination": "termination", "renew": "renewal", "renewal": "renewal", "automatically": "automatic renewal/action",
    "assign": "assignment", "assignment": "assignment", "confidential": "confidentiality", "governing": "governing law",
    "jurisdiction": "jurisdiction", "arbitration": "arbitration", "negligence": "negligence standard",
    "fraud": "fraud carve-out", "willful": "willful misconduct carve-out", "insurance": "insurance", "audit": "audit rights",
    "exclusive": "exclusivity", "penalty": "penalty", "interest": "late interest", "refund": "refund", "fees": "fees",
}
SECTION_REF = re.compile(r"^(?:\d{1,2}\.\d{1,2}|§\d+(?:\.\d+)*)$")


def _ref(low: list[str], toks: list[str], i: int) -> str:
    """Return the token, prefixed with § when it is a section reference ('Section 10')."""
    t = toks[i]
    if i > 0 and low[i - 1] in ("section", "sections", "§", "clause", "article", "paragraph"):
        return "§" + t
    return t
NUM_TOKEN = re.compile(r"^\$?\d[\d,]*(?:\.\d+)?%?$")
NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twelve", "thirty",
                "sixty", "ninety", "hundred", "thousand", "million", "twice", "double", "half"}
TIME_UNITS = {"day", "days", "month", "months", "year", "years", "week", "weeks", "hours", "hour", "business"}


@dataclass
class Flag:
    severity: str  # high | medium | low
    kind: str
    reason: str
    old: str = ""
    new: str = ""


@dataclass
class ClauseChange:
    status: str  # unchanged | moved | cosmetic | changed | added | removed
    old_number: str | None
    new_number: str | None
    title: str
    similarity: float
    flags: list[Flag] = field(default_factory=list)
    old_text: str = ""
    new_text: str = ""
    diff: list[list[str]] = field(default_factory=list)

    @property
    def severity(self) -> str:
        order = {"high": 3, "medium": 2, "low": 1}
        if not self.flags:
            return "none"
        return max(self.flags, key=lambda f: order[f.severity]).severity


def _counter(words):
    out: dict[str, int] = {}
    for w in words:
        out[w] = out.get(w, 0) + 1
    return out


def _context(toks: list[str], i: int, width: int = 6) -> str:
    return " ".join(toks[max(0, i - width): i + width + 1])


def _diff_ops(a_t, b_t):
    sm = difflib.SequenceMatcher(None, [t.lower() for t in a_t], [t.lower() for t in b_t], autojunk=False)
    return sm.get_opcodes()


def word_diff(a: str, b: str) -> list[list[str]]:
    a_t, b_t = a.split(), b.split()
    out = []
    sm = difflib.SequenceMatcher(None, a_t, b_t, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(["=", " ".join(a_t[i1:i2])])
        else:
            if i2 > i1:
                out.append(["-", " ".join(a_t[i1:i2])])
            if j2 > j1:
                out.append(["+", " ".join(b_t[j1:j2])])
    return out


SENT_SPLIT = re.compile(r"(?<=[.;:])\s+(?=(?:[a-z]\.\s|\([a-z0-9]+\)\s|[A-Z\"(]))")


def sentences(text: str) -> list[str]:
    return [x.strip() for x in SENT_SPLIT.split(text) if len(x.strip()) > 3]


def meaning_flags(old: str, new: str, ref_map: dict[str, str] | None = None) -> list[Flag]:
    """Sentence-level adds/removes first, then token-level checks on the sentences that survived."""
    so, sn = sentences(old), sentences(new)
    flags: list[Flag] = []
    scores = sorted(((similarity(x, y), i, j) for i, x in enumerate(so) for j, y in enumerate(sn)), reverse=True)
    mo: dict[int, int] = {}
    used: set[int] = set()
    for sc, i, j in scores:
        if sc < 0.5:
            break
        if i not in mo and j not in used:
            mo[i] = j
            used.add(j)
    for i, x in enumerate(so):
        if i not in mo:
            risk = _risky(x)
            flags.append(Flag("high" if risk or _has_modal(x) else "medium", "sentence_removed",
                              "A whole sentence was deleted" + (f" (it dealt with {', '.join(risk)})" if risk else "")
                              + "; whatever it promised or limited is gone.", x[:300], ""))
    for j, y in enumerate(sn):
        if j not in used:
            risk = _risky(y)
            flags.append(Flag("high" if risk or _has_modal(y) else "medium", "sentence_added",
                              "A new sentence was added" + (f" (it deals with {', '.join(risk)})" if risk else "")
                              + "; it may add a duty, limit or exception.", "", y[:300]))
    pairs = sorted(mo.items())
    keep_o = [so[i] for i, _ in pairs]
    keep_n = [sn[j] for _, j in pairs]
    return _dedupe(flags + token_flags(" ".join(keep_o), " ".join(keep_n), ref_map or {}))


def _has_modal(text: str) -> bool:
    return bool(set(w.lower() for w in tokens(text)) & (STRONG | WEAK | NEGATIONS))


EXCEPTION_WORDS = {"except", "unless", "notwithstanding", "excluding", "other", "provided"}


def token_flags(old: str, new: str, ref_map: dict[str, str] | None = None) -> list[Flag]:
    ref_map = ref_map or {}
    a_t, b_t = tokens(old), tokens(new)
    al, bl = [t.lower() for t in a_t], [t.lower() for t in b_t]
    flags: list[Flag] = []
    ops = _diff_ops(a_t, b_t)
    removed: list[tuple[str, int]] = []
    added: list[tuple[str, int]] = []
    for op, i1, i2, j1, j2 in ops:
        if op in ("delete", "replace"):
            removed += [(al[i], i) for i in range(i1, i2)]
        if op in ("insert", "replace"):
            added += [(bl[j], j) for j in range(j1, j2)]
    rem_words = [w for w, _ in removed]
    add_words = [w for w, _ in added]

    # 1. modal verbs: obligation strength
    rs, ad = set(rem_words), set(add_words)
    if rs & STRONG and ad & WEAK:
        i = next(i for w, i in removed if w in STRONG)
        j = next(j for w, j in added if w in WEAK)
        flags.append(Flag("high", "obligation_weakened",
                          f"A firm duty ('{a_t[i]}') became optional ('{b_t[j]}'), so the party may no longer be required to do it.",
                          _context(a_t, i), _context(b_t, j)))
    elif rs & WEAK and ad & STRONG:
        i = next(i for w, i in removed if w in WEAK)
        j = next(j for w, j in added if w in STRONG)
        flags.append(Flag("high", "obligation_strengthened",
                          f"An optional right ('{a_t[i]}') became a firm duty ('{b_t[j]}').",
                          _context(a_t, i), _context(b_t, j)))

    # 2. negation flips
    neg_old = sum(1 for w in al if w in NEGATIONS)
    neg_new = sum(1 for w in bl if w in NEGATIONS)
    neg_rem = [(w, i) for w, i in removed if w in NEGATIONS]
    neg_add = [(w, j) for w, j in added if w in NEGATIONS]
    if neg_rem and neg_new < neg_old:
        w, i = neg_rem[0]
        flags.append(Flag("high", "negation_removed",
                          f"The negative word '{a_t[i]}' was removed, which can reverse what the sentence allows or forbids.",
                          _context(a_t, i), ""))
    if neg_add and neg_new > neg_old:
        w, j = neg_add[0]
        flags.append(Flag("high", "negation_added",
                          f"The negative word '{b_t[j]}' was added, which can reverse what the sentence allows or forbids.",
                          "", _context(b_t, j)))

    # 3. numbers, money, percentages, durations
    for op, i1, i2, j1, j2 in ops:
        if op not in ("replace", "delete", "insert"):
            continue
        a_nums = [_ref(al, a_t, i) for i in range(i1, i2) if NUM_TOKEN.match(a_t[i]) or al[i] in NUMBER_WORDS]
        b_nums = [_ref(bl, b_t, j) for j in range(j1, j2) if NUM_TOKEN.match(b_t[j]) or bl[j] in NUMBER_WORDS]
        a_exc = any(w in EXCEPTION_WORDS for w in al[max(0, i1 - 8): i1 + 1])
        b_exc = any(w in EXCEPTION_WORDS for w in bl[max(0, j1 - 8): j1 + 1])
        if (a_exc or b_exc) and op != "equal":
            flags.append(Flag("medium", "exception_changed",
                              "The exceptions or carve-outs to this rule changed, so different situations are now excluded.",
                              _context(a_t, i1), _context(b_t, j1)))
        a_units = [al[i] for i in range(max(0, i1 - 2), min(len(al), i2 + 3)) if al[i] in TIME_UNITS]
        b_units = [bl[j] for j in range(max(0, j1 - 2), min(len(bl), j2 + 3)) if bl[j] in TIME_UNITS]
        a_refs = [x for x in a_nums if SECTION_REF.match(x)]
        b_refs = [x for x in b_nums if SECTION_REF.match(x)]
        a_vals = [x for x in a_nums if not SECTION_REF.match(x)]
        b_vals = [x for x in b_nums if not SECTION_REF.match(x)]
        mapped = [ref_map.get(x.lstrip("§"), x.lstrip("§")) for x in a_refs]
        renumber_only = sorted(mapped) == sorted(x.lstrip("§") for x in b_refs)
        if a_refs != b_refs and sorted(a_refs) != sorted(b_refs) and not renumber_only:
            flags.append(Flag("low", "cross_reference_changed",
                              f"A section cross-reference changed ('{' '.join(a_refs) or 'none'}' to '{' '.join(b_refs) or 'none'}'). "
                              "Check that it still points at the clause you expect.",
                              _context(a_t, i1), _context(b_t, j1)))
        if a_vals != b_vals:
            money = any("$" in x for x in a_vals + b_vals) or "dollars" in al[i1:i2 + 3] + bl[j1:j2 + 3]
            pct = any("%" in x for x in a_vals + b_vals) or "percent" in al[i1:i2 + 3] + bl[j1:j2 + 3]
            what = "dollar amount" if money else "percentage" if pct else "time period" if (a_units or b_units) else "number"
            flags.append(Flag("high", "number_changed",
                              f"The {what} changed from '{' '.join(a_vals) or 'none'}' to '{' '.join(b_vals) or 'none'}'.",
                              _context(a_t, i1), _context(b_t, j1)))
        if not (a_nums or b_nums) and a_units != b_units and (set(a_units) ^ set(b_units)) and op == "replace":
            flags.append(Flag("medium", "time_unit_changed",
                              f"The time unit changed ({', '.join(sorted(set(a_units)))} to {', '.join(sorted(set(b_units)))}).",
                              _context(a_t, i1), _context(b_t, j1)))

    # 4. qualifiers and scope words
    seen = set()
    for w, i in removed:
        if w in QUALIFIERS and w not in add_words and (w, "r") not in seen:
            seen.add((w, "r"))
            sev = "medium" if w not in ("all", "any", "including") else "low"
            flags.append(Flag(sev, "qualifier_removed", f"Removed {QUALIFIERS[w]}; the standard or scope of the duty changed.",
                              _context(a_t, i), ""))
    for w, j in added:
        if w in QUALIFIERS and w not in rem_words and (w, "a") not in seen:
            seen.add((w, "a"))
            sev = "medium" if w not in ("all", "any", "including") else "low"
            flags.append(Flag(sev, "qualifier_added", f"Added {QUALIFIERS[w]}; the standard or scope of the duty changed.",
                              "", _context(b_t, j)))

    # 5. risk terms appear or disappear
    old_c, new_c = _counter(al), _counter(bl)
    for term, label in RISK_TERMS.items():
        if old_c.get(term, 0) and not new_c.get(term, 0):
            i = al.index(term)
            flags.append(Flag("medium", "risk_term_removed", f"'{a_t[i]}' ({label}) no longer appears in this clause.",
                              _context(a_t, i), ""))
        elif new_c.get(term, 0) and not old_c.get(term, 0):
            j = bl.index(term)
            flags.append(Flag("medium", "risk_term_added", f"'{b_t[j]}' ({label}) now appears in this clause.",
                              "", _context(b_t, j)))

    # 6. party swap: who carries the duty
    parties = [w for w in set(al) | set(bl) if w in {"customer", "provider", "vendor", "supplier", "licensee", "licensor",
                                                      "buyer", "seller", "contractor", "client", "company", "discloser",
                                                      "recipient", "tenant", "landlord", "employer", "employee", "owner"}]
    for p in parties:
        delta = new_c.get(p, 0) - old_c.get(p, 0)
        if abs(delta) >= 1:
            for q in parties:
                if q != p and (new_c.get(q, 0) - old_c.get(q, 0)) * delta < 0 and p < q:
                    flags.append(Flag("high", "party_shift",
                                      f"References moved between '{p}' and '{q}', so a right or duty may now belong to the other side.",
                                      "", ""))
    return _dedupe(flags)


def _dedupe(flags: list[Flag]) -> list[Flag]:
    out, seen = [], set()
    for f in flags:
        k = (f.kind, f.reason)
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def normalize_for_cosmetic(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9$% ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def compare(old_text: str, new_text: str) -> list[ClauseChange]:
    old, new = split_clauses(old_text), split_clauses(new_text)
    changes: list[ClauseChange] = []
    pairs = align(old, new)
    ref_map: dict[str, str] = {}
    for o, n in pairs:
        if o and n and o.number != "0":
            ref_map.setdefault(o.number, n.number)
            ref_map.setdefault(o.number.split(".")[0], n.number.split(".")[0])
    for o, n in pairs:
        if o and n:
            sim = round(similarity(o.text, n.text), 3)
            title = n.title or o.title
            if o.text == n.text:
                status = "unchanged" if o.number == n.number else "moved"
                flags = []
            elif normalize_for_cosmetic(o.text) == normalize_for_cosmetic(n.text):
                status, flags = "cosmetic", []
            else:
                flags = meaning_flags(o.text, n.text, ref_map)
                status = "changed" if flags else "cosmetic"
                if not flags and sim < 0.9:
                    status = "changed"
                    flags = [Flag("low", "reworded", "Wording changed without a specific meaning signal; skim it.")]
            if status in ("unchanged", "cosmetic") and o.number != n.number:
                status = "moved" if status == "unchanged" else status
            if status == "cosmetic" and o.title != n.title and o.title and n.title:
                flags.append(Flag("low", "heading_changed", f"Heading changed from '{o.title}' to '{n.title}'."))
            changes.append(ClauseChange(status, o.number, n.number, title, sim, flags, o.text, n.text,
                                        word_diff(o.text, n.text) if status not in ("unchanged", "moved") else []))
        elif o:
            changes.append(ClauseChange("removed", o.number, None, o.title, 0.0,
                                        [Flag("high" if _risky(o.text) else "medium", "clause_removed",
                                              "This clause was deleted" + (" and it carried risk terms ("
                                                                           + ", ".join(_risky(o.text)) + ")." if _risky(o.text) else "."))],
                                        o.text, ""))
        else:
            changes.append(ClauseChange("added", None, n.number, n.title, 0.0,
                                        [Flag("high" if _risky(n.text) else "medium", "clause_added",
                                              "New clause" + (" with risk terms (" + ", ".join(_risky(n.text)) + ")." if _risky(n.text) else "."))],
                                        "", n.text))
    return changes


def _risky(text: str) -> list[str]:
    words = set(w.lower() for w in tokens(text))
    return sorted({RISK_TERMS[w] for w in words if w in RISK_TERMS})[:5]


def summarize(changes: list[ClauseChange]) -> dict:
    counts: dict[str, int] = {}
    sev: dict[str, int] = {"high": 0, "medium": 0, "low": 0}
    for c in changes:
        counts[c.status] = counts.get(c.status, 0) + 1
        if c.severity in sev:
            sev[c.severity] += 1
    return {"clauses": len(changes), "by_status": counts, "by_severity": sev}


def compare_versions(versions: list[tuple[str, str]]) -> dict:
    """versions: list of (label, text) in chronological order. Compares each consecutive pair."""
    if len(versions) < 2:
        raise ValueError("Give at least two versions to compare.")
    steps = []
    for (la, ta), (lb, tb) in zip(versions, versions[1:]):
        ch = compare(ta, tb)
        steps.append({"from": la, "to": lb, "summary": summarize(ch),
                      "changes": [dict(asdict(c), severity=c.severity) for c in ch]})
    return {"versions": [v[0] for v in versions], "steps": steps}
