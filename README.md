# Tender Desk · Tender Change Intelligence Agent v5.1

Version 5.1 fixes missed changes to mandatory clauses, numeric amounts, multi-line EMD deadlines and warranty coverage. It also restores the archived supplier eligibility deletion in Streamlit. Reimport previously processed PDFs to apply the updated extraction rules. Keep a backup of your review database before upgrading.

This Python prototype compares original tenders with specific amendments. Start with **Tender-Desk.html** in a browser to inspect the evidence offline, or use the Streamlit app to compare new PDFs, save a watchlist and review changes. The standalone viewer stores decisions in that browser where local storage is available. Use Watch to save an ID, or click Confirm change or Dismiss to move to the next pending item. Clear filters to see completed items. You can undo a recent decision or reopen it from its status filter.

The offline viewer and Streamlit keep separate review histories. Choose Export filtered queue in Streamlit, then Open file in the viewer to inspect that JSON file. Changes to an imported file stay in memory until you export a new copy. The viewer cannot ingest PDF files.

## Run locally

On a Mac with Python 3.10–3.12, run `bash start.sh` inside the extracted project. It uses the existing Python packages when available or sets up a local virtual environment and installs the dependencies. It starts the Streamlit server on the loopback address. You can also run the steps below manually.

Use Python 3.10–3.12. In Terminal, change into the extracted tender-agent directory and run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://127.0.0.1:8501 if the browser does not open automatically. The default database is review.sqlite3. Stop the server with Control-C. On later runs, activate the environment and run the last command again.

- **Review queue** shows one change at a time. Search by title or tender ID, inspect both source pages, add a note and confirm or dismiss. Reopen decisions by filtering to their status. Export filtered decisions as JSON.
- **Watchlist** tracks selected tender IDs across saved comparisons. Start the optional worker for scheduled collection.
- **Compare PDFs** takes the tender ID printed on both files and a text-based PDF for each side. Repeated imports of the same document bytes and ID are deduplicated. A collected URL pair replaces its matching archive example in the queue. Recheck unmatched clauses manually.
- **Evaluation** reports the recorded experiment. Use the commands below to repeat it.

## Reading changes in v5

The left side lists changes. Select a title to open its evidence. The date comparison shows calendar days between the two dates. An outlined circle marks the original date and a solid green circle marks the revised date. The calendar is hidden for conflicting dates, time-only changes and long ranges. Highlighting draws attention to differences in the text. The two page links lead to the original PDFs. Review the full text for context.

On a small screen, use Queue to switch between the list and the active change. In the offline viewer use J and K for next and previous, W for Watch, and / for search. Esc leaves search. Export from the old viewer and select Open file in this viewer to carry over earlier work. Export again before closing an imported file.

The app and viewer share sheet.css. The Streamlit version uses reader.py to produce safe HTML for the comparison. The offline version builds the view locally from the bundled data. Generate the viewer again with python export.py after editing viewer.template or sheet.css.

## Importer behavior

The importer now checks for negated extensions, deposit waivers, newly detected obligations, alternative amount formatting and revised dates in multi-line tables. It accepts the TENDER prefix with a space or slash before the financial year while keeping ID boundaries. A missing original clause is marked for manual review, with no invented page number. Conflict warnings show competing dates, missing times and large backward jumps in the year. A reviewer still needs to check the original PDF, especially for incomplete evidence.

## Version 5 field test

See [the review notes](REVIEW.md) for the disposition of all 30 extra alerts. The updated queue uses data/review.json, a snapshot of 71 alerts extracted from 100 real PDFs covering 975 pages. The ten held-out IDs now yield 14 alerts for 13 reference targets. The earlier excerpt experiment remains separate. Run python snapshot.py downloads after collecting the same source PDFs to rebuild the queue. Both the viewer and Streamlit use the snapshot. Existing imports may contain older extracted text. For a fresh comparison, start with a separate database. Export old decisions before switching versions because changed passages have new event IDs. The hosted viewer is private and independent from the local app.

The audit includes hashes, per-document page counts, targets and predictions in data/full-audit.json. After downloading the manifest with Scrapy, run the following commands from the project root to recheck the PDFs. Verify current collection permission first. The script expects unchanged originals and will report missing files if published bytes have changed.

    python collect.py --manifest data/pairs.json --allow-host iitpkd.ac.in
    python audit.py downloads > recheck.json

