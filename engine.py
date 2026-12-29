"""Extract cited clauses, compare candidates and check their evidence."""
import hashlib
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
import json

import pymupdf

ROOT = Path(__file__).resolve().parent
CLOSE, OPEN = "Submission deadline", "Bid opening"
DATES = re.compile(
    r"(?<!\d)(\d{1,2})[./ -](\d{1,2}|[A-Za-z]{3,9})[./ -](20\d\d)\b"
    r"(?:[\s,]*(?:(?:at|and|by|up to)\s*)?(\d{1,2})[:.]?\s?(\d{2})\s*(am|pm)?)?", re.I)
OPENING = re.compile(r"\bopening\b|\bbids? open\b", re.I)
CLOSING = re.compile(r"\bclos(?:e|ing)\b|last date|submission (?:end|deadline)|bid end date|"
                     r"due date|deadline|submit(?:ted)? by|extended (?:until|till|to|upto|up to)", re.I)
FIELDS = {
    "Bid security": r"\bEMD\b|earnest money|bid security",
    "Turnover": r"\bturnover\b",
    "Warranty": r"\bwarranty\b",
    "Experience": r"past experience|years?[’']? (?:of )?experience|similar work",
    "Delivery period": r"delivery (?:schedule|period|within)|period of completion",
    "Order history": r"\borders? of\b",
    "Supplier eligibility": r"local supplier|eligibility (?:criteria|condition)|eligible to bid",
    "Calibration kit": r"\bcal(?:ibration)? kit\b",
    "Quantity": r"\b(?:quantity|quanytit|qty)\b",
    "Beam size": r"\bbeam size\b",
    "Measurement angles": r"\bmeasurement angles?\b",
    "Cooling capacity": r"second stage.*\bW\b",
    "Detector": r"alignment detector",
    "Bid validity": r"bid (?:offer )?validity",
    "Performance guarantee": r"performance (?:guarantee|security)",
}
TERMS = {name: re.compile(pattern, re.I) for name, pattern in FIELDS.items()}


def corpus():
    return json.loads((ROOT / "data/pairs.json").read_text())


def clock(text):
    values = []
    for d, m, y, h, minute, suffix in DATES.findall(text):
        try:
            month = int(m) if m.isdigit() else datetime.strptime(m[:3], "%b").month
            hour = int(h or 0)
            if suffix:
                hour = hour % 12 + 12 * (suffix.lower() == "pm")
            dt = datetime(int(y), month, int(d), hour, int(minute or 0))
            values.append(dt.strftime("%Y-%m-%d %H:%M" if h else "%Y-%m-%d"))
        except ValueError:
            continue
    return values


def category(text):
    if OPENING.search(text):
        return OPEN
    if CLOSING.search(text) and (not TERMS["Bid security"].search(text) or clock(text)):
        return CLOSE
    return next((k for k, v in TERMS.items() if v.search(text)), None)


def norm(s):
    return " ".join(s.casefold().split())


NEGATED = re.compile(
    r"\b(?:not|never|no longer)\s+(?:be\s+|been\s+|being\s+)?(?:extended|changed|revised|postponed)"
    r"|\bno\s+(?:further\s+)?(?:extension|change|revision)\b|\bremains?\s+unchanged\b"
    r"|\bextension\b.{0,35}\b(?:denied|rejected|withdrawn)\b", re.I)
WAIVER = re.compile(r"\b(?:not required|no longer required|not applicable|waiv(?:e[ds]?|er)|"
                    r"removed|deleted|omitted|exempt(?:ed|ion)?|nil|withdrawn)\b", re.I)
DATE_FIELDS = {CLOSE, OPEN}
MONEY_FIELDS = {"Bid security", "Turnover", "Performance guarantee"}


def canonical_id(tid):
    """Only reconcile the archive's TENDER + fiscal year separator."""
    return re.sub(r"^TENDER(?:\s+|\s*/\s*)(?=20\d{2}-\d{2}/)", "TENDER/", tid.strip().upper())


def comparable(field, value):
    text = norm(value)
    if field in MONEY_FIELDS:
        text = re.sub(r"(?:₹|\brs\.?|\binr\b)\s*", "inr ", text)
        # Validate Indian and western digit grouping before removing commas.
        text = re.sub(r"(?<![\d,])(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?![\d,])",
                      lambda m: m[0].replace(",", ""), text)
        text = re.sub(r"(?<=\d)\.00(?!\d)", "", text)
    return text


