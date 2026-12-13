# Dynamic Curriculum Updates

The mobile app always keeps its Rbuta-authored curriculum bundled for offline study. When the API is configured, the Learn screen also fetches and caches official circular listing metadata and fixed study prompts. If the device is offline or the API is unavailable, the saved items remain visible.

## Current sources and boundaries

The automated listing refresh currently supports:

- [RBI notifications](https://www.rbi.org.in/Scripts/NotificationUser.aspx)
- [SEBI circulars](https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=1&ssid=7&smid=0)
- [NISM education news](https://www.nism.ac.in/news/)

The sync fetches only those fixed HTTPS listing pages from allow-listed official hosts. It stores the circular or announcement title, publication date when listed, and official URL. It does not download circular PDFs, copy their text, summarize legal requirements, or treat a public URL as a reuse license. Study prompts ask learners to inspect applicability, effective dates, and required actions in the original document; they are not regulatory interpretations.

Other regulators and financial institutions are not enabled until their official listing endpoints and use terms are checked. Openly licensed full-text learning materials must continue through the existing library intake with a recorded license and rights confirmation; the circular metadata feed does not bypass that gate.

## Refresh and delivery

Run the sync command from the repository root using the same persistent SQLite database as the API:

```powershell
$env:RBUTA_LIBRARY_DB = ".\data\rbuta.sqlite3"
python -m services.api.curriculum_sync
```

Schedule this command with the deployment's task scheduler (for example, once daily). It reports per-source failures and exits non-zero if any configured source fails. A changed listing layout must be investigated; the service will not silently mark an unparsed listing as current.

The public mobile feed is `GET /v1/curriculum/updates`. An administrator can trigger an immediate refresh with `POST /v1/curriculum/updates/sync` and the existing `X-Library-Admin-Token`. The app requests the cached feed when the Learn screen is focused and persists returned items in local app storage. Opening an official circular still requires network access.

Source dates and content are time-sensitive. Learners should follow the regulator's original publication and check for later amendments or withdrawal notices before relying on a circular.
