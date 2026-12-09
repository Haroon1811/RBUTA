# Official Documents

- Port: `DocumentSource`; automated adapter and mode: unavailable, pending per-document rights review. Manual intake uses the `manual-document-library` adapter.
- Access needed: licensed/authorized source or manual upload by an authorized user.
- Endpoint and authentication: `POST /v1/library/manual` for pasted text/URL or `PUT /v1/library/manual/{book|article}/file` for raw file bytes; send `X-Library-Admin-Token` configured through `RBUTA_LIBRARY_ADMIN_TOKEN`. URLs are registered only and are never fetched.
- License and terms: verify each document's license and permitted excerpts before ingestion or display.
- Schema mapping: document identifier, title, issuer, publication date, language, section/page, license, trust level, source, and mode.
- Sample fixture location: synthetic placeholder payload in `PORT_FIXTURES["DocumentSource"]` in `services/api/integrations.py`; no licensed documents are ingested.
- Manual file formats: `.txt`, `.md`, `.markdown`, `.pdf`, and `.epub`; 10 MB maximum; PDF extraction preserves page numbers.
- Enable checklist: confirm rights and license, upload or paste content, inspect pending/indexed status, run citation and rights evals, then enable any automated connector only after approval.