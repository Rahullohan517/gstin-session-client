"""Mocked HTTP tests for GSTINClient using respx and synthetic fixtures."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from gstin_client.client import (
    BASE_URL,
    CAPTCHA_PATH,
    SEARCH_PAGE_PATH,
    TAXPAYER_DETAILS_PATH,
    GSTINClient,
)
from gstin_client.exceptions import (
    InvalidCaptchaError,
    InvalidGSTINError,
    PortalError,
    TaxpayerNotFoundError,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
FAKE_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-captcha-bytes"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


@respx.mock
def test_full_session_flow_preserves_cookies_and_parses_active_taxpayer() -> None:
    search_route = respx.get(f"{BASE_URL}{SEARCH_PAGE_PATH}").mock(
        return_value=httpx.Response(
            200,
            text="<html>GST Search</html>",
            headers={"Set-Cookie": "TS_SYNTHETIC=session_abc; Path=/"},
        )
    )
    captcha_route = respx.get(
        url__startswith=f"{BASE_URL}{CAPTCHA_PATH}"
    ).mock(
        return_value=httpx.Response(
            200,
            content=FAKE_PNG_BYTES,
            headers={
                "Content-Type": "image/png",
                "Set-Cookie": "CaptchaCookie=captcha_xyz; Path=/",
            },
        )
    )
    lookup_route = respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(200, json=load_fixture("active_taxpayer.json"))
    )

    with GSTINClient() as client:
        client.init_session()
        img_bytes = client.fetch_captcha()
        profile = client.lookup_taxpayer("27AAAAA0000A1Z2", "AB12CD")

    assert search_route.called
    assert captcha_route.called
    assert lookup_route.called
    assert img_bytes == FAKE_PNG_BYTES

    # Verify Request 2 sent Request 1's cookie
    captcha_req_cookies = captcha_route.calls[0].request.headers.get("cookie", "")
    assert "TS_SYNTHETIC=session_abc" in captcha_req_cookies

    # Verify Request 3 sent BOTH cookies and exact JSON payload
    post_request = lookup_route.calls[0].request
    post_cookies = post_request.headers.get("cookie", "")
    assert "TS_SYNTHETIC=session_abc" in post_cookies
    assert "CaptchaCookie=captcha_xyz" in post_cookies
    assert json.loads(post_request.content) == {
        "gstin": "27AAAAA0000A1Z2",
        "captcha": "AB12CD",
    }

    assert profile.gstin == "27AAAAA0000A1Z2"
    assert profile.legal_name == "ACME SYNTHETIC LABS PRIVATE LIMITED"
    assert profile.status == "Active"
    assert profile.cancellation_date is None
    assert "MUMBAI" in profile.principal_address


@respx.mock
def test_cancelled_taxpayer_with_null_fields_parses_cleanly() -> None:
    respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(200, json=load_fixture("cancelled_taxpayer.json"))
    )

    with GSTINClient() as client:
        profile = client.lookup_taxpayer("07ABCDE1234F5ZY", "XY98ZT")

    assert profile.status == "Cancelled"
    assert profile.cancellation_date == "15/03/2024"
    assert profile.trade_name == ""
    assert profile.principal_address == ""
    assert profile.nature_of_business == []
    assert profile.centre_jurisdiction == ""


@respx.mock
def test_invalid_captcha_200_ok_raises_invalid_captcha_error() -> None:
    respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(200, json=load_fixture("invalid_captcha.json"))
    )

    with GSTINClient() as client:
        with pytest.raises(InvalidCaptchaError, match="SWEB_9000"):
            client.lookup_taxpayer("27AAAAA0000A1Z2", "000000")


@respx.mock
def test_not_found_error_code_raises_taxpayer_not_found() -> None:
    respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(200, json=load_fixture("not_found.json"))
    )

    with GSTINClient() as client:
        with pytest.raises(TaxpayerNotFoundError, match="SWEB_9035"):
            client.lookup_taxpayer("27AAAAA0000A1Z2", "AB12CD")


@respx.mock
def test_portal_503_raises_portal_error() -> None:
    respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(503, text="Service Unavailable")
    )

    with GSTINClient() as client:
        with pytest.raises(PortalError, match="HTTP 503"):
            client.lookup_taxpayer("27AAAAA0000A1Z2", "AB12CD")


@respx.mock
def test_timeout_raises_portal_error() -> None:
    respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        side_effect=httpx.ReadTimeout("timed out")
    )

    with GSTINClient(timeout=1.0) as client:
        with pytest.raises(PortalError, match="Timed out"):
            client.lookup_taxpayer("27AAAAA0000A1Z2", "AB12CD")


@respx.mock
def test_invalid_gstin_fails_offline_without_any_network_call() -> None:
    route = respx.post(f"{BASE_URL}{TAXPAYER_DETAILS_PATH}").mock(
        return_value=httpx.Response(200, json={})
    )

    with GSTINClient() as client:
        with pytest.raises(InvalidGSTINError, match="Invalid check digit"):
            client.lookup_taxpayer("27AAAAA0000A1Z9", "AB12CD")

    assert not route.called


@respx.mock
def test_temporary_captcha_file_is_deleted_after_normal_exit_and_exception() -> None:
    respx.get(url__startswith=f"{BASE_URL}{CAPTCHA_PATH}").mock(
        return_value=httpx.Response(
            200,
            content=FAKE_PNG_BYTES,
            headers={"Content-Type": "image/png"},
        )
    )

    with GSTINClient() as client:
        # Case 1: Normal exit
        with client.temporary_captcha_file() as path_ok:
            assert path_ok.exists()
            assert path_ok.read_bytes() == FAKE_PNG_BYTES
        assert not path_ok.exists()

        # Case 2: User aborts mid-prompt (KeyboardInterrupt / runtime error)
        leaked_path: Path | None = None
        with pytest.raises(RuntimeError, match="simulated abort"):
            with client.temporary_captcha_file() as path_err:
                leaked_path = path_err
                assert path_err.exists()
                raise RuntimeError("simulated abort")
        assert leaked_path is not None
        assert not leaked_path.exists()
