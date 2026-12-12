"""Unit tests for offline GSTIN structural and mod-36 checksum validation."""

import pytest

from gstin_client.exceptions import InvalidGSTINError
from gstin_client.validator import compute_check_digit, validate_gstin


def test_valid_synthetic_gstin_with_numeric_check_digit() -> None:
    parsed = validate_gstin("27AAAAA0000A1Z2")
    assert parsed.gstin == "27AAAAA0000A1Z2"
    assert parsed.state_code == "27"
    assert parsed.state_name == "Maharashtra"
    assert parsed.pan == "AAAAA0000A"
    assert parsed.entity_code == "1"
    assert parsed.default_char == "Z"
    assert parsed.check_digit == "2"


def test_valid_gstin_normalizes_whitespace_and_lowercase() -> None:
    parsed = validate_gstin("  27aaaaa0000a1z2 \n")
    assert parsed.gstin == "27AAAAA0000A1Z2"


def test_valid_gstin_remainder_zero_wraparound_edge_case() -> None:
    # Weighted sum for 27AAAAA0000A3Z is 144 (144 % 36 == 0) -> check digit must wrap to '0'
    assert compute_check_digit("27AAAAA0000A3Z") == "0"
    parsed = validate_gstin("27AAAAA0000A3Z0")
    assert parsed.check_digit == "0"


def test_valid_gstin_with_alphabetic_check_digit() -> None:
    parsed = validate_gstin("07ABCDE1234F5ZY")
    assert parsed.state_name == "Delhi"
    assert parsed.check_digit == "Y"


@pytest.mark.parametrize(
    "bad_gstin, expected_error",
    [
        ("", "15 characters"),
        ("27AAAAA0000A1Z", "15 characters"),
        ("27AAAAA0000A1Z20", "15 characters"),
        ("00AAAAA0000A1Z5", "Unknown GST state code"),
        ("45AAAAA0000A1Z5", "Unknown GST state code"),
        ("27123450000A1Z2", "15-character structure"),  # digits where PAN expects letters
        ("27AAAAA0000A0Z2", "15-character structure"),  # entity code cannot be 0
        ("27AAAAA0000A1X2", "15-character structure"),  # 14th char must be Z
        ("27AAAAA0000A1Z9", "Invalid check digit"),     # wrong check digit
    ],
)
def test_invalid_gstins_raise_clear_errors(bad_gstin: str, expected_error: str) -> None:
    with pytest.raises(InvalidGSTINError, match=expected_error):
        validate_gstin(bad_gstin)
