# ATS résumé-parse harness — Workday · Greenhouse · Lever · iCIMS

Build a résumé **tuned for a specific ATS**, replay that ATS's "parse / autofill with
résumé" request with the fresh file, and print the JSON the parser returns. Then iterate
on `resume.typ` until every field parses correctly — per site.

One source résumé (`resume.typ`) emits a per-ATS variant; one tool (`ats_parse.py`) drives
all four targets the same way.

```bash
python ats_parse.py workday        # or  --workday
python ats_parse.py greenhouse     # or  --greenhouse
python ats_parse.py lever          # or  --lever
python ats_parse.py icims          # or  --icims
```

Each run: `typst compile --input ats=<ats>` → `build/<ats>.pdf` → replay
`captures/<ats>.curl` with your file swapped in → save `runs/<ats>/NNN.json` → diff vs the
previous run for that ATS.

## How it works

Every ATS parses the résumé behind an authenticated session + CSRF token, so we use
**capture & replay**: grab the parse request once from your browser's DevTools, and the
tool reuses its URL/headers/cookies while substituting your freshly-built file.
[`curl_cffi`](https://github.com/lexiforest/curl_cffi) impersonates a real browser TLS
fingerprint so the replay looks like the original request.

| ATS | parse endpoint | parser engine |
|-----|----------------|---------------|
| **Workday**    | `POST .../wday/calypso/cxs/.../resume` | Workday CXS (own NER) |
| **Greenhouse** | job-board application resume POST | native extract + NER |
| **Lever**      | `POST https://jobs.lever.co/parseResume` | Lever backend |
| **iCIMS**      | apply-form resume POST | Textkernel (ex-Sovren) |

> Chrome/Firefox "Copy as cURL" of a file upload doesn't carry usable file bytes — so the
> tool only reuses URL/headers/cookies/field-name and **rebuilds the multipart** with
> `build/<ats>.pdf`.

## Setup

```bash
pip install -r requirements.txt
typst --version        # brew install typst   if missing
```

## Capture (once per site, ~1 min each)

See [`captures/README.md`](captures/README.md). In short: open a real application for that
ATS in your browser → DevTools → Network → upload résumé / click autofill → find the POST
whose **Response is your parsed résumé JSON** → Copy as cURL (bash) → `captures/<ats>.curl`.

Verify a capture without sending:

```bash
python ats_parse.py <ats> --dry-run
```

Copy the template to start your own résumé (your real one stays gitignored):

```bash
cp resume.example.typ resume.typ      # then edit with your details
```

## Per-site résumé tuning

`resume.typ` reads the build target via `sys.inputs` (`--input ats=<ats>`) and branches on
it. The first baked-in, research-backed difference:

- **Skills tokens.** Workday's autofill matched **short** forms better (verified live:
  `AWS` matched, `Amazon Web Services` did not, and it dropped `GCP`). Textkernel (iCIMS),
  Greenhouse, and Lever follow the canonical-name guidance, so for those the Tools line is
  spelled out with the acronym in parentheses — `Amazon Web Services (AWS)`.

Add more per-ATS branches as you discover each parser's quirks with the iterate loop —
exactly how the Workday quirks in [`WORKDAY_NOTES.md`](WORKDAY_NOTES.md) were found. Only
Workday's tuning is empirically verified so far; the others start from published
best-practice and get refined the same way.

### Flags

| flag | meaning |
|------|---------|
| `--no-build` | reuse existing `build/<ats>.pdf` |
| `--file PATH` | upload a specific file (e.g. a `.docx`) instead of building |
| `--curl PATH` | use a different captured request |
| `--field-name NAME` | force the multipart field name |
| `--impersonate TARGET` | curl_cffi target (defaults per-ATS: Firefox for Workday, else Chrome) |
| `--dry-run` | parse the capture and print what would be sent |

`.docx` testing: `cp resume.example.md resume.md`, edit, then
`pandoc resume.md -o build/x.docx` and `python ats_parse.py <ats> --file build/x.docx`.
(On Workday, DOCX parsed identically to PDF — see notes.)

## Troubleshooting

- **HTTP 401/403** → session expired; re-capture `captures/<ats>.curl`.
- **Response isn't JSON** → the tool dumps the raw body; some flows serve parsed data in a
  follow-up request.
- **Wrong field name** → check the request Payload in DevTools and pass `--field-name`.

## Files
- `resume.typ` — single source, per-ATS variants via `--input ats=`
- `ats_parse.py` — the tool
- `captures/<ats>.curl` — your captured requests (gitignored; live cookies)
- `build/<ats>.pdf`, `runs/<ats>/NNN.json` — generated
- `WORKDAY_NOTES.md` — empirical findings + how people optimize for each parser