def fields(rows):
    """Keep repeated headers as separate candidates. Never infer deletion from absence."""
    result = []
    for idx, row in enumerate(rows):
        t = row["text"]
        field = category(t)
        if re.fullmatch(r"(?:deleted|removed|omitted)\.?", t, re.I) and result:
            if result[-1]["page"] == row["page"]:
                field = result[-1]["field"]
        if not field:
            continue
        value = t
        if field in (CLOSE, OPEN):
            times = clock(t)
            if not times or NEGATED.search(t):
                continue
            value = times[-1]
        result.append(dict(row, field=field, value=value, index=idx))
    return result


def candidates(pair):
    base = fields(pair["before"])
    amended = fields(pair["after"])
    for pos,new in enumerate(amended):
        same = [r for r in base if r["field"] == new["field"]]
        if not same:
            # No invented citation. The absence of a match cannot establish novelty.
            old = dict(field=new["field"], page=None, index=None, value="", text="")
        elif new["field"] in DATE_FIELDS:
            old = same[0]
        else:
            old = max(same, key=lambda x: SequenceMatcher(
                None, norm(x["text"]), norm(new["text"])).ratio())
        # A table often prints the existing quantity directly before its replacement.
        if same and new["field"]=="Quantity" and pos:
            prev=amended[pos-1]
            if prev["field"]=="Quantity" and prev["page"]==new["page"] and prev["index"]+1==new["index"]:
                old=next((x for x in same if norm(x["value"])==norm(prev["value"])),old)
        if new["field"]=="Bid security" and WAIVER.search(new["text"]) and same:
            amount=[r for r in same if re.search(r"(?:₹|rs[.]?|inr)\s*\d",r["text"],re.I)]
            if len({norm(x["text"]) for x in amount})==1:
                old=amount[0]
        if new["field"]=="Warranty" and "warranty shall cover" in norm(new["text"]):
            system=[x for x in same if "full system" in norm(x["text"])]
            if len(system)==1:
                old=system[0]
        event = hashlib.sha256(json.dumps(
            [pair["revision"], old, new], sort_keys=True).encode()).hexdigest()
        yield dict(event=event, tid=pair["tid"], field=new["field"], old=old, new=new)


def rule(c):
    a, b = (c[k]["value"] for k in ("old", "new"))
    field = c["field"]
    if field in DATE_FIELDS:
        # A date without a time supplies no evidence of a time-only change.
        return a != b and not (len(b) == 10 and a.startswith(b))
    if comparable(field, a) == comparable(field, b):
        return False
    if not a and field in MONEY_FIELDS and not re.search(r"₹|\b(?:inr|rs|usd|nil|waived|exempt)\b|%|:\s*\d", b, re.I):
        return False
    if WAIVER.search(b):
        return bool(a) or ":" in b
    return bool(re.search(r"\d|mandatory|equivalent|revised|shall|must|required", b, re.I))


def verified(pair, c):
    """Check provenance and support. This check cannot prove legal effect."""
    if pair["tid"] != c["tid"]:
        return False
    for key, side in (("old", "before"), ("new", "after")):
        evidence = c[key]
        idx = evidence["index"]
        if key == "old" and idx is None:
            if (evidence != dict(field=c["field"], page=None, index=None, text="", value="")
                    or any(r["field"] == c["field"] for r in fields(pair[side]))):
                return False
            continue
        if not isinstance(idx, int) or not 0 <= idx < len(pair[side]):
            return False
        raw = pair[side][idx]
        if raw["page"] != evidence["page"] or raw["text"] != evidence["text"]:
            return False
        if not evidence["text"].strip() or raw["page"] < 1:
            return False
        if evidence not in fields(pair[side]) or evidence["field"] != c["field"]:
            return False
    a, b = c["old"]["value"], c["new"]["value"]
    if comparable(c["field"], a) == comparable(c["field"], b):
        return False
    if c["field"] in DATE_FIELDS:
        if "extended" in c["new"]["text"].lower() and b < a[:len(b)]:
            return False
        return rule(c)
    return not re.search(r"\b(?:unchanged|no change|unaltered)\b", b, re.I)


def signature(text):
    # Preserve numbers, unit boundaries, negation and operators.
    return re.sub(r"\s*/\s*", "/", re.sub(r"\s+", " ", text.casefold().replace("•"," ").replace("●"," "))).strip()


