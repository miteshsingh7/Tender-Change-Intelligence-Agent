"""Run one Scrapy process per poll so Twisted always has a fresh reactor."""
import argparse, subprocess, sys, time
import database as db
from datetime import datetime,timezone

def check():
    db.setup()
    watched,_,before=db.state()
    ok=True
    if not watched:
        message="No watched IDs. Nothing requested."
    else:
        try:
            proc=subprocess.run([sys.executable,str(db.ROOT/"collect.py"),"--index","--watched","--allow-host","iitpkd.ac.in"],timeout=1800)
            ok=proc.returncode==0
        except subprocess.TimeoutExpired:
            ok=False
        count=len(db.state()[2])-len(before)
        message=("Check complete" if ok else "Incomplete check. See monitor logs")+f" · {count} new PDF pairs"
    with db.session() as run:
        run("INSERT INTO checks VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET stamp=excluded.stamp, message=excluded.message",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),message))
    print(message,flush=True)
    return ok

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--minutes",type=int,default=360)
    args=parser.parse_args()
    if args.minutes<30:
        parser.error("Use an interval of at least 30 minutes.")
    while True:
        result=check()
        if args.once:
            sys.exit(0 if result else 1)
        time.sleep(args.minutes*60)
