"""Opt-in Scrapy collection from permitted, explicitly supplied sources."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
import hashlib
import database as db
from engine import ROOT, ingest, canonical_id


def allowed(url, hosts):
    try:
        u = urlparse(url)
        return (u.scheme == "https" and u.hostname in hosts and u.username is None
                and u.password is None and u.port in (443, None)
                and u.path.lower().endswith(".pdf"))
    except ValueError:
        return False


def run(args):
    import scrapy
    from scrapy.crawler import CrawlerProcess

    db.setup()
    watched, _, saved = db.state()
    seen = {(p["tid"],p["original"],p["amendment"]) for p in saved}
    indexes = []
    hosts = {h.lower() for h in args.allow_host}
    target = ROOT / "downloads"
    target.mkdir(exist_ok=True)
    failed = []
    complete = []

    class PdfPairs(scrapy.Spider):
        name = "tender_pairs"
        allowed_domains = list(hosts)

        async def start(self):
            if args.index:
                if "iitpkd.ac.in" not in hosts:
                    raise ValueError("The index requires iitpkd.ac.in in the allowlist")
                for path in ("tenders","closed-tenders"):
                    yield scrapy.Request("https://iitpkd.ac.in/"+path, callback=self.index,
                                     errback=self.error)
            else:
                for item in json.loads(args.manifest.read_text()):
                    for request in self.request_pair(item):
                        yield request

        def index(self, response):
            if not response.css("table tr td"):
                failed.append((response.url,"No tender rows"))
                return
            indexes.append(response.url)
            # Drupal table, grouped by row. Follow PDF anchors only.
            for row in response.css("table tr"):
                cells = row.css("td")
                if len(cells) < 2:
                    continue
                def label(cell):
                    return " ".join(" ".join(cell.xpath(".//text()").getall()).split())
                tid, title = label(cells[0]), label(cells[1])
                links = [(label(a), response.urljoin(a.attrib["href"])) for a in row.css("a[href]")]
                urls = [(t, u) for t, u in links if allowed(u, hosts)]
                original = next((u for t,u in urls if re.search(r"tender|NIT|GeM-Bidding", t, re.I)
                                 and not re.search(r"corrig|revis|addend", t, re.I)), None)
                if original:
                    for t, u in urls:
                        if re.search(r"corrig|addend", t, re.I):
                            yield from self.request_pair(dict(tid=tid, title=title, original=original,
                                                              amendment=u, archive=response.url))

        def request_pair(self, item):
            if args.watched and canonical_id(item["tid"]) not in watched:
                return
            key = (canonical_id(item["tid"]),item["original"],item["amendment"])
            if args.index and key in seen:
                return
            seen.add(key)
            if not all(allowed(item[k], hosts) for k in ("original", "amendment")):
                failed.append((item["tid"], "URL excluded by allowlist"))
                return
            yield scrapy.Request(item["original"], callback=self.original,
                                 errback=self.error, cb_kwargs={"item": item}, dont_filter=True)

        def original(self, response, item):
            if b"%PDF-" not in response.body[:1024]:
                failed.append((item["tid"], "original was not PDF"))
                return
            yield scrapy.Request(item["amendment"], callback=self.amendment, errback=self.error,
                                 cb_kwargs={"item": item, "original": response.body}, dont_filter=True)

        def amendment(self, response, item, original):
            try:
                pair = ingest(item["tid"], item["title"], original, response.body,
                              (item["original"], item["amendment"]))
            except ValueError as exc:
                failed.append((item["tid"], str(exc)))
                return
            for doc in (original, response.body):
                (target / (hashlib.sha256(doc).hexdigest()+".pdf")).write_bytes(doc)
            pair["archive"] = item.get("archive", "")
            db.save_pair(pair)
            complete.append(pair["tid"])

        def error(self, failure):
            failed.append((failure.request.url, failure.getErrorMessage()))

    process = CrawlerProcess({"REMOTE_CONTROL_ENABLED": False, "TELNETCONSOLE_ENABLED": False, "ROBOTSTXT_OBEY": True, "CONCURRENT_REQUESTS": 1,
                              "DOWNLOAD_DELAY": 2, "RANDOMIZE_DOWNLOAD_DELAY": False,
                              "USER_AGENT": "TenderChangeResearch/1.0", "REDIRECT_ENABLED": False,
                              "METAREFRESH_ENABLED": False, "DOWNLOAD_TIMEOUT": 40,
                              "DOWNLOAD_MAXSIZE": 25*1024*1024, "COOKIES_ENABLED": False,
                              "RETRY_TIMES": 1})
    crawler = process.create_crawler(PdfPairs)
    process.crawl(crawler)
    process.start()
    print(json.dumps({"collected": complete, "failed": failed}, indent=2))
    if failed or (len(indexes)!=2 if args.index else not complete) or crawler.stats.get_value("spider_exceptions/count", 0):
        raise SystemExit("Collection incomplete. Check logs for skipped URLs or unavailable sources.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-host", action="append", required=True, help="Exact approved HTTPS host")
    parser.add_argument("--watched", action="store_true", help="Select only watched tender IDs")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--manifest", type=Path, default=ROOT / "data/pairs.json")
    group.add_argument("--index", action="store_true", help="Read first IIT Palakkad active and closed pages")
    run(parser.parse_args())

