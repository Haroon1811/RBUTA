# Licensed News

- Port: `NewsSource`; adapter and mode: unavailable, pending publisher agreement.
- Access needed: publisher-approved feed or licensed API credentials.
- Endpoint and authentication: not configured; no scraping is performed.
- License and terms: display, caching, excerpt, and expiration rights must be reviewed.
- Schema mapping: article identifier, publisher, URL, publication/expiry dates, language, excerpt rights, source, and mode.
- Sample fixture location: synthetic article metadata in `PORT_FIXTURES["NewsSource"]` in `services/api/integrations.py`; it is not publisher content.
- Enable checklist: confirm publisher rights, implement the adapter and expiry policy, pass contract tests, then stage and smoke-test.

## Historical articles

Rights-cleared historical articles can be added to the manual document library and queried through the authenticated learner pathway. Submit each item as `source_type: "article"` with its publication date, source URL, license name, and `trust_level: "news"`. Set `rights_confirmed: true` and provide article text only when the license or permission allows storing and indexing it. The admin-only ingestion queue must then be processed before it is searchable.

Learners can enable **Search historical news articles only** in the cited lesson screen. That filter searches only active, rights-confirmed article sources marked as news; it does not fetch or scrape URLs. The retrieved material remains untrusted source text and is returned with citations.

Historical article search does not populate the recent-news digest or calculate news/market association. Those features need a licensed provider that supplies valid publication metadata and, for association, licensed sentiment scores. No historical articles are bundled by this integration; live news remains unavailable until a provider and its rights are configured.