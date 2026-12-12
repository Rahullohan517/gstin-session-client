# gstin-session-client

A compliant Python library and interactive CLI that replicates the GST public taxpayer search flow (`services.gst.gov.in/services/searchtp`) using offline Luhn mod-36 GSTIN validation, a persistent `httpx.Client` cookie jar, typed Pydantic v2 models, and strict human-in-the-loop CAPTCHA entry.

## Why This Architecture?

Government portals rarely expose stateless public REST APIs. Instead, they bind security challenges to stateful browser sessions and return application errors inside HTTP `200 OK` JSON payloads.

This project demonstrates four core backend integration patterns:
1. **Fail fast offline:** Validate 15-character GSTIN anatomy, Indian state codes (`01`–`38`, `97`, `99`), embedded PAN format, and the Luhn mod-36 check digit before opening any network connection.
2. **Stateful HTTP sessions:** Preserve firewall (`TS...`) and CAPTCHA (`CaptchaCookie`) cookies across requests using a single context-managed `httpx.Client`.
3. **Explicit error taxonomy:** Separate invalid input (`InvalidGSTINError`), burned CAPTCHAs (`InvalidCaptchaError` on `SWEB_9000`), unregistered IDs (`TaxpayerNotFoundError`), and upstream failures (`PortalError`).
4. **Zero-network deterministic tests:** Mock the entire 3-step portal handshake with `respx` and synthetic JSON fixtures while still exercising `httpx`'s real in-memory cookie jar.

## Session Sequence Flow

| Step | Method & Endpoint | Cookies Sent | Cookies / Output Received | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **0 (Offline)** | `validate_gstin(gstin)` | None | `ParsedGSTIN` or `InvalidGSTINError` | Reject typos, invalid state codes, and bad mod-36 check digits with zero network traffic. |
| **1 (Init)** | `GET /services/searchtp` | None | `Set-Cookie: TS...` (HTTP `200`) | Bootstrap portal session and firewall cookies. |
| **2 (CAPTCHA)** | `GET /services/captcha?rnd=<float>` | `TS...` | `image/png` bytes + `Set-Cookie: CaptchaCookie` | Fetch a fresh, one-shot CAPTCHA bound to the active session; write to a temp PNG that is deleted in `finally`. |
| **3 (Lookup)** | `POST /services/api/search/taxpayerDetails` | `TS...`, `CaptchaCookie` | HTTP `200` JSON (`TaxpayerProfile` or `errorCode`) | Submit `{"gstin": "...", "captcha": "..."}` after human input; map `SWEB_9000` / `SWEB_9035` cleanly. |

> **Portal quirk verified via DevTools:** Submitting a wrong CAPTCHA still returns HTTP `200 OK` with `{"url": "/", "message": null, "errorCode": "SWEB_9000"}`, and the portal invalidates that CAPTCHA immediately. Retrying requires calling `fetch_captcha()` again.

## Compliance & Ethical Boundaries

- **`robots.txt` check:** Checked `https://services.gst.gov.in/robots.txt` prior to development (returned HTTP `404 Not Found`). The client still operates strictly as an interactive single-lookup helper.
- **Why human-in-the-loop (and NOT an AWS Lambda cron job):** This portal deliberately uses a visual CAPTCHA to gate unauthenticated public lookups. Running headless OCR, third-party CAPTCHA-solving APIs, or scheduled serverless scraping jobs violates portal intent and compliance standards. Instead, `cli.py` pauses for manual `input()` on each single lookup and cleans up the temporary PNG immediately.
- **No real PII or cookies in Git:** All fixtures in `tests/fixtures/` and examples below use mathematically valid synthetic GSTINs (`27AAAAA0000A1Z2`, `07ABCDE1234F5ZY`) and fictional business names. Temporary `*.png` files and `.env` are excluded via `.gitignore`.

## Setup & Installation

Requires **Python 3.12+**.

```bash
git clone [https://github.com/Rahullohan517/gstin-session-client.git](https://github.com/Rahullohan517/gstin-session-client.git)
cd gstin-session-client
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
Usage
Interactive CLI
Bash
# Run an interactive single lookup (validates offline first, then prompts for CAPTCHA)
gstin-lookup 27AAAAA0000A1Z2

# Output parsed TaxpayerProfile as formatted JSON
gstin-lookup 27AAAAA0000A1Z2 --json
Example offline validation rejection (zero HTTP calls made):

Plaintext
$ gstin-lookup 27AAAAA0000A1Z9
Validation error: Invalid check digit: expected '2', got '9'.
Python Library
Python
from gstin_client import GSTINClient, validate_gstin

parsed = validate_gstin("27AAAAA0000A1Z2")
print(parsed.state_name, parsed.pan)  # Maharashtra AAAAA0000A

with GSTINClient(timeout=15.0) as client:
    client.init_session()
    with client.temporary_captcha_file() as captcha_path:
        print(f"Open CAPTCHA image at: {captcha_path}")
        code = input("Enter CAPTCHA: ")
    profile = client.lookup_taxpayer(parsed.gstin, code)
    print(profile.model_dump_json(indent=2))
Running Tests
All 21 unit and mocked HTTP tests run offline with zero calls to services.gst.gov.in:

Bash
pytest -v
Project Structure
src/gstin_client/validator.py — Offline 15-character GSTIN parser and Luhn mod-36 check-digit calculator.

src/gstin_client/models.py — Immutable ParsedGSTIN and null-safe TaxpayerProfile Pydantic v2 models.

src/gstin_client/client.py — Stateful GSTINClient managing session cookies, timeouts, error mapping, and temp CAPTCHA cleanup.

src/gstin_client/exceptions.py — Typed exception hierarchy (InvalidGSTINError, InvalidCaptchaError, TaxpayerNotFoundError, PortalError).

src/gstin_client/cli.py — Interactive gstin-lookup CLI with exit codes per failure category.

tests/ — Offline validator edge cases, respx cookie/error/cleanup tests, and synthetic JSON fixtures.

AI_REVIEW.md — Audit log of defect patterns caught and regression-tested.
