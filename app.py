"""Tender review app. Run from the project directory with Streamlit."""
import html
import json
import os
from datetime import datetime
import streamlit as st

import database as db
from engine import canonical_id, CLOSE, OPEN, ROOT, alerts, corpus, ingest
from evaluate import fit, features

from reader import sheet

st.set_page_config(page_title="Tender Desk",page_icon=":material/difference:",layout="wide")
st.markdown("<style>"+(ROOT/"sheet.css").read_text()+"""
.block-container{max-width:985px;padding:3.2rem 4rem 2rem}
[data-testid="stSidebar"]{border-right:1px solid #dcdfd7}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:1.1rem 1.3rem 2rem}
[data-testid="stSidebar"] [role="radiogroup"]{gap:0}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:8px 10px;width:100%;border-radius:3px}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#dfece2;color:#124834;box-shadow:inset 3px 0 #1b6349}
[data-testid="stSidebar"] [role="radiogroup"] label>div:first-child{position:absolute;opacity:0;width:1px}
[data-testid="stSidebar"] [role="radiogroup"] label:focus-within{outline:1px solid #397459}
[data-testid="stSidebar"] [role="radiogroup"] label p{font-size:14px;line-height:1.4}
.st-key-queue [role="radiogroup"] label{border-bottom:1px solid #d5dbd2;padding:12px!important;border-radius:0!important}
[data-testid="stMetricValue"]{font-size:1.2rem}
[data-testid="stMetricLabel"] p{color:#5a665c;font-size:13px}
[data-testid="stBaseButton-primaryFormSubmit"]{font-weight:600}
.stMain h1,.stMain h2,.stMain h3,.headline{font-family:"Iowan Old Style",Georgia,serif;font-weight:500;color:#202922;letter-spacing:-.85px}
.headline{font-size:clamp(28px,3.3vw,42px);line-height:1.14;margin:2px 0 9px;overflow-wrap:anywhere}
.reference{display:flex;align-items:center;flex-wrap:wrap;gap:10px;color:#56635a;font:12px/1.5 SFMono-Regular,Consolas,monospace;overflow-wrap:anywhere}
.reference span{font:13px -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}
.brand{margin:-3px 0 5px;background:#123e33;color:#fffef4;display:flex;align-items:center;gap:11px;padding:13px 16px;font:600 23px Georgia,serif;letter-spacing:-.7px}
.sidebar-heading{font-size:17px;font-weight:600;letter-spacing:-.35px;margin-top:8px}
@media(max-width:760px){.block-container{padding:3.6rem 1rem 1.5rem}.headline{font-size:29px}}
</style>""",unsafe_allow_html=True)

@st.cache_resource
def benchmark():
    return fit(corpus(), json.loads((ROOT/"data/labels.json").read_text()))


@st.cache_data
def archived():
    snapshot=json.loads((ROOT/"data/review.json").read_text())
    pairs=corpus()
    for pair in pairs:
        pair["tid"]=canonical_id(pair["tid"])
    return [(p,[r for r in snapshot if r["tid"]==p["tid"]]) for p in pairs]


def display(c, side):
    value = c[side]["value"]
    if c[side]["index"] is None:
        return "No matching clause"
    if c["field"] in (CLOSE, OPEN):
        return datetime.fromisoformat(value).strftime("%d %b %Y · %H:%M" if len(value)>10 else "%d %b %Y")
    return value


def comparison(p,c):
    if c.get("warnings"):
        st.warning(" ".join(c["warnings"]))
    st.markdown(sheet(p,c),unsafe_allow_html=True)
    for other in c.get("alternatives",[]):
        st.caption(f'Other date on page {other["page"]} · {other["value"]}')
        st.text(other["text"])


db.setup()
watched, reviews, uploads = db.state()
sources={(p["tid"],p["original"],p["amendment"]) for p in uploads}
cases = [(p, alerts(p)) for p in uploads] + [(p,r) for p,r in archived() if (p["tid"],p["original"],p["amendment"]) not in sources]

