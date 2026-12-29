"""Run a tender-disjoint benchmark on curated passages, never on reviewer decisions."""
from collections import Counter
import json
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from engine import ROOT, candidates, corpus, rule, verified


def features(c):
    # Lexical changes, with no tender IDs, page numbers, labels or split metadata.
    def tokens(k):
        return Counter(re.findall(r"[\w]+", c[k]["text"].lower()))
    a, b = tokens("old"), tokens("new")
    return " ".join(["field_" + c["field"].replace(" ", "_"),
                     *("add_" + t for t in (b-a).elements()),
                     *("drop_" + t for t in (a-b).elements()),
                     "identical" if a == b else "different"])


def target(c, expected):
    """Return the reference event for this particular clause pair, or None."""
    return next((j for j, item in enumerate(expected)
                 if item["field"] == c["field"]
                 and item["old_index"] == c["old"]["index"]
                 and item["new_index"] == c["new"]["index"]
                 and (not item["new_time"] or item["new_time"] == c["new"]["value"])), None)


def fit(pairs, labels):
    training = [(features(c), int(target(c, labels[p["tid"]]["changes"]) is not None))
                for p in pairs if labels[p["tid"]]["split"] == "train" for c in candidates(p)]
    x, y = zip(*training)
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                          LogisticRegression(class_weight="balanced", random_state=7, max_iter=500))
    return model.fit(x, y)


def assess(pairs, labels, model):
    test = [p for p in pairs if labels[p["tid"]]["split"] == "test"]
    cases = [(p, c) for p in test for c in candidates(p)]
    expected = sum(len(labels[p["tid"]]["changes"]) for p in test)
    predictions = model.predict([features(c) for _, c in cases])
    results = []
    for name, flags in [
        ("Text diff", [c["old"]["text"] != c["new"]["text"] for _, c in cases]),
        ("Rules", [rule(c) for _, c in cases]),
        ("Classifier", predictions),
        ("Classifier + evidence check", [flag and verified(p, c)
                                         for flag, (p, c) in zip(predictions, cases)]),
        ("Rules + evidence check", [rule(c) and verified(p, c) for p, c in cases]),
    ]:
        seen = set()
        cited = count = 0
        errors = []
        for flag, (pair, c) in zip(flags, cases):
            if not flag:
                continue
            count += 1
            tid = pair["tid"]
            items = labels[tid]["changes"]
            j = target(c, items)
            if j is None or (tid, j) in seen:
                errors.append(f"{tid} | false alert | {c['field']}")
                continue
            seen.add((tid, j))
            ref = items[j]
            cited += int(all(c[k]["page"] == ref[k+"_page"]
                             and c[k]["text"] == pair[side][ref[k+"_index"]]["text"]
                             for k, side in (("old", "before"), ("new", "after"))))
        for pair in test:
            tid = pair["tid"]
            for j, ref in enumerate(labels[tid]["changes"]):
                if (tid, j) not in seen:
                    errors.append(f"{tid} | missed | {ref['field']}")
        results.append(dict(method=name, critical_recall=len(seen)/expected,
                            false_alerts=count-len(seen), citation_accuracy=cited/count if count else None,
                            detected=len(seen), alerts=count, correct_citations=cited, errors=errors))
    return dict(test_tenders=len(test), expected=expected, candidates=len(cases), results=results)


def evaluate():
    pairs = corpus()
    labels = json.loads((ROOT / "data/labels.json").read_text())
    return assess(pairs, labels, fit(pairs, labels))


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))

