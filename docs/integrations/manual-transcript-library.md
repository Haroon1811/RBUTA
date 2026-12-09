# Manual Transcript Library

- Port: `TranscriptSource`; adapter: manual, backed by the local library repository.
- Mode and status: pasted/uploaded transcript text with confirmed rights is `live`/`active`; a video URL without authorized transcript text remains `unavailable`/`pending-access`.
- Access needed: operator-supplied transcript and permission to process/display it. The adapter never downloads a YouTube transcript or follows the video URL.
- Endpoint and authentication: `POST /v1/library/manual` for pasted transcript text or URL metadata; `PUT /v1/library/manual/transcript/file` for an authorized transcript file. Calls require `X-Library-Admin-Token` from `RBUTA_LIBRARY_ADMIN_TOKEN`.
- License and terms: record the transcript license and attest to rights before indexing. Keep timestamps in the submitted text for citation.
- Schema mapping: title, media URL, author/speaker, language, publication date, license, source mode, as-of time, and excerpt citation.
- Fixture location: `PORT_FIXTURES["TranscriptSource"]` in `services/api/integrations.py`; it is an empty synthetic fixture and never represents a real transcript.
- Enable checklist: confirm transcript rights, submit the text manually, verify timestamp citations and short excerpts, run Phase 2 evals, then consider an approved connector separately.