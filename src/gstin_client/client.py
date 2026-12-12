"""Stateful HTTP client for the GST public taxpayer search flow."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import random
import tempfile
from types import TracebackType

import httpx
from pydantic import ValidationError

from gstin_client.exceptions import (
    InvalidCaptchaError,
    PortalError,
    TaxpayerNotFoundError,
)
from gstin_client.models import TaxpayerProfile
from gstin_client.validator import validate_gstin

BASE_URL = "https://services.gst.gov.in"
SEARCH_PAGE_PATH = "/services/searchtp"
CAPTCHA_PATH = "/services/captcha"
TAXPAYER_DETAILS_PATH = "/services/api/search/taxpayerDetails"

INVALID_CAPTCHA_CODES = {"SWEB_9000"}
NOT_FOUND_ERROR_CODES = {"SWEB_9035", "SWEB_9014"}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}{SEARCH_PAGE_PATH}",
}


class GSTINClient:
    """Cookie-bound client for interactive single-GSTIN lookups."""

    def __init__(self, timeout: float = 15.0) -> None:
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers=DEFAULT_HEADERS,
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
        )

    def __enter__(self) -> "GSTINClient":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def init_session(self) -> None:
        """Step 1: Fetch the search page to initialize portal cookies."""
        try:
            response = self._client.get(
                SEARCH_PAGE_PATH,
                headers={"Accept": "text/html,application/xhtml+xml"},
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise PortalError("Timed out while initializing GST portal session.") from exc
        except httpx.HTTPError as exc:
            raise PortalError(f"Failed to initialize GST portal session: {exc}") from exc

    def fetch_captcha(self) -> bytes:
        """Step 2: Fetch a session-bound PNG CAPTCHA image."""
        cache_buster = f"{random.random():.16f}"
        try:
            response = self._client.get(
                CAPTCHA_PATH,
                params={"rnd": cache_buster},
                headers={"Accept": "image/png,image/*;q=0.8"},
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise PortalError("Timed out while fetching CAPTCHA image.") from exc
        except httpx.HTTPError as exc:
            raise PortalError(f"Failed to fetch CAPTCHA image: {exc}") from exc

        content_type = response.headers.get("content-type", "").lower()
        is_png = response.content.startswith(b"\x89PNG")
        if "image/" not in content_type and not is_png:
            raise PortalError(
                f"Expected CAPTCHA image bytes, got content-type {content_type!r}."
            )

        return response.content

    @contextmanager
    def temporary_captcha_file(self) -> Iterator[Path]:
        """Fetch a CAPTCHA image into a temporary PNG file and always delete it on exit."""
        image_bytes = self.fetch_captcha()
        with tempfile.NamedTemporaryFile(
            prefix="gstin_captcha_",
            suffix=".png",
            delete=False,
        ) as tmp_file:
            tmp_file.write(image_bytes)
            temp_path = Path(tmp_file.name)

        try:
            yield temp_path
        finally:
            temp_path.unlink(missing_ok=True)

    def lookup_taxpayer(self, gstin: str, captcha: str) -> TaxpayerProfile:
        """Step 3: Validate GSTIN offline, submit CAPTCHA, and parse taxpayer details."""
        parsed = validate_gstin(gstin)

        cleaned_captcha = captcha.strip()
        if not cleaned_captcha:
            raise InvalidCaptchaError("CAPTCHA input cannot be empty.")

        try:
            response = self._client.post(
                TAXPAYER_DETAILS_PATH,
                json={"gstin": parsed.gstin, "captcha": cleaned_captcha},
                headers={
                    "Accept": "application/json, text/plain, */*",
                    "Content-Type": "application/json;charset=UTF-8",
                },
            )
        except httpx.TimeoutException as exc:
            raise PortalError("Timed out waiting for taxpayer lookup response.") from exc
        except httpx.HTTPError as exc:
            raise PortalError(f"Network error during taxpayer lookup: {exc}") from exc

        if response.status_code >= 500:
            raise PortalError(f"GST portal server error (HTTP {response.status_code}).")
        if response.status_code != 200:
            raise PortalError(
                f"Unexpected HTTP status {response.status_code} from taxpayer endpoint."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise PortalError("GST portal returned non-JSON response.") from exc

        if not isinstance(payload, dict):
            raise PortalError("Unexpected JSON payload structure from GST portal.")

        error_code = payload.get("errorCode")
        if error_code:
            message = str(payload.get("message") or "").strip()
            if error_code in INVALID_CAPTCHA_CODES:
                raise InvalidCaptchaError(
                    f"Portal rejected CAPTCHA ({error_code}). Fetch a new CAPTCHA and retry."
                )
            if error_code in NOT_FOUND_ERROR_CODES or "not found" in message.lower():
                raise TaxpayerNotFoundError(
                    f"Taxpayer {parsed.gstin} not found on GST portal ({error_code})."
                )
            raise PortalError(
                f"GST portal error {error_code}: {message or 'unknown error'}"
            )

        if not payload.get("gstin"):
            raise TaxpayerNotFoundError(
                f"No taxpayer record returned for GSTIN {parsed.gstin}."
            )

        try:
            return TaxpayerProfile.model_validate(payload)
        except ValidationError as exc:
            raise PortalError(f"Failed to parse taxpayer profile: {exc}") from exc