NEGATION = re.compile(r"\b(?:no|not|never|without|neither|nor)\b")


def repeated_fragment(c, pages):
    if c["field"] in DATE_FIELDS or c["old"]["index"] is None:
        return False
    value=signature(c["new"]["text"])
    if c["field"]=="Order history":
        value=re.sub(r"^\([a-z]\)\s+", "", value)
    if c["field"]=="Beam size":
        value=re.sub(r"^ph/\s*\(s·mm²\),\s*", "",value)
    if value==signature(c["old"]["text"]):
        return True
    if len(value)<10 or WAIVER.fullmatch(value.rstrip(".")):
        return False
    # A substring can drop a qualifier that reverses the requirement.
    if NEGATION.findall(signature(c["old"]["text"])) != NEGATION.findall(value):
        return False
    # Restrict to the old field and its immediate continuation. Never compare
    # arbitrary distant lines or stitch across a page boundary.
    # A comma or decimal point inside a number is not a token boundary.
    start = r"(?<!\w)" + (r"(?<!\d[.,])" if value[0].isdigit() else "")
    end = r"(?!\w)" + (r"(?![.,]\d)" if value[-1].isdigit() else "")
    fragment = re.compile(start + re.escape(value) + end)
    for context in pages.get(c["field"],[]):
        if fragment.search(context):
            return True
    return False


def alerts(pair):
    pages={}
    rows=pair["before"]
    for row in fields(rows):
        i=row["index"]
        nearby=rows[max(0,i-2):i+4]
        text=" ".join(r["text"] for r in nearby if r["page"]==row["page"])
        pages.setdefault(row["field"],[]).append(signature(text))
    found = {}
    for c in candidates(pair):
        if rule(c) and not repeated_fragment(c,pages) and verified(pair, c):
            found[(c["field"], norm(c["new"]["value"]))] = c
    for c in found.values():
        field, old, new = c["field"], c["old"], c["new"]
        warnings = []
        if old["index"] is None:
            warnings.append("No matching clause was found in the original. Check whether this is a new requirement.")
        if field in DATE_FIELDS:
            others = [x["new"] for x in found.values() if x["field"] == field and x is not c]
            if others:
                c["alternatives"] = others
                warnings.append("The amendment gives competing dates. Check the source before choosing one.")
            if len(new["value"]) == 10:
                warnings.append("No time is shown with this date. Check the submission instructions.")
            if old["value"]:
                days = (datetime.fromisoformat(new["value"]) - datetime.fromisoformat(old["value"])).days
                if days < -180:
                    warnings.append("The date moves back more than six months. Check the year in both documents.")
        if warnings:
            c.update(ambiguous=True, warnings=warnings)
    return list(found.values())