def ask_model(left,right):
    if not left.strip() or not right.strip():
        st.caption("Both source passages are needed to compare meaning.")
        return
    st.caption("Optional local AI. Verify its interpretation against both passages before deciding.")
    if st.button("Compare meaning"):
        from semantic import assess
        try:
            with st.spinner("Reading the two passages locally…"):
                verdict=assess(left,right)
            st.text("Model suggestion · "+verdict.title())
        except ValueError as exc:
            st.warning(str(exc))
all_changes = [(p,c) for p,changes in cases for c in changes]


def status(c):
    return reviews.get(c["event"], ("Pending", "", ""))[0]


with st.sidebar:
    st.markdown("""<div class="brand"><svg width="28" height="29" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <path d="M2 9 23 3l6 21L8 30z" fill="#e9c275"/><path d="M7 3h21v24H7z" stroke="#123e33" stroke-width="1.8" fill="#f3f4e9"/>
    <path d="M12 9h11M12 14h11M12 19h7" stroke="#16473b" stroke-width="1.7"/></svg>Tender Desk</div>""",unsafe_allow_html=True)
    page = st.radio("Workspace",["Review queue","Compare PDFs","Watchlist","Evaluation"],label_visibility="collapsed")
    if page=="Review queue":
        with st.expander("Filters and counts"):
            kind = st.selectbox("Change type", ["All types"] + sorted({c["field"] for _,c in all_changes}))
            scope = st.selectbox("Source", ["All tenders","Watchlist","Imports","Archive"])
            a,b = st.columns(2)
            a.metric("Tenders",len({p["tid"] for p,_ in cases}))
            b.metric("Pending",sum(status(c)=="Pending" for _,c in all_changes))
            a,b = st.columns(2)
            a.metric("Confirmed",sum(status(c)=="Confirmed" for _,c in all_changes))
            b.metric("Watching",len(watched))
    else:
        st.caption(f"50 archive pairs · {len(uploads)} imports")
        st.caption("Saved in PostgreSQL" if os.getenv("DATABASE_URL") else "Saved locally in SQLite")
        st.link_button("Issuer archive","https://iitpkd.ac.in/closed-tenders",icon=":material/open_in_new:")

if page == "Compare PDFs":
    st.title("Compare PDFs")
    st.write("Import two text-based documents. The same tender ID must appear in both files.")
    with st.form("upload"):
        l, r = st.columns(2)
        tid = l.text_input("Tender ID", placeholder="2026_ABC_123456_1")
        title = r.text_input("Short title")
        original = l.file_uploader("Original tender", type="pdf")
        amendment = r.file_uploader("Amendment", type="pdf")
        st.caption("The app stores extracted text and document hashes. Original PDF files stay on your device.")
        submit = st.form_submit_button("Compare and save", type="primary")
    if submit:
        if not original or not amendment:
            st.error("Choose both PDF files.")
        else:
            try:
                pair = ingest(tid, title, original.getvalue(), amendment.getvalue())
                db.save_pair(pair)
                db.watch(pair["tid"], True)
                st.session_state.imported = pair["revision"]
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    if uploads:
        index = next((i for i,p in enumerate(uploads) if p["revision"] == st.session_state.get("imported")), 0)
        item = st.selectbox("Saved comparisons", uploads, index=index,
                            format_func=lambda p: p["title"] + " · " + p["revision"][:8])
        extracted = alerts(item)
        if not extracted:
            st.warning("No matching changes found. Review the PDFs for unsupported clauses or complex tables.")
        else:
            st.success(f"{len(extracted)} changes saved to the review queue.")
        for change in extracted:
            comparison(item, change)
        with st.expander("Compare other clauses with local AI"):
            def select_line(side):
                rows=item[side]
                idx=st.selectbox(side.title()+" passage",range(len(rows)),format_func=lambda i: f"p.{rows[i]['page']} · {rows[i]['text'][:130]}",key=side+item['revision'])
                st.text(rows[idx]["text"])
                return rows[idx]["text"]
            ask_model(select_line("before"),select_line("after"))
        with st.expander("Inspect extracted text"):
            for col, key in zip(st.columns(2), ("before", "after")):
                col.text_area(key.title(), "\n".join(f"p.{r['page']}  {r['text']}" for r in item[key]), height=320, disabled=True)
    st.stop()

