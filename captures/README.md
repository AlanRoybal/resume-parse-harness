# captures/

One captured request per ATS, named `<ats>.curl`:

| file | ATS | parse endpoint |
|------|-----|----------------|
| `workday.curl`    | Workday    | `POST .../wday/calypso/cxs/.../resume` |
| `greenhouse.curl` | Greenhouse | job-board application resume-parse POST |
| `lever.curl`      | Lever      | `POST https://jobs.lever.co/parseResume` |
| `icims.curl`      | iCIMS      | Textkernel resume-parse POST on the apply form |

## How to capture (one per site, ~1 min)

1. Open a real application for that ATS in your browser.
2. DevTools → **Network** → tick **Preserve log**.
3. Upload your resume / click the autofill action.
4. Find the POST whose **Response is JSON of your parsed resume** (work history,
   education, skills).
5. Right-click → **Copy → Copy as cURL (bash)**.
6. Paste into `captures/<ats>.curl`.

These files hold **live session cookies** — they're gitignored. Re-capture when you get
HTTP 401/403 (session expired).

Verify a capture without sending anything:

```bash
python ats_parse.py <ats> --dry-run
```
