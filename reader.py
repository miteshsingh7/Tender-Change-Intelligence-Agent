"""Pure presentation helpers. Never interpolate unescaped document text."""
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from html import escape
import re
from urllib.parse import urlsplit

from engine import DATE_FIELDS, category

_DATE = re.compile(
    r"\b\d{1,2}[./ -](?:\d{1,2}|[a-z]{3,9})[./ -]20\d\d\b"
    r"(?:[ ,]*(?:(?:at|by|and)\s+)?\d{1,2}[:.]?\s?\d{2}\s*(?:am|pm|hours|hrs)?)?", re.I)
_WORD = re.compile(r"\s+|\w+(?:[.,]\d+)*|[^\s]")


def highlight(change, side):
    text = change[side]["text"]
    if change["field"] in DATE_FIELDS:
        matches = list(_DATE.finditer(text))
        if matches:
            m = matches[-1]
            return f"{escape(text[:m.start()])}<mark>{escape(m[0])}</mark>{escape(text[m.end():])}"
        return escape(text)
    other = change["old" if side == "new" else "new"]["text"]
    a, b = _WORD.findall(other), _WORD.findall(text)
    result = []
    for mode, _, _, lo, hi in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        raw = "".join(b[lo:hi])
        result.append(escape(raw) if mode == "equal" or not raw.strip() else f"<mark>{escape(raw)}</mark>")
    return "".join(result)


def calendar(old, new):
    days = abs((new.date() - old.date()).days)
    if not 1 <= days <= 14:
        return ""
    pad = max(1, (13-days)//2)
    start = min(old, new).date()
    cells = []
    for j in range(-pad, days + pad + 1):
        date = start + timedelta(days=j)
        classes = ["cell", "span" if 0 <= j <= days else "pad"]
        if j in (0, days):
            classes += ["start" if j == 0 else "end", "origin" if date == old.date() else "revised"]
        caption = date.strftime("%b" if date.day == 1 else "%a")
        cells.append(f'<div class="{" ".join(classes)}"><small>{caption}</small>'
                     f'<span class="track"><b>{date.day}</b></span></div>')
    wide = "wide" if days > 10 else ""
    return f'<div class="calendar {wide}" aria-hidden="true">{"".join(cells)}</div>'


def stamp(name, value):
    dt = datetime.fromisoformat(value)
    when = dt.strftime("%H:%M") if len(value)>10 else "Time unspecified"
    return (f'<div class="stamp"><small>{name}</small>'
            f'<div class="date">{dt.day} {dt:%b %Y}</div>'
            f'<div class="weekday">{dt:%A} · {when}</div></div>')


def evidence(pair, c, side):
    key = "original" if side=="old" else "amendment"
    row = c[side]
    page = row["page"]
    label = key.title() + (f" <i>p. {int(page)}</i>" if page else "")
    url = pair.get(key, "")
    citation = f'<span class="cite">{label}</span>'
    if url and urlsplit(url).scheme == "https":
        href = escape(url) + (f"#page={int(page)}" if page else "")
        citation = f'<a class="cite" target="_blank" rel="noopener noreferrer" href="{href}">{label} ↗</a>'
    content = highlight(c, side) if page else "No matching clause found. Check the original PDF."
    if side == "new" and row["text"].lower().strip(".") == "deleted" and row["index"]:
        # Snapshot indices refer to full PDFs. Archive pairs contain excerpts.
        rows = pair["after"]
        matches = [i for i, item in enumerate(rows)
                   if item["page"] == page and item["text"] == row["text"]]
        if "hashes" in pair:
            matches = [i for i in matches if i == row["index"]]
        if len(matches) == 1 and matches[0] > 0:
            previous = rows[matches[0] - 1]
            if previous["page"] == page and category(previous["text"]) == c["field"]:
                content = escape(previous["text"]) + " · " + content
    return f'<section class="pane {side}">{citation}<div class="reading">{content}</div></section>'


def sheet(pair, c):
    dates = ""
    summary = ""
    css = ""
    if c["field"] in DATE_FIELDS and c["old"]["value"]:
        old, new = c["old"]["value"], c["new"]["value"]
        a, b = datetime.fromisoformat(old), datetime.fromisoformat(new)
        shift = (b.date()-a.date()).days
        summary = "Time changed"
        if shift:
            unit = "day" if abs(shift) == 1 else "days"
            summary = f"{abs(shift)} {unit} {'later' if shift>0 else 'earlier'}"
            css = "earlier" if shift < 0 else ""
        dates = ('<div class="dates">' + stamp("Original",old)
                 + '<span class="arrow" aria-hidden="true">⟶</span>' + stamp("Revised",new) + '</div>')
        if not c.get("ambiguous"):
            dates += calendar(a,b)
    if c.get("ambiguous"):
        summary = "Check manually"
    evidence_class = "" if dates else "technical"
    return (f'<div class="sheet"><div class="subject"><span class="field-name">{escape(c["field"])}</span>'
            f'<span class="shift {css}">{summary}</span></div>{dates}'
            f'<div class="evidence {evidence_class}">{evidence(pair,c,"old")}{evidence(pair,c,"new")}</div></div>')

