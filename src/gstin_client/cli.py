"""Interactive CLI for compliant, single-GSTIN public taxpayer lookups."""

import argparse
import sys

from gstin_client.client import GSTINClient
from gstin_client.exceptions import (
    GSTINClientError,
    InvalidCaptchaError,
    InvalidGSTINError,
    PortalError,
    TaxpayerNotFoundError,
)
from gstin_client.models import TaxpayerProfile
from gstin_client.validator import validate_gstin


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gstin-lookup",
        description=(
            "Validate a 15-character GSTIN offline and perform a single interactive "
            "taxpayer lookup with human-in-the-loop CAPTCHA entry."
        ),
    )
    parser.add_argument("gstin", help="15-character Indian GSTIN to look up.")
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the parsed taxpayer profile as formatted JSON.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP request timeout in seconds (default: 15.0).",
    )
    return parser


def _print_profile(profile: TaxpayerProfile) -> None:
    rows = [
        ("GSTIN", profile.gstin),
        ("Legal Name", profile.legal_name or "-"),
        ("Trade Name", profile.trade_name or "-"),
        ("Status", profile.status or "-"),
        ("Taxpayer Type", profile.taxpayer_type or "-"),
        ("Constitution", profile.constitution or "-"),
        ("Registered On", profile.registration_date or "-"),
        ("Cancelled On", profile.cancellation_date or "-"),
        ("E-Invoice", profile.einvoice_status or "-"),
        ("Address", profile.principal_address or "-"),
        (
            "Business Activities",
            ", ".join(profile.nature_of_business) if profile.nature_of_business else "-",
        ),
    ]
    label_width = max(len(label) for label, _ in rows)
    print("\nTaxpayer Profile")
    print("-" * 60)
    for label, value in rows:
        print(f"{label:<{label_width}} : {value}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        parsed = validate_gstin(args.gstin)
    except InvalidGSTINError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 2

    print(f"Offline check OK: {parsed.gstin} ({parsed.state_name}, PAN {parsed.pan})")

    try:
        with GSTINClient(timeout=args.timeout) as client:
            client.init_session()
            with client.temporary_captcha_file() as captcha_path:
                print(f"CAPTCHA image saved temporarily at: {captcha_path}")
                print("Open that PNG image, then type the characters below.")
                captcha_text = input("Enter CAPTCHA: ").strip()

            profile = client.lookup_taxpayer(parsed.gstin, captcha_text)
    except KeyboardInterrupt:
        print("\nLookup cancelled by user.", file=sys.stderr)
        return 130
    except InvalidCaptchaError as exc:
        print(f"CAPTCHA error: {exc}", file=sys.stderr)
        return 3
    except TaxpayerNotFoundError as exc:
        print(f"Not found: {exc}", file=sys.stderr)
        return 4
    except (PortalError, GSTINClientError) as exc:
        print(f"Portal error: {exc}", file=sys.stderr)
        return 5

    if args.as_json:
        print(profile.model_dump_json(indent=2))
    else:
        _print_profile(profile)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