def pdf_lines(content):
    if len(content) > 25 * 1024 * 1024 or b"%PDF-" not in content[:1024]:
        raise ValueError("Provide a PDF of up to 25 MB.")
    try:
        pdf = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise ValueError("Cannot open this PDF.") from exc
    rows = []
    with pdf:
        if pdf.needs_pass or not 1 <= len(pdf) <= 300:
            raise ValueError("Use an unlocked PDF with 1–300 pages.")
        for page in pdf:
            lines = [" ".join(s.split()) for s in page.get_text().replace("\u200b"," ").replace("\ufeff","").splitlines() if s.strip()]
            if not lines:
                raise ValueError(f"Page {page.number+1} has no extractable text. Check for scans or blank pages and use OCR first.")
            at = 0
            while at < len(lines):
                text = lines[at]
                at += 1
                # Join wrapped technical rows on the same page, never across a field boundary.
                if at < len(lines) and text.lower().endswith("beam") and lines[at].lower().startswith("size "):
                    text += " " + lines[at]
                    at += 1
                if at < len(lines) and lines[at].lower().startswith("quadrant alignment detector") and text.endswith("4"):
                    text += " " + lines[at]
                    at += 1
                if at < len(lines) and (lines[at].lower()=="or equivalent" or
                     (text.lower().endswith("measurement angles") and lines[at].lower().startswith("between "))):
                    text += " " + lines[at]
                    at += 1
                if at<len(lines) and re.search(r"\bEMD \(Earnest$",text,re.I) and lines[at].lower().startswith("money deposit"):
                    text+=" "+lines[at]
                    at+=1
                if at<len(lines) and text.lower().endswith("earnest money") and lines[at].lower().startswith("deposit"):
                    text+=" "+lines[at]
                    at+=1
                if category(text)=="Bid security" and re.search(r"\b(?:stands|is|has been)$",text,re.I):
                    for _ in range(9):
                        if at>=len(lines) or category(lines[at]) or text.endswith("."):
                            break
                        text+=" "+lines[at]
                        at+=1
                if at<len(lines) and (text.lower().endswith("calibration") and lines[at].lower().startswith("kit -") or
                        text.lower().endswith("kit -") and lines[at].lower().startswith("qty")):
                    text+=" "+lines[at]
                    at+=1
                if at<len(lines) and text.endswith("mother") and lines[at].startswith("liquor)"):
                    text+=" "+lines[at]
                    at+=1
                if "warranty shall cover" in text.lower() and text.endswith(","):
                    for _ in range(2):
                        if at >= len(lines) or category(lines[at]) not in (None, "Warranty"):
                            break
                        text += " " + lines[at]
                        at += 1
                        if text.endswith("."):
                            break
                if at+1<len(lines) and text.lower().startswith("• if the instrument") and "warranty period" in lines[at+1].lower():
                    text+=" "+" ".join(lines[at:at+2])
                    at+=2
                # Join a dated continuation before classifying an EMD heading.
                if (at < len(lines) and category(text) == "Bid security"
                        and CLOSING.search(text) and not category(lines[at]) and clock(lines[at])):
                    text += " " + lines[at]
                    at += 1
                field = category(text)
                if field == "Order history" and "orders of" in text.lower():
                    for _ in range(3):
                        if re.search(r"20\d{2}-\d{2}",text) or at>=len(lines) or category(lines[at]):
                            break
                        text += " " + lines[at]
                        at += 1
                if field in DATE_FIELDS and not NEGATED.search(text):
                    # A table row can span label, old date, unit and revised date.
                    # Stop at the next field or prose, even on the same page.
                    limit = min(at+6, len(lines))
                    while at < limit and len(clock(text)) < 2:
                        nxt = lines[at]
                        if category(nxt):
                            break
                        if clock(text) and not re.match(
                            r"^(?:(?:hours?|hrs?|am|pm)\b|(?:at\s+)?\d{1,2}[:.]\d{2}\b|"
                            r"\d{1,2}[./ -](?:\d{1,2}|[a-z]{3,9})[./ -]20\d\d\b)", nxt, re.I):
                            break
                        text += " " + nxt
                        at += 1
                elif field and field not in DATE_FIELDS and text.endswith(":") and at < len(lines) and not category(lines[at]):
                    text += " " + lines[at]
                    at += 1
                rows.append({"text": text, "page": page.number + 1})
    return rows


def matches(rows, tid):
    # Preserve punctuation and ID boundaries so ABC-12 never matches ABC-123.
    text = "\n".join(r["text"] for r in rows)
    normalized = canonical_id(tid)
    parts = [re.escape(part).replace(r"\ ", r"\s+") for part in normalized.split("/")]
    if re.match(r"^TENDER/20\d{2}-\d{2}/", normalized):
        pattern = r"TENDER(?:\s*/\s*|\s+)" + r"\s*/\s*".join(parts[1:])
    else:
        pattern = r"\s*/\s*".join(parts)
    return bool(re.search(r"(?<![\w/-])" + pattern + r"(?![\w/-])", text, re.I))


def ingest(tid, title, original, amendment, urls=("", "")):
    tid = canonical_id(tid)
    if not 4 <= len(tid) <= 120 or not re.search(r"\d", tid):
        raise ValueError("Enter a complete tender ID containing at least one digit.")
    if original == amendment:
        raise ValueError("The two documents are identical.")
    before, after = pdf_lines(original), pdf_lines(amendment)
    if not all(matches(side, tid) for side in (before, after)):
        raise ValueError("The same complete tender ID must appear in both PDFs.")
    hashes = [hashlib.sha256(doc).hexdigest() for doc in (original, amendment)]
    return dict(tid=tid, title=title.strip() or tid, before=before, after=after,
                revision=hashlib.sha256((tid + "".join(hashes)).encode()).hexdigest(),
                source="Downloaded PDFs" if urls[0] else "Local PDFs", hashes=hashes,
                original=urls[0], amendment=urls[1])



