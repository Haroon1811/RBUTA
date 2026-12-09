# Licensed Transcripts

- Port: `TranscriptSource`; automated adapter and mode: unavailable, pending rights review. Manual intake uses the `manual-transcript-library` adapter.
- Access needed: permission to retrieve or process a transcript; no automated downloader is enabled.
- Endpoint and authentication: `POST /v1/library/manual` for pasted transcript text or a URL registration; send `X-Library-Admin-Token` configured through `RBUTA_LIBRARY_ADMIN_TOKEN`. URL registration never downloads a transcript.
- License and terms: obtain transcript and excerpt rights before ingestion or display.
- Schema mapping: media identifier, speaker, timestamp, text segment, language, license, source, and mode.
- Sample fixture location: empty synthetic segment list in `PORT_FIXTURES["TranscriptSource"]` in `services/api/integrations.py`; no transcripts are retrieved.
- Manual file formats: `.txt`, `.md`, `.markdown`, `.pdf`, and `.epub`; timestamps in pasted transcript text are retained as source text.
- Enable checklist: confirm transcript rights, paste or upload the transcript with its source URL, inspect citations, pass contract and citation tests, and smoke-test before enabling any connector.