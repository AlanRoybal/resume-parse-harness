#!/usr/bin/env python3
"""
Multi-ATS resume-parse harness.

Builds a resume tuned for a specific ATS, replays that ATS's "parse / autofill with
resume" request (captured once from your browser) with the freshly-built file, and prints
the JSON the ATS's parser returns — so you can tune the resume per site until every field
parses correctly.

Supported targets: workday, greenhouse, lever, icims.

    python ats_parse.py workday          # or:  python ats_parse.py --workday
    python ats_parse.py greenhouse
    python ats_parse.py lever
    python ats_parse.py icims

Each target:
  * builds  build/<ats>.pdf  from resume.typ with  --input ats=<ats>  (a per-site variant)
  * reads the captured request from  captures/<ats>.curl
  * saves responses to  runs/<ats>/NNN.json  and diffs against the previous run

Approach is capture & replay (see README): every ATS parse endpoint sits behind a session
+ CSRF, so you grab the request once from DevTools ("Copy as cURL (bash)") and this script
swaps in your own file and reads the response. curl_cffi impersonates a real browser TLS
fingerprint so the replay looks legitimate.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import curl_cffi
except ImportError:
    sys.exit(
        "curl_cffi is not installed.\n"
        "  pip install -r requirements.txt   (or: pip install 'curl_cffi>=0.7')"
    )

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
RUNS_DIR = ROOT / "runs"
CAPTURES_DIR = ROOT / "captures"

# --------------------------------------------------------------------------- #
# Per-ATS profiles
# --------------------------------------------------------------------------- #
# field_name: default multipart field; None => auto-detect from the captured cURL.
# impersonate: curl_cffi target matching the browser you captured from.
# capture_hint: where to find the parse request in DevTools for that ATS.
PROFILES = {
    "workday": {
        "label": "Workday",
        "field_name": "body",
        "impersonate": "firefox",
        "endpoint": "POST .../wday/calypso/cxs/.../resume",
        "capture_hint": (
            "On the application page click 'Autofill with Resume'. In Network, find the "
            "POST whose Response is JSON of your parsed resume (path ends in /resume). "
            "Copy as cURL (bash) -> captures/workday.curl."
        ),
    },
    "greenhouse": {
        "label": "Greenhouse",
        "field_name": None,  # auto-detect (commonly 'resume')
        "impersonate": "chrome",
        "endpoint": "POST job-boards.greenhouse.io ... (resume parse / autofill)",
        "capture_hint": (
            "On the Greenhouse application form, attach your resume. In Network, find the "
            "POST that returns parsed fields (work history / education). Copy as cURL "
            "(bash) -> captures/greenhouse.curl."
        ),
    },
    "lever": {
        "label": "Lever",
        "field_name": "resume",
        "impersonate": "chrome",
        "endpoint": "POST https://jobs.lever.co/parseResume",
        "capture_hint": (
            "On the jobs.lever.co application, upload your resume. In Network, find the "
            "POST to .../parseResume. Copy as cURL (bash) -> captures/lever.curl."
        ),
    },
    "icims": {
        "label": "iCIMS",
        "field_name": None,  # auto-detect
        "impersonate": "chrome",
        "endpoint": "POST <tenant>.icims.com ... (Textkernel resume parse)",
        "capture_hint": (
            "On the iCIMS career portal apply form, upload your resume. In Network, find "
            "the POST that returns parsed/prefill JSON. Copy as cURL (bash) -> "
            "captures/icims.curl."
        ),
    },
}

# content-length / content-type / host / accept-encoding must not be passed verbatim:
# curl_cffi sets its own multipart boundary + content-length, host comes from the URL, and
# letting curl_cffi negotiate accept-encoding ensures it also auto-decompresses the reply.
DROP_HEADERS = {"content-length", "content-type", "host", "accept-encoding"}

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
}


# --------------------------------------------------------------------------- #
# cURL parsing
# --------------------------------------------------------------------------- #
class CapturedRequest:
    def __init__(self) -> None:
        self.url: str | None = None
        self.method: str = "POST"
        self.headers: dict[str, str] = {}
        self.cookies: dict[str, str] = {}
        self.field_name: str | None = None

    def __repr__(self) -> str:
        redacted_headers = {
            k: ("<redacted>" if k.lower() in ("authorization", "x-calypso-csrf-token",
                                              "x-csrf-token") else v)
            for k, v in self.headers.items()
        }
        return (
            f"CapturedRequest(\n"
            f"  method={self.method}\n"
            f"  url={self.url}\n"
            f"  field_name={self.field_name}\n"
            f"  headers={json.dumps(redacted_headers, indent=4)}\n"
            f"  cookies={list(self.cookies)}\n"
            f")"
        )


def _parse_cookie_string(s: str, into: dict[str, str]) -> None:
    for part in s.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        into[k.strip()] = v.strip()


def _detect_field_name(blob: str) -> str | None:
    m = re.search(r'name="([^"]+)"\s*;\s*filename=', blob)
    if m:
        return m.group(1)
    m = re.search(r'name=\\"([^\\"]+)\\"\s*;\s*filename=', blob)
    if m:
        return m.group(1)
    return None


def parse_curl(text: str) -> CapturedRequest:
    """Parse a `curl ...` command (bash form) into a CapturedRequest."""
    text = text.strip()
    if text.startswith("curl "):
        text = text[len("curl "):]
    text = text.replace("\\\n", " ")
    text = re.sub(r"\$(['\"])", r"\1", text)  # normalize $'...' ANSI-C quoting

    try:
        tokens = shlex.split(text, posix=True)
    except ValueError as e:
        sys.exit(f"Could not parse cURL: {e}")

    req = CapturedRequest()
    body_blobs: list[str] = []

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("-X", "--request"):
            req.method = tokens[i + 1].upper(); i += 2
        elif tok in ("-H", "--header"):
            raw = tokens[i + 1]
            if ":" in raw:
                k, v = raw.split(":", 1)
                k, v = k.strip(), v.strip()
                if k.lower() == "cookie":
                    _parse_cookie_string(v, req.cookies)
                else:
                    req.headers[k] = v
            i += 2
        elif tok in ("-b", "--cookie"):
            _parse_cookie_string(tokens[i + 1], req.cookies); i += 2
        elif tok in ("--data", "--data-raw", "--data-binary", "--data-ascii", "-d",
                     "-F", "--form"):
            body_blobs.append(tokens[i + 1]); i += 2
        elif tok.startswith("-"):
            valueless = {"-s", "--silent", "-L", "--location", "-k", "--insecure",
                         "-i", "--include", "-v", "--verbose", "--compressed",
                         "-g", "--globoff"}
            if tok in valueless:
                i += 1
            elif i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                if tok == "--url":
                    req.url = tokens[i + 1]
                i += 2
            else:
                i += 1
        else:
            if req.url is None:
                req.url = tok
            i += 1

    if req.url is None:
        sys.exit("No URL found in the captured cURL.")

    for blob in body_blobs:
        name = _detect_field_name(blob)
        if name:
            req.field_name = name
            break
    return req


def clean_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower() not in DROP_HEADERS}


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #
def build_pdf(resume_typ: Path, out_pdf: Path, ats: str) -> None:
    if shutil.which("typst") is None:
        sys.exit(
            "typst is not installed or not on PATH.\n"
            "  macOS:  brew install typst\n"
            "  other:  https://github.com/typst/typst#installation"
        )
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    print(f"[build] typst compile --input ats={ats} {resume_typ.name} -> {out_pdf.relative_to(ROOT)}")
    result = subprocess.run(
        ["typst", "compile", "--input", f"ats={ats}", str(resume_typ), str(out_pdf)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout); sys.stderr.write(result.stderr)
        sys.exit(f"typst compile failed (exit {result.returncode}).")


# --------------------------------------------------------------------------- #
# Replay
# --------------------------------------------------------------------------- #
def replay(req: CapturedRequest, upload: Path, field_name: str, impersonate: str):
    content_type = CONTENT_TYPES.get(upload.suffix.lower(), "application/octet-stream")
    mp = curl_cffi.CurlMime()
    mp.addpart(name=field_name, content_type=content_type,
               filename=f"resume{upload.suffix.lower()}", local_path=str(upload))
    try:
        print(f"[replay] {req.method} {req.url}")
        print(f"[replay] field={field_name!r}  file={upload.name}  impersonate={impersonate}")
        resp = curl_cffi.request(
            req.method, req.url,
            headers=clean_headers(req.headers), cookies=req.cookies,
            multipart=mp, impersonate=impersonate, timeout=60,
        )
    finally:
        mp.close()
    return resp


# --------------------------------------------------------------------------- #
# Response handling (schema-agnostic — works across all ATS shapes)
# --------------------------------------------------------------------------- #
INTERESTING_KEYS = {
    "name", "firstname", "lastname", "middlename", "fullname",
    "email", "phone", "phonenumber", "address", "city", "state", "country", "location",
    "experience", "workexperience", "position", "positions", "jobtitle", "title",
    "company", "employer", "organization", "org",
    "education", "educations", "school", "degree", "fieldofstudy", "major",
    "skill", "skills", "links", "website", "websites", "url",
    "startdate", "enddate", "date", "summary",
}


def summarize(obj, prefix: str = "", out: list | None = None) -> list[str]:
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            keyl = re.sub(r"[^a-z]", "", str(k).lower())
            path = f"{prefix}.{k}" if prefix else str(k)
            if keyl in INTERESTING_KEYS and isinstance(v, (str, int, float)) and str(v).strip():
                out.append(f"  {path} = {v!r}")
            summarize(v, path, out)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            summarize(v, f"{prefix}[{idx}]", out)
    return out


def ats_runs_dir(ats: str) -> Path:
    return RUNS_DIR / ats


def next_run_path(ats: str) -> Path:
    d = ats_runs_dir(ats); d.mkdir(parents=True, exist_ok=True)
    existing = sorted(d.glob("[0-9][0-9][0-9].json"))
    n = (int(existing[-1].stem) + 1) if existing else 1
    return d / f"{n:03d}.json"


def previous_run_path(ats: str) -> Path | None:
    existing = sorted(ats_runs_dir(ats).glob("[0-9][0-9][0-9].json"))
    return existing[-1] if existing else None


def handle_response(resp, ats: str) -> int:
    status = resp.status_code
    body = resp.text
    print(f"\n[response] HTTP {status}  ({len(body)} bytes)")

    if status in (401, 403):
        print(
            f"\n*** Session/CSRF rejected (HTTP {status}). ***\n"
            f"Re-capture captures/{ats}.curl: re-open the application in your browser, "
            f"re-trigger the resume parse, and Copy as cURL again."
        )
        if body.strip():
            print("\n--- raw body ---\n" + body[:2000])
        return 2

    try:
        data = resp.json()
    except Exception:
        print("\nResponse was not JSON (may be a flow page / follow-up step). Raw body:\n")
        print(body[:4000])
        return 1

    prev = previous_run_path(ats)
    run_path = next_run_path(ats)
    pretty = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True)
    run_path.write_text(pretty + "\n")
    print(f"[response] saved to {run_path.relative_to(ROOT)}")

    found = summarize(data)
    print(f"\n=== Fields {PROFILES[ats]['label']} recognized ===")
    print("\n".join(found) if found else
          "  (no recognizable resume fields — see full JSON in runs/)")

    if prev is not None:
        diff = list(difflib.unified_diff(
            prev.read_text().splitlines(), (pretty + "\n").splitlines(),
            fromfile=str(prev.relative_to(ROOT)), tofile=str(run_path.relative_to(ROOT)),
            lineterm="",
        ))
        print(f"\n=== Diff vs previous run ({prev.name}) ===")
        print("\n".join(diff) if diff else "  (no change since last run)")

    print(f"\nFull JSON: {run_path.relative_to(ROOT)}")
    return 0


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def resolve_ats(args) -> str:
    flagged = [a for a in PROFILES if getattr(args, a)]
    if args.ats and flagged and args.ats != flagged[0]:
        sys.exit(f"Conflicting targets: '{args.ats}' vs '--{flagged[0]}'.")
    ats = args.ats or (flagged[0] if flagged else None)
    if ats is None:
        sys.exit("Pick a target: workday | greenhouse | lever | icims\n"
                 "  e.g.  python ats_parse.py lever")
    return ats


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Multi-ATS resume-parse harness (workday/greenhouse/lever/icims).")
    ap.add_argument("ats", nargs="?", choices=list(PROFILES),
                    help="ATS target (positional)")
    for a in PROFILES:
        ap.add_argument(f"--{a}", action="store_true", help=f"target {PROFILES[a]['label']}")
    ap.add_argument("--resume", default="resume.typ", help="typst source (default resume.typ)")
    ap.add_argument("--curl", default=None, help="captured cURL (default captures/<ats>.curl)")
    ap.add_argument("--file", default=None, help="upload this file instead of building (e.g. a .docx)")
    ap.add_argument("--field-name", default=None, help="multipart field name override")
    ap.add_argument("--impersonate", default=None, help="curl_cffi target override")
    ap.add_argument("--no-build", action="store_true", help="reuse existing build/<ats>.pdf")
    ap.add_argument("--dry-run", action="store_true", help="parse the capture and exit")
    args = ap.parse_args()

    ats = resolve_ats(args)
    prof = PROFILES[ats]

    curl_file = Path(args.curl) if args.curl else CAPTURES_DIR / f"{ats}.curl"
    if not curl_file.is_absolute():
        curl_file = ROOT / curl_file
    if not curl_file.exists():
        sys.exit(
            f"Captured request not found: {curl_file.relative_to(ROOT)}\n\n"
            f"How to capture for {prof['label']} ({prof['endpoint']}):\n  {prof['capture_hint']}"
        )
    req = parse_curl(curl_file.read_text())
    field_name = args.field_name or prof["field_name"] or req.field_name or "resume"
    impersonate = args.impersonate or prof["impersonate"]

    if args.dry_run:
        print(f"[{prof['label']}] {req}")
        print(f"\nResolved field name: {field_name!r}  | impersonate: {impersonate}")
        print("(dry run — nothing sent)")
        return 0

    if args.file:
        upload = Path(args.file)
        if not upload.is_absolute():
            upload = ROOT / upload
        if not upload.exists():
            sys.exit(f"--file not found: {upload}")
    else:
        upload = BUILD_DIR / f"{ats}.pdf"
        if not args.no_build:
            build_pdf((ROOT / args.resume), upload, ats)
        if not upload.exists():
            sys.exit(f"PDF not found: {upload} (run without --no-build to build it).")

    resp = replay(req, upload, field_name, impersonate)
    return handle_response(resp, ats)


if __name__ == "__main__":
    raise SystemExit(main())