if page == "Evaluation":
    st.title("Evaluation")
    st.subheader("Full PDF review")
    st.write("50 tenders · 975 pages · 71 alerts")
    st.caption("All 54 annotated dates matched the revised time and both pages. Eight technical fields matched both reference pages. Nine additional alerts require review. The full set informed rule development.")
    st.download_button("Download full audit", (ROOT/"data/full-audit.json").read_bytes(), "full-audit.json", "application/json")
    st.subheader("Held-out excerpts")
    st.write("40 training tenders · 10 test tenders · one issuer")
    st.caption("The test covers preselected passages. The rules were developed with visibility into the examples. Scores do not measure full-document extraction or performance on new agencies.")
    report = json.loads((ROOT / "data/results.json").read_text())
    st.table([{"Method": r["method"], "Critical recall": f'{r["detected"]}/{report["expected"]}',
               "False alerts": r["false_alerts"], "Correct citations": f'{r["correct_citations"]}/{r["alerts"]}'}
              for r in report["results"]])
    st.write("A citation counts only if both passages and PDF page numbers match the annotation for a real change. False alerts count against citation accuracy.")
    st.caption("The live queue uses rules and evidence checks. The experimental classifier is advisory.")
    for r in report["results"]:
        if r["errors"]:
            with st.expander(r["method"] + " errors"):
                st.text("\n".join(r["errors"]))
    st.download_button("Export evaluation", json.dumps(report, indent=2), "results.json", "application/json")
    st.stop()

if page == "Watchlist":
    st.title("Watchlist")
    st.caption("The optional monitor checks the first active and closed IIT Palakkad listings. Run python monitor.py separately. Refresh to see new imports.")
    with db.session() as run:
        last=run("SELECT stamp,message FROM checks WHERE id=1").fetchone()
    st.caption("Last check · "+" · ".join(last) if last else "No check recorded yet.")
    titles = {p["tid"]: p["title"] for p, _ in cases}
    for t in watched:
        titles.setdefault(t,"Awaiting documents")
    with st.form("watch"):
        new_id=canonical_id(st.text_input("Add a tender ID",placeholder="TENDER/2026-27/393"))
        chosen = st.multiselect("Watched tenders", list(titles), default=sorted(watched & titles.keys()),
                                format_func=lambda t: f"{titles[t]} · {t}")
        if st.form_submit_button("Save watchlist", type="primary"):
            if new_id:
                if not 4<=len(new_id)<=120 or not any(x.isdigit() for x in new_id):
                    st.error("Enter a complete tender ID including digits.")
                    st.stop()
                chosen.append(new_id)
            for t in watched ^ set(chosen):
                db.watch(t, t in chosen)
            st.rerun()
    for t in sorted(watched):
        rows = [c for p,c in all_changes if p["tid"] == t]
        with st.container(border=True):
            st.write(titles.get(t,t))
            st.caption(f"{t}  ·  {sum(status(c)=='Pending' for c in rows)} pending")
            for c in rows:
                st.text(f"{c['field']}  ·  {display(c,'new')}  ·  {status(c)}")
    st.stop()

