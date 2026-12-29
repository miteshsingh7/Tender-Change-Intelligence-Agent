"""Audit complete PDF binaries stored as 0o.pdf, 0a.pdf etc in manifest order."""
import json, sys, hashlib
from pathlib import Path
import pymupdf
from engine import ROOT, alerts, corpus, ingest, DATE_FIELDS

def audit(folder):
    labels=json.loads((ROOT/'data/labels.json').read_text())
    rows=[]
    for i,p in enumerate(corpus()):
        tid=p["tid"]
        gold=labels[tid]
        row=dict(index=i,tid=tid,split=gold['split'],targets=gold["changes"])
        rows.append(row)
        try:
            if folder.name=="downloads":
                expected=json.loads((ROOT/"data/full-audit.json").read_text())[i]
                assert expected["tid"]==tid
                files=[(folder/(h+".pdf")).read_bytes() for h in expected["hashes"]]
            else:
                files=[(folder/f'{i}{s}.pdf').read_bytes() for s in 'oa']
            row['hashes']=[hashlib.sha256(b).hexdigest() for b in files]
            row['pages']=[]
            for b in files:
                with pymupdf.open(stream=b,filetype='pdf') as doc:
                    row['pages'].append(len(doc))
            pair=ingest(tid,p['title'],*files)
            preds=alerts(pair)
            row['predictions']=[dict(field=c['field'],old_page=c['old']['page'],new_page=c['new']['page'],
                time=c['new']['value'] if c['field'] in DATE_FIELDS else None,flagged=bool(c.get('ambiguous'))) for c in preds]
            for t in row['targets']:
                matches=[c for c in preds if c['field']==t['field'] and (not t['new_time'] or c['new']['value']==t['new_time'])]
                t['field_hit']=bool(matches)
                t['pages_hit']=any(c['old']['page']==t['old_page'] and c['new']['page']==t['new_page'] for c in matches)
        except (ValueError,OSError,RuntimeError) as exc:
            row['error']=str(exc)
    return rows

if __name__=="__main__":
    rows=audit(Path(sys.argv[1]))
    print(json.dumps(rows,indent=2))
