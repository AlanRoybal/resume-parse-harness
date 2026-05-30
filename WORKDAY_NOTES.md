# Optimizing for the Workday parser — research + what we verified

How people optimize resumes for Workday's parser (from published guides), cross-checked
against **empirical tests on a live Workday CXS autofill endpoint** using this repo's
tool. "Verified" = we tested it and saw the JSON; "✗ didn't hold" = the common advice
failed on this endpoint.

## How the parser works (consensus across sources)
Two stages: (1) convert the file to plain text, (2) run named-entity recognition to pull
`contact / education / experience / skills` into a structured record. **The recruiter sees
the parsed record, not your resume** — so extraction correctness is everything. The
Workday endpoint we hit returns exactly: `contact, educations, experiences, skills,
summary, file` populated; `certificates, publications` always empty.

## Techniques that are real — and that we already apply
| Technique | Source consensus | Us |
|---|---|---|
| Single column, no tables/columns/text-boxes/graphics | 60%+ of parse failures come from multi-column | ✓ |
| Title line / Employer + Location line / Dates line / bullets | recommended exact structure | ✓ our `entry()` |
| Contact in the body, never in header/footer | header/footer often skipped entirely | ✓ |
| `Month YYYY - Present`, literal "Present" | numeric `01/2020` / "Now" misread | ✓ |
| Standard headings: Experience / Education / Skills | creative headings ("My Journey") not recognized | ✓ |
| Text-based PDF (not Canva/Figma vector text) | design-tool PDFs parse out of order | ✓ typst = clean text |
| Review the prefilled fields before submitting | the prefill reveals parse errors | ✓ that's this whole tool |
| List each promotion as its own dated entry | parser keeps only the FIRST title in a merged entry | n/a (primary titles are top-line) |

## Common advice that DID NOT hold on this endpoint (we tested it)
1. **"DOCX parses better than PDF — always submit Word."**
   Tested: generated a DOCX (pandoc) with identical content and uploaded it.
   **Result: byte-for-byte the same parsed record as the PDF** — same fields, same
   `certificates: []`, same 44 skills incl. the same noise. On Workday's *autofill parse*
   stage, file format is irrelevant for a clean text-based PDF. (DOCX still helps if your
   PDF is design-tool/vector — ours isn't.)

2. **"Use canonical/spelled-out skill names (Skills Cloud maps 200k nodes)."**
   Tested: `AWS → Amazon Web Services`, `GCP → Google Cloud Platform`, etc.
   **Result: WORSE.** It lost `gcp` (which short-form matched) and hallucinated
   `netscape enterprise server`. The autofill parser uses an older fixed NER skill
   lexicon; canonical Skills-Cloud mapping happens *later* in the profile/matching stage,
   not at autofill. → For autofill specifically, keep short common forms.

## Hard limits of this endpoint (not fixable by formatting — proven)
- **Certificates / publications never populate.** Tested 3 cert formats (plain list,
  canonical names, names+issuers+dates) × 2 file types (PDF, DOCX) → always `[]`. These
  are entered in a later manual step of the Workday application, not via resume autofill.
- **Skill lexicon is fixed, idiosyncratic, partly outdated.** Matches Python/Java/JS/
  C++/SQL/Swift/HTML/CSS/GCP/PostgreSQL/Agile/Networking/Automation/SOAP/API; has **no
  entry** for Docker/Kubernetes/AWS/Azure/Git/TypeScript/Rust no matter how written. It
  also *infers* skills from bullet words (e.g. "routing"→`routers`, "QA"→`quality
  control`). Every Workday applicant edits skills in the UI after autofill — expected.

## Net takeaway for this resume
The structured record (contact, education, all 4 experiences) parses 100% correctly and
is already at the ceiling of what the published techniques can achieve. The residual gaps
(empty certificates, missing modern-tool skills) are endpoint limitations we reproduced
and could not move with any documented method, including the top one (DOCX).

## Sources
- ResuFit — Optimizing Resume Text for Workday/ATS Autofill: https://resufit.com/blog/optimizing-resume-text-for-autofill-success-a-guide-to-workday-and-ats-compatibility/
- Teal — How to Create a Parsable Workday Resume: https://www.tealhq.com/post/workday-resume
- Resume Optimizer Pro — What the Workday Parser Actually Reads: https://resumeoptimizerpro.com/blog/workday-resume-format
- ProfileOps — Workday ATS Resume Parsing, what extracts vs lost: https://www.profileops.com/en/blog/workday-ats-resume-parsing
- JobShinobi — Optimize Resume for Workday ATS (2026 checklist): https://www.jobshinobi.com/blog/how-to-optimize-resume-for-workday-ats