search, state_filter = st.columns([3,1.2])
view = state_filter.selectbox("Review status", ["Pending","Confirmed","Dismissed","All"],label_visibility="collapsed")
q = search.text_input("Search", placeholder="Search by title or tender ID",label_visibility="collapsed",icon=":material/search:").strip().casefold()
filtered = [(p, c) for p, c in all_changes if (view == "All" or status(c)==view)
            and (kind=="All types" or kind==c["field"])
            and (scope=="All tenders" or scope=="Watchlist" and p["tid"] in watched
                 or scope=="Imports" and "hashes" in p or scope=="Archive" and "hashes" not in p)
            and q in (p["tid"]+" "+p["title"]).casefold()]
if not filtered:
    st.info("No changes match these filters.")
    st.stop()
lookup = {c["event"]:(p,c) for p,c in filtered}


def summary(k):
    p, c = lookup[k]
    subtitle = c['field']
    if c['field'] in (CLOSE,OPEN):
        subtitle += " · " + datetime.fromisoformat(c['new']['value']).strftime("%d %b %Y")
    suffix = (" · "+p["revision"][:7]) if "hashes" in p else ""
    title = p['title'].replace("[","(").replace("]",")").replace("*","")
    return f"**{title}**  \n{subtitle}{suffix}"


with st.sidebar:
    st.markdown(f'<div class="sidebar-heading">{len(filtered)} matching changes</div>',unsafe_allow_html=True)
    with st.container(key="queue",height=390,border=False):
        key = st.radio("Choose a change",list(lookup),format_func=summary,label_visibility="collapsed",key="chosen_event")
    st.caption("IIT Palakkad · [Historical archive](https://iitpkd.ac.in/closed-tenders)")

p,c = lookup[key]


def save_decision(event, verdict):
    db.decide(event, verdict, st.session_state["note-"+event])


left,right = st.columns([4,1.1], vertical_alignment="center")
left.markdown(f'<div class="reference">{html.escape(p["tid"])} <span> / &nbsp; {html.escape(p["source"])} &nbsp; · &nbsp; {status(c)}</span></div>',unsafe_allow_html=True)
watching = p["tid"] in watched
right.button("Watching" if watching else "Watch", icon=":material/bookmark:" if watching else ":material/bookmark_border:",
             help="Remove from watchlist" if watching else "Add to watchlist", use_container_width=True,
             on_click=db.watch, args=(p["tid"],not watching))
st.markdown(f'<div class="headline">{html.escape(p["title"])}</div>',unsafe_allow_html=True)
comparison(p,c)
_, note, when = reviews.get(key,("Pending","",""))
with st.form("decision-"+key,border=False):
    st.text_input("Review note",key="note-"+key,value=note,placeholder="Add a note for this change…")
    l,m,r = st.columns([1.45,1,1])
    l.form_submit_button("Confirm change",icon=":material/check:",type="primary",use_container_width=True,
                         on_click=save_decision,args=(key,"Confirmed"))
    m.form_submit_button("Dismiss",use_container_width=True,on_click=save_decision,args=(key,"Dismissed"))
    r.form_submit_button("Reopen",use_container_width=True,disabled=status(c)=="Pending",
                         on_click=save_decision,args=(key,"Pending"))
with st.expander("Check meaning with local AI"):
    ask_model(c["old"]["text"],c["new"]["text"])
if when:
    st.caption("Last reviewed " + when)
with st.expander("How was this detected?"):
    if c.get("ambiguous"):
        st.write("The rule check found incomplete or conflicting evidence. Review the source before confirming.")
    else:
        score = benchmark().predict_proba([features(c)])[0][1]
        st.write(f"Both passages matched the recorded pages. Experimental classifier score for a material change is {score:.2f}.")
    st.caption("The queue uses rules. The classifier does not make the review decision.")
st.download_button("Export filtered queue",json.dumps([dict(c,title=p["title"],original=p["original"],watched=p["tid"] in watched,
                   amendment=p["amendment"],review=reviews.get(c["event"], ["Pending","",""]))
                   for p,c in filtered],indent=2),"review.json","application/json",icon=":material/download:")