## System architecture

```mermaid
flowchart TD
    A[Scheduled watchlist check] --> B[Scrapy issuer listings]
    B --> C[Allowed PDF pairs]
    C --> D[PyMuPDF and tender ID checks]
    E[Streamlit upload] --> D
    D --> F[(SQLite or PostgreSQL)]
    F --> G[Rules and page evidence]
    G --> H[Review queue]
    H --> I[Optional local language model]
    I --> J[Human decision]
    H --> J
    J --> F
    H --> K[JSON export for viewer]
```

## Monitoring

Use the same Python environment and database settings for the app and worker. Install requirements-full.txt. In Watchlist, enter a complete ID and save. In a second terminal in the project directory run the following.

    source .venv/bin/activate
    python monitor.py --once
    python monitor.py

The worker checks immediately and every six hours while running. Stop with Ctrl-C. Use --minutes 60 for hourly checks. Refresh Watchlist to see the last result. The worker reads only the first active and closed listing pages from IIT Palakkad. It checks watched IDs, recognizable original and amendment PDF links, and skips previously saved URL pairs. It can miss older pages, unusual link names or replacements at the same URL. Use a manifest to refresh a known link. Zero imports does not establish that the agency made no changes. No email is sent. Keep one worker per database.

## Optional local language model

Select Check meaning with local AI on a queue item or choose any two extracted passages in Compare PDFs. Identical trimmed strings return same immediately. Other selections go to a local model for a changed, same or unclear suggestion. A suggestion never changes the review status. The model can be wrong. Recheck numbers, units and deletions against the source.

Tested CPU setup with Node 26 and Qwen2.5 0.5B Instruct Q4_K_M. Run these in the app terminal before launching Streamlit. The model download is approximately 490 MB.

    npm install --no-save node-llama-cpp@3.22.4
    curl -fL https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf -o qwen.gguf
    export TENDER_GGUF="$PWD/qwen.gguf"
    python -m streamlit run app.py

Without TENDER_GGUF the optional client uses Ollama on loopback port 11434 and model qwen2.5:0.5b. Configure TENDER_MODEL and TENDER_OLLAMA_PORT if needed. Ollama failed to allocate a graphics context here. The CPU setup worked. On nine known changed examples the model returned five changed and four unclear. It falsely marked an identical control changed before the exact match guard was added. Generated reasons were unreliable and have been removed.

## Local container deployment

With Docker running, create a local password once inside the project folder, then start the app, database and worker. Keep .env private and preserve it for restarts.

    test -f .env || (umask 077 && echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > .env)
    docker compose up --build -d
    docker compose logs monitor

Open http://127.0.0.1:8501 and save watched IDs. Run docker compose restart monitor to check immediately. Stop with docker compose down. Named volumes retain the database and downloaded PDFs. This configuration omits optional model inference. The private hosted viewer is independent and only reads its bundled data or an exported queue.

## Verification notes

Version 5.1 passed 50 Python tests and reproduced all 71 archived alerts across 50 PDF pairs. Offline viewer interactions passed in a simulated DOM. During v5 testing, Scrapy imported a live pair, and repeat polling imported zero duplicates. Psycopg successfully stored and retrieved a watch, decision and PDF pair using embedded PostgreSQL via PGlite. Saving the pair twice left one row. Native server initialization was blocked by shared-memory restrictions. Compose configuration validated, but the containers were not started.

## What is included

- Tender-Pairs.csv lists 50 distinct tender IDs, short editorial titles, 100 direct document links, selected page numbers and the issuing archive.
- data/pairs.json holds short, whitespace-normalized passages and 1-based PDF page numbers for each side. Source links point to the issuing institution. Full PDFs are not bundled.
- data/labels.json records the fixed training and test assignments, selected material fields, expected excerpt indices (zero-based), PDF pages and amended times where applicable. No training data comes from review decisions.
- engine.py parses dates, aligns recognized fields, scores changes using rules and validates each quote and page against the extracted records. It ignores missing fields in a partial amendment. It cannot infer whether an unmentioned clause was removed.
- database.py stores extracted import text, document hashes, watchlist IDs, notes and decisions. The app does not retain the bytes of locally uploaded PDFs. Keep the originals for review.
- collect.py provides an optional Scrapy importer. export.py rebuilds both offline files from the archived cases.

