"""Build the standalone review queue from hash-checked source PDFs."""
from pathlib import Path
import hashlib,json,sys
from engine import ROOT,corpus,ingest,alerts

def build(folder):
    source=json.loads((ROOT/"data/full-audit.json").read_text())
    rows=[]
    for i,p in enumerate(corpus()):
        docs=[]
        for side,h in zip("oa",source[i]["hashes"]):
            path=folder/(h+".pdf")
            if not path.is_file():
                path=folder/f"{i}{side}.pdf"
            data=path.read_bytes()
            if hashlib.sha256(data).hexdigest()!=h:
                raise ValueError("Unexpected source revision for "+p["tid"])
            docs.append(data)
        pair=ingest(p["tid"],p["title"],*docs,(p["original"],p["amendment"]))
        for change in alerts(pair):
            rows.append(dict(change,title=p["title"],original=p["original"],amendment=p["amendment"]))
    (ROOT/"data/review.json").write_text(json.dumps(rows,indent=2))
    from export import export
    export()
    print(len(rows),"alerts")
if __name__=="__main__":
    build(Path(sys.argv[1]))
