# Manual Books and Articles Library

- Port: `DocumentSource`; adapter: manual, backed by the local library repository.
- Mode and status: indexed, rights-confirmed records are `live`/`active`; URL-only, unlicensed, or unparsed sources remain `unavailable`/`pending-access`.
- Access needed: operator-provided content and a recorded license/rights attestation. This adapter does not contact the source URL.
- Endpoint and authentication: `POST /v1/library/manual` for pasted text or URL metadata; `PUT /v1/library/manual/book/file` and `/article/file` for `.txt`, `.md`, `.markdown`, `.pdf`, and `.epub`. All intake and listing calls require `X-Library-Admin-Token` from `RBUTA_LIBRARY_ADMIN_TOKEN`.
- License and terms: the submitter must provide the license and attest to ingestion/display rights. Unconfirmed content is not persisted or indexed.
- Schema mapping: title, author, source URL or filename, publication date, language, license, rights flag, source mode, as-of time, and chunk/page citation.
- Fixture location: `PORT_FIXTURES["DocumentSource"]` in `services/api/integrations.py`; it is a synthetic placeholder, not a learning source.
- Enable checklist: configure an admin token, test with original or licensed content, verify citations and short-excerpt limits, run Phase 2 evals, then use an approved connector only after license review.