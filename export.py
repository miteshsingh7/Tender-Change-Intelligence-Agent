"""Export the archived pairs and rule findings for offline inspection."""
import csv
import json
from engine import ROOT, alerts, corpus


def export():
    pairs = corpus()
    events = []
    with (ROOT / "Tender-Pairs.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["Tender ID", "Short title", "Original PDF", "Amendment PDF",
                         "Original pages", "Amended pages", "Selected changes", "Archive"])
        for pair in pairs:
            found = alerts(pair)
            writer.writerow([pair["tid"], pair["title"], pair["original"], pair["amendment"],
                             ", ".join(str(c["old"]["page"]) for c in found),
                             ", ".join(str(c["new"]["page"]) for c in found),
                             " | ".join(c["field"] for c in found), pair["archive"]])
            for c in found:
                events.append(dict(c, title=pair["title"], original=pair["original"],
                                   amendment=pair["amendment"]))
    events=json.loads((ROOT/"data/review.json").read_text())
    template = (ROOT / "viewer.template").read_text().replace("__SHEET_CSS__", (ROOT / "sheet.css").read_text())
    (ROOT / "Tender-Desk.html").write_text(template.replace("__EVENTS__", json.dumps(events).replace("<", r"\u003c")))


if __name__ == "__main__":
    export()



