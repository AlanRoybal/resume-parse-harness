// Parser-friendly résumé template for ATS autofill.  Copy to `resume.typ` and edit:
//     cp resume.example.typ resume.typ
//
// Parser rules that matter (keep them when editing):
//   * Single column. No tables / grid / columns() / text boxes.
//   * Real selectable text only.
//   * Literal section headings: Education / Experience / Skills, etc.
//   * Each entry: Title, Org — Location, then dates on their own line, in a
//     conventional "Mon YYYY - Mon YYYY" / "Present" format.
//   * Location must look like "City, ST" — a bare "Remote" gets glued onto the
//     company name and the address is lost (confirmed against Workday's parser).

#set page(margin: 0.4in)
#set text(font: "New Computer Modern", size: 8.8pt, lang: "en")
#set par(justify: false, leading: 0.42em, spacing: 0.5em)
#show heading: set block(spacing: 0.5em)

// ---- Per-ATS build target -------------------------------------------------
// Passed via `typst compile --input ats=<workday|greenhouse|lever|icims>`.
// Lets one source emit a variant tuned to each parser's quirks.
#let ats = sys.inputs.at("ats", default: "generic")
// Workday's autofill parser matched SHORT skill tokens better (verified live: "AWS"
// matched, "Amazon Web Services" did not, and it lost "GCP"). Textkernel (iCIMS),
// Greenhouse, and Lever follow the canonical-name guidance, so for those we spell skills
// out with the acronym in parentheses to feed both the literal token and the canonical.
#let canonical-skills = ats != "workday"

// ---- Header ---------------------------------------------------------------
#let name = "Jane Doe"
#let phone = "(555) 010-0199"
#let email = "jane.doe@example.com"
#let links = "linkedin.com/in/janedoe | github.com/janedoe"

#align(center)[
  #text(size: 19pt, weight: "bold")[#name]

  #text(size: 9pt)[U.S. Citizen | #phone | #email]

  #text(size: 9pt)[#links]
]

#v(1pt)

#let section(title) = {
  v(3.5pt)
  text(size: 11pt, weight: "bold", smallcaps(title))
  v(-5pt)
  line(length: 100%, stroke: 0.5pt)
  v(1.5pt)
}

// One Education/Experience entry.
//   role:    job title or degree
//   org:     company or school
//   place:   "City, ST"
//   dates:   "Mon YYYY - Mon YYYY" or "... - Present"
//   bullets: list of strings
#let entry(role, org, place, dates, bullets) = {
  text(weight: "bold")[#role]
  linebreak()
  text[#org #h(1fr) #place]
  linebreak()
  text(style: "italic", size: 9pt)[#dates]
  for b in bullets {
    list(marker: [•], body-indent: 0.4em, spacing: 0.25em)[#b]
  }
  v(2pt)
}

// A lighter block for projects (no structured ATS field for these, but kept
// readable and keyword-rich).
#let project(title, stack, bullets) = {
  text(weight: "bold")[#title] + text[ | ] + text(style: "italic", size: 9pt)[#stack]
  for b in bullets {
    list(marker: [•], body-indent: 0.4em, spacing: 0.25em)[#b]
  }
  v(2pt)
}

// ---- Summary --------------------------------------------------------------
// Textkernel (iCIMS), Greenhouse, and Lever extract a summary field; Workday's autofill
// doesn't surface one, so we omit it there to keep the page tight.
#if ats in ("greenhouse", "lever", "icims") {
  section("Summary")
  [Software engineer with 3+ years building backend services and developer tooling across Python, TypeScript, and cloud infrastructure. Focused on APIs, distributed systems, and developer productivity.]
}

// ---- Education ------------------------------------------------------------
#section("Education")

#entry(
  "Bachelor of Science in Computer Science",
  "A State University",
  "Springfield, IL",
  "May 2024",
  (
    "GPA: 3.8 / 4.00.",
    "Relevant Coursework: Data Structures & Algorithms, Operating Systems, Database Systems, Machine Learning.",
  ),
)

// ---- Experience -----------------------------------------------------------
#section("Experience")

#entry(
  "Software Engineer",
  "Example Technologies",
  "San Francisco, CA",
  "Jun 2024 - Present",
  (
    "Designed and shipped a multi-tenant REST API serving 2M requests/day.",
    "Cut p99 latency 40% by introducing request batching and a caching layer.",
    "Mentored two junior engineers and owned the on-call rotation.",
  ),
)

#entry(
  "Software Engineering Intern",
  "Acme Corp",
  "Austin, TX",
  "May 2023 - Aug 2023",
  (
    "Built an internal billing microservice (Python, PostgreSQL) from scratch.",
    "Migrated authentication to OAuth2, reducing login errors 25%.",
  ),
)

// ---- Projects -------------------------------------------------------------
#section("Projects")

#project(
  "Sample Project",
  "Python, FastAPI, React, WebSockets",
  (
    "Architected a real-time pipeline synchronizing client and server state.",
    "Reduced end-to-end latency 50% with an incremental sync protocol.",
  ),
)

// ---- Skills ---------------------------------------------------------------
#section("Skills")

*Languages:* Python, JavaScript, TypeScript, Go, SQL, HTML, CSS

*Frameworks & Libraries:* React, Next.js, Node.js, Flask, FastAPI, REST APIs, WebSockets

#if canonical-skills [
  *Tools:* Amazon Web Services (AWS), Microsoft Azure (Azure), Google Cloud Platform (GCP), Docker, Kubernetes, Git, PostgreSQL, Redis
] else [
  *Tools:* AWS, Azure, GCP, Docker, Kubernetes, Git, PostgreSQL, Redis
]

*Concepts:* Distributed Systems, Backend Development, Microservices, DevOps, CI/CD, Agile

// ---- Certifications -------------------------------------------------------
// Note: some ATS autofill parsers (e.g. Workday's) do not extract certifications at all.
#section("Certifications")

- AWS Certified Solutions Architect – Associate — Amazon Web Services, 2024
