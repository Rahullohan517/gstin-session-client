# gstin-session-client

Python library and interactive CLI replicating the GST public taxpayer search flow with offline mod-36 GSTIN checksum validation and human-in-the-loop CAPTCHA entry.

> **Status:** Initial repository scaffold. Offline validator, stateful cookie client, mocked tests, and CLI are in active development.

## Planned Architecture
1. **Offline Validator (`validator.py`)** checks 15-character structure and mod-36 check digit before making any network call.
2. **Stateful Client (`httpx.Client`)** maintains the portal cookie jar across session init, CAPTCHA image fetch, and taxpayer JSON lookup.
3. **Interactive CLI (`cli.py`)** prompts the human operator to solve each CAPTCHA manually and outputs typed `Pydantic v2` models.

## Compliance & Scope
- Strictly human-in-the-loop CAPTCHA entry; zero OCR, zero CAPTCHA bypass, and intentionally not deployed as an automated cron job.
- Single interactive lookups only; synthetic GSTIN fixtures only in `tests/`.
