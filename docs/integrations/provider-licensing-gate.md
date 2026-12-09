# Market Data Provider Licensing Gate

Market-data activation remains fail-closed until Rbuta has a selected provider and written rights for the exact use case. No exchange page scraping, browser-endpoint reuse, credentials, or live adapter is enabled.

## Findings as of 2026-11-27

- NSE labels its online real-time feeds as paid and says access is through a dedicated line or an authorized data vendor. NSE website terms prohibit automated collection and redistribution without written permission. See [NSE real-time subscription](https://www.nseindia.in/market-data/real-time-data-subscription), [NSE data-sharing policy](https://www.nseindia.in/market-data/nse-data-policy), and [NSE terms](https://www.nseindia.in/nse-terms-of-use).
- BSE exposes quote and market-watch pages, but a public API license or redistribution grant for those endpoints was not verified. Do not treat browser requests as an approved API. Seek written terms from BSE or a vendor that explicitly includes BSE coverage and app display rights.
- There is no open-source code library that grants rights to redistribute broad real-time US exchange data. [Twelve Data's business pricing](https://twelvedata.com/pricing-business) lists external-display market data and real-time US stocks on Venture from $149/month, but separately lists US equities distribution/white-label add-ons. Confirm the full entitlement and price with the provider before use. Its free Basic plan is for internal non-display use.
- [Alpha Vantage's US data policy](https://www.alphavantage.co/realtime_data_policy/) says real-time and 15-minute-delayed US data must come from an exchange-licensed provider. It identifies personal non-commercial premium access and directs commercial applications to sales onboarding.

## Provider approval checklist

Before adding a provider-specific adapter, record the provider, covered exchanges/symbols, real-time or delayed entitlement, display and redistribution rights, caching and retention limits, attribution requirements, rate limits, fees, credential owner, incident contact, and permitted user territories. Confirm the agreement covers a public mobile/web app, not only internal analysis.

After approval, implement a vendor-specific adapter behind the existing `SourcePort` contract. Keep its credentials outside the repository, map results into normalized schemas with source/mode/as-of provenance, and run the live-source rollout checklist in `docs/runbooks/enabling-real-sources.md`.

## Current behavior

`RBUTA_MARKET_DATA_MODE=live` still falls back to the synthetic fixture unless a licensed fetcher is configured and both live-data and license-confirmation flags are enabled. The integration registry keeps market data and news in `pending-access`; no live-data claim should be shown in the app.
