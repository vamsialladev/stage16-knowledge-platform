# Runbook: bad ingest

**When:** a document lands in quarantine, an ingest run fails, the freshness SLO is at risk, or a data owner reports
that their new version is not being served.

1. **Find the run.** `GET /v1/documents/{id}` shows the latest version, its quality result and reason code
   (`Q1_NO_TEXT` … `Q8_SIZE`), and the lineage run id. The lineage event says which source file (by hash) was read.
2. **Read the reason, not the text.** The reason code and counts are enough to act; open the source file only if the
   data owner asks you to and you may read it.
3. **Fix by reason:**
   - `Q1_NO_TEXT`: a scan without a text layer. Ask the owner for the original digital file. OCR is not offered.
   - `Q2_ENCODING`: re-export as UTF-8 or a text-based PDF.
   - `Q3_CATALOGUE`, `Q4_PUBLIC_SCOPE`: the owner corrects the catalogue entry (tenant, properties, roles,
     classification, family, effective date). Never widen access to make a document pass.
   - `Q5_DUPLICATE`: decide which id is the document; retire the other.
   - `Q6_FAMILY_DATE`: give the new version its real effective date.
   - `Q7_TOMBSTONED`: the content was forgotten on purpose. Re-ingest only if the data owner lifts the tombstone in
     writing; record the reason.
   - `Q8_SIZE`: split the document or raise the limit by a decision record.
4. **Resubmit** through the connector or `POST /v1/documents`. Confirm the new version is current and the old one is
   not served (`GET /v1/documents/{id}`, then a search as a permitted principal).
5. **If the old version is still served** after a successful ingest: that breaks SLO 2. Follow
   [leak-report](leak-report.md) steps 1–3 (fail closed for the family) and open an incident.
6. **Record** the incident (time, reason code, fix, who approved) in the operations log. No document text in the log.