## Sources and scope

These are historical examples from IIT Palakkad’s [closed tenders](https://iitpkd.ac.in/closed-tenders) and [second archive page](https://iitpkd.ac.in/closed-tenders?page=1), accessed 18 December 2026. Each pair was selected from a shared listing and checked for the same tender identifier in both documents, allowing spacing and punctuation differences. The CSV retains direct links because archive pagination changes. Quotes are short extracts from the published PDFs. Titles are shortened for navigation.

The [central portal](https://eprocure.gov.in/epublish/app) is a project reference. Its amendment search requires a CAPTCHA. This project does not automate that search. The data comes from the issuing institution.

Each comparison concerns only the two linked documents. Later amendments, cancellations, awards, full notice history and all changes within long technical tables are outside this sample. Do not use it to determine a current closing date. Always check the latest official documents.

## Evaluation

```bash
python -m pytest -q
python evaluate.py
python export.py
```

The 50 pairs yield 100 candidate comparisons, including 62 selected material changes. The benchmark treats these selected changes as critical. Training uses 40 IDs. The fixed 10-ID test contains 20 candidates with 13 labeled changes. Holding out IDs prevents pairs from straddling the split. The templates and issuer overlap. The rules were developed with access to the sample, so this is a development benchmark.

| Method | Critical recall | False alerts | Correct citations per alert |
| --- | ---: | ---: | ---: |
| Raw text difference | 13/13 | 3 | 13/16 |
| Rules | 13/13 | 0 | 13/13 |
| Classifier | 13/13 | 0 | 13/13 |
| Classifier with evidence check | 13/13 | 0 | 13/13 |
| Rules with evidence check | 13/13 | 0 | 13/13 |

The classifier uses TF-IDF weights for added and removed terms and a logistic regression model. The queue uses rules plus the evidence check. The classifier score is advisory. Each method shares clause extraction. Raw differences compare the literal passages, so equivalent time formats can trigger an alert. Recall counts matched reference changes divided by all selected critical changes. False alerts count unmatched or duplicate predictions. Citation accuracy requires the predicted field, both passages, both annotated pages and any labeled amended time to match, divided by all alerts.

The source excerpts and their pages are inputs. The citation score checks matching within these excerpts, not retrieval across entire PDFs. This experiment does not establish real-world accuracy. A stronger test needs independently labeled full documents from other agencies, unseen layouts, negative pairs and amendments that add or remove requirements. This prototype expects English text, uses day-first dates and preserves the issuer’s time without conversion. Complex tables, conflicting dates, scanned files and unsupported clauses need manual review. Empty pages trigger a warning on import. OCR is not included.

## Optional PostgreSQL and collection

Install the extra packages with `python -m pip install -r requirements-full.txt`. Set DATABASE_URL to a PostgreSQL connection string for a database you control before launching the app or collector. The role needs permission to create the tables. Without that variable the app runs locally with SQLite. There is no authentication or reviewer identity management. Keep it on a trusted local machine.

For sources that permit automated collection, use a JSON array with one object per notice. Each object needs tid, title, original and amendment. Give the last two keys direct HTTPS PDF URLs. The supplied pairs.json also has these fields. Only use sites you are permitted to access.

```bash
python collect.py --manifest approved.json --allow-host example.org
python collect.py --allow-host iitpkd.ac.in --watched
python collect.py --allow-host iitpkd.ac.in --index --watched
```

The first command uses your own manifest. The second uses watched IDs in the supplied archive manifest. The third attempts discovery from the first active and closed listings. It is a best-effort adapter, not continuous monitoring. The collector respects robots.txt, limits requests to one at a time with a two-second delay, disables redirects, checks document IDs, and saves downloaded PDFs by hash under downloads/. Skipped or failed downloads should be checked before relying on coverage. Do not commit local data or secrets.

Run the optional offline viewer checks from the project root with Node.js and linkedom installed (tested with linkedom 0.18.13).

```bash
npm install --no-save linkedom@0.18.13
node tests/viewer-check.cjs
```

