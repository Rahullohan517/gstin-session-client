# AI Code Review & Regression Audit Log

This document records the high-risk defect patterns audited while building and reviewing `validator.py`, `models.py`, and `client.py`, along with the exact `pytest` regression tests proving each fix.

## 1. Mod-36 Checksum: Remainder-Zero Wraparound (`IndexError`)
- **Defect pattern:** Computing the check digit as `CHARSET[36 - (total % 36)]` without the outer `% 36`. Whenever the weighted sum is an exact multiple of 36, `total % 36` is `0` and index `36` crashes with `IndexError`.
- **Fix in `src/gstin_client/validator.py`:** Compute `check_val = (36 - (total % 36)) % 36` so remainder `0` wraps cleanly to `'0'`.
- **Regression test:** `tests/test_validator.py::test_valid_gstin_remainder_zero_wraparound_edge_case` (synthetic GSTIN `27AAAAA0000A3Z0`, weighted sum `144`).

## 2. Mod-36 Checksum: Inverted Alternating Multipliers
- **Defect pattern:** Starting the alternating factor sequence at `2` (`2, 1, 2, 1...`) instead of `1` (`1, 2, 1, 2...`), or forgetting to fold products `>= 36` using `quotient + remainder` via `divmod(product, 36)`.
- **Fix in `src/gstin_client/validator.py`:** Enforce `factor = 1 if idx % 2 == 0 else 2` and accumulate `quotient + remainder = divmod(product, 36)`.
- **Regression tests:** `tests/test_validator.py::test_valid_synthetic_gstin_with_numeric_check_digit` and `test_valid_gstin_with_alphabetic_check_digit`.

## 3. Stateless HTTP Calls Dropping Session & CAPTCHA Cookies
- **Defect pattern:** Calling standalone `httpx.get()` and `httpx.post()` across the 3-step lookup flow. Each call uses a fresh ephemeral client, discarding the portal's firewall cookie (`TS...`) from `GET /services/searchtp` and `CaptchaCookie` from `GET /services/captcha`, causing every `POST` lookup to fail.
- **Fix in `src/gstin_client/client.py`:** Encapsulate a single persistent `httpx.Client` inside a context-managed `GSTINClient` so its cookie jar persists across all three requests and closes cleanly on exit.
- **Regression test:** `tests/test_client.py::test_full_session_flow_preserves_cookies_and_parses_active_taxpayer` (asserts both cookies are present on the final `POST` request header).

## 4. Treating HTTP `200 OK` as Unconditional Success
- **Defect pattern:** Calling `response.raise_for_status()` and immediately validating the payload as a taxpayer record. Live DevTools capture confirmed the GST portal returns HTTP `200 OK` with `{"url": "/", "message": null, "errorCode": "SWEB_9000"}` on invalid CAPTCHAs and `SWEB_9035` on unregistered GSTINs.
- **Fix in `src/gstin_client/client.py`:** Inspect `payload.get("errorCode")` before model validation and map `SWEB_9000` to `InvalidCaptchaError`, `SWEB_9035`/`SWEB_9014` to `TaxpayerNotFoundError`, and `5xx`/timeouts to `PortalError`.
- **Regression tests:** `tests/test_client.py::test_invalid_captcha_200_ok_raises_invalid_captcha_error`, `test_not_found_error_code_raises_taxpayer_not_found`, and `test_portal_503_raises_portal_error`.

## 5. Crashing on `null` or Missing Fields for Cancelled Taxpayers
- **Defect pattern:** Typing fields like `tradeNam`, `pradr`, `nba`, and `ctj` as strict non-null strings/dicts/lists. Cancelled or older registrations frequently return `null` or empty strings (`""`) for optional fields, raising `ValidationError`.
- **Fix in `src/gstin_client/models.py`:** Add Pydantic v2 `@field_validator(..., mode="before")` normalizers that convert `null` strings to `""`, empty `cxdt` strings to `None`, nested `pradr.adr` safely to `str`, and `null` activity lists to `[]`.
- **Regression test:** `tests/test_client.py::test_cancelled_taxpayer_with_null_fields_parses_cleanly`.

## 6. Temporary CAPTCHA Image Leakage on Abort
- **Defect pattern:** Writing CAPTCHA images to the current directory (e.g., `captcha.png`) without guaranteed cleanup, leaving stray PNGs behind on errors or `Ctrl+C`.
- **Fix in `src/gstin_client/client.py`:** Manage temp files via `@contextmanager` (`temporary_captcha_file`) using `tempfile.NamedTemporaryFile` with `temp_path.unlink(missing_ok=True)` in a `finally` block.
- **Regression test:** `tests/test_client.py::test_temporary_captcha_file_is_deleted_after_normal_exit_and_exception`.
