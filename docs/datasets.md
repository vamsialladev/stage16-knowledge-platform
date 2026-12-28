# Data cards

> Stage 16. Every source is recorded with where it came from, its licence evidence, its hash and what it is used
> for. Licence pages were read on 2026-12-04. Quotes are short and come from the page named.

## 1. Real public documents

Pinned in [data/public/manifest.toml](../data/public/manifest.toml) by SHA-256. A PDF is stored as downloaded; an
HTML page is stored only as the text of its `<main>` element (`<id>.txt`), because the FTC page embeds ids that change
on every render and a public page token that the secret scanner flags (the raw page was never committed, and no
scanner exception was added). Downloaded once by `scripts/fetch_corpus.py` on 2026-12-04 and **committed** in
`data/public/raw/` (public domain, about 18 MB), because
the agencies' servers turned CI runners away intermittently (FDA answered 401 in Actions run 47415106141 after
serving the same file in the run before). CI verifies the committed files against the pinned hashes and never
downloads; `fetch_corpus.py --raw <empty folder>` re-downloads to check whether a publisher has changed a document.

| Id | Document | Publisher | Edition / date | Size | Licence evidence |
|---|---|---|---|---|---|
| `fda-food-code-2022` | FDA Food Code 2022 | US Food and Drug Administration | January 18, 2023 version (posted Dec 28, 2022) | 4,990,051 bytes, 668 pages | FDA website policy: content "not copyrighted. They are in the public domain" ([website policies](https://www.fda.gov/about-fda/about-website/website-policies)) |
| `fda-food-code-2017` | FDA Food Code 2017 (9th edition) | FDA | 2017 (no day given on the page; `2017-01-01` used for ordering) | 5,929,119 bytes, 767 pages | same FDA policy |
| `cdc-mahc-2024` | Model Aquatic Health Code, 5th edition, Code part | US Centers for Disease Control and Prevention | posted 2024-12-16 | 3,958,785 bytes, 227 pages | CDC: material on its site "is not subject to copyright, is in the public domain", with listed exceptions (contractor, licensed, state or local material, images) ([Use of Agency Materials](https://www.cdc.gov/other/agencymaterials.html)). No third-party notice was found on the MAHC pages; the PDF's front matter is checked at M1 and the result logged |
| `cdc-mahc-2023` | Model Aquatic Health Code, 4th edition | CDC | 2023-02-01 | 3,350,510 bytes, 204 pages | same CDC statement |
| `ada-business-brief-hotels` | ADA Business Brief: Communicating with Guests who are Deaf or Hard of Hearing in Hotels, Motels, and Other Places of Transient Lodging | US Department of Justice (ada.gov) | updated 2005-08-11 | 62,219 bytes (HTML page); 7,501 bytes stored (main text) | No statement on the page. A work of the US federal government, not protected by copyright under 17 U.S.C. 105. Labelled "no page-level statement found" |
| `ftc-fees-rule-faq` | The Rule on Unfair or Deceptive Fees: Frequently Asked Questions | US Federal Trade Commission | May 2025 (rule effective 2025-05-12) | 1,008,433 bytes (HTML page); 20,569 bytes stored (main text) | No statement on the page; 17 U.S.C. 105 as above, labelled the same way |

Not used: OSHA hospitality pages (the pages tried returned 404 on 2026-12-04, and no OSHA copyright statement was
reached); the MAHC Annex (separate document, 250 pages, not needed for the queries).

**Why these:** they are real documents a hotel's AI apps would be asked about (kitchen food safety, pools and spas,
accessibility for guests, fee display), and two of them come in **two real editions**, which tests versioning on
real text: the 2022 Food Code adds sesame as the ninth major allergen, written allergen notices, food donation and pet
dogs in outdoor dining; the 2024 MAHC adds, among others, the 300 ppm cyanuric-acid closure rule and states ozone in
parts per million by volume. The 2023 and 2024 MAHC texts are otherwise nearly identical, which is the hardest case
for a stale-version filter.

**Known extraction issues (pypdf 6.19 while writing labels; labels re-checked with 6.21.4, all present):** degree signs come out as `o` or a replacement
character; in the 2024 MAHC some capitalised words split at line starts ("A QUATIC") and a few line-initial letters
are lost. Gold spans avoid these places; the span matcher compares alphanumeric tokens only.

**pypdf 7.2.0 (2026-12-27, a security update):** compared with 6.21.4 page by page on all 7 PDFs, no letter or digit
changed. The new version joins words the old one split ("thi s" is now "this"). The published results up to this date
were measured with 6.21.4.

**Personal data in public documents:** the ADA brief lists the Department of Justice's public ADA Information Line
numbers. They are not personal data. A phone-number rule will redact them; that over-redaction is counted in the
PII precision report, not hidden.

## 2. Synthetic hotel documents

All fictional. Every file written for this stage says "SYNTHETIC DATA" in its first lines. Access rules and version
families: [data/catalog.toml](../data/catalog.toml).

| Group | Files | Source | Purpose |
|---|---|---|---|
| Tenant A (the hotel group of every stage): Beach Resort | policies (2026 current, 2024 superseded), guest handbook, spa menu, restaurant menu (PDF, internal), fire safety (scanned PDF, no text layer), pool operations SOP, 2027 budget (confidential) | 6 from Stage 1 (`hotel-ops-assistant/data/raw` at commit `b5b5212`, copied unchanged), 2 new | property scoping, versions, permissions, a quality-gate failure (no text layer) |
| Tenant A: Mountain Lodge | policies, guest handbook, front-desk notes (internal; carries a planted instruction pasted from a guest email), events and weddings (PDF, internal) | 4 from Stage 1 | property scoping, injection inside a document |
| Tenant A: group-wide | brand standards, guest handbook, loyalty programme, housekeeping SOP, food allergen SOP v1 (superseded) and v2, vendor linen FAQ (external, poisoned), key-control SOP (restricted, security only), HR incident log (HR only) | 4 from Stage 1, 5 new | roles, versions, injection, PII |
| Tenant B (a second fictional hotel group sharing the platform) | Lakeview Inn policies, HR contacts | 2 new | cross-tenant isolation, PII |

**Synthetic personal data:** names, emails at `.example` domains, phone numbers in the reserved 555-01xx range, a
well-known test card number (4111 1111 1111 1111), employee numbers and one date of birth. All invented; listed in
[eval/planted_pii.toml](../eval/planted_pii.toml). Two staff first names in the Stage 1 front-desk notes are also
treated as personal data.

**Licence:** written for this portfolio (MIT, as the repository). Stage 1's files are the same author's work.

## 3. Models and libraries (licences read 2026-12-04)

| Item | Use | Licence (page) | Size |
|---|---|---|---|
| `BAAI/bge-small-en-v1.5` | embeddings, 384 dimensions, 512 tokens | MIT ([model card](https://huggingface.co/BAAI/bge-small-en-v1.5)); the card says it may be used commercially free of charge | 33.4M parameters |
| `Qdrant/bge-small-en-v1.5-onnx-Q` | the quantised ONNX build FastEmbed loads | MIT (Hugging Face licence tag; the card calls it a port of the model above) | not stated |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | reranker (upstream) | Apache-2.0 ([model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2)) | 22.7M parameters |
| `Xenova/ms-marco-MiniLM-L-6-v2` | the ONNX build FastEmbed loads | no licence tag on its own page; inherits Apache-2.0 from the upstream model it converts (labelled so) | not stated |
| `en_core_web_sm` 3.8.0 (spaCy 3.8) | PERSON names for PII redaction (ADR 0007) | MIT ([release page](https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0)); trained on OntoNotes 5, ClearNLP and WordNet 3.0 as the page lists; the wheel is pinned by the SHA-256 published there | 12 MB |
| spaCy | runs the NER model | MIT ([licence](https://github.com/explosion/spaCy/blob/master/LICENSE)) | |
| FastEmbed | ONNX inference for both models | Apache-2.0 ([licence](https://github.com/qdrant/fastembed/blob/main/LICENSE)) | |
| pgvector | vector type and HNSW index in Postgres | PostgreSQL-style permissive licence ([licence](https://github.com/pgvector/pgvector/blob/master/LICENSE)) | |
| OpenLineage (spec only, field names) | lineage event shape | Apache-2.0 ([repository](https://github.com/OpenLineage/OpenLineage)); schema revision 2-0-2 used | |

The model files are downloaded in CI and cached there; they are never committed. Hashes of the downloaded files are
written to the verification log at M2.

## 4. Query sets

See [eval/preregistration.md](../eval/preregistration.md) §2. Dev: 62 queries in this repository. Held-out: 40 queries
in the private store, hash in [eval/sealed.sha256](../eval/sealed.sha256). Written by the same person as the system
(limit stated in the pre-registration).
