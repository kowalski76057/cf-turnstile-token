"""Example: obtain a token and submit it with the requests library."""

import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from turnstile_token_cli import solve  # noqa: E402

API_KEY = os.environ.get("PEAK_API_KEY", "pk_your_api_key")
SITEKEY = "0x4AAAAAAAxxxx"
TARGET_URL = "https://example.com/"


def main():
    # 1. Get a fresh token from Peak.
    result = solve(API_KEY, SITEKEY, TARGET_URL)
    print("token:", result.token[:24], "...")

    # 2. Inject it as the cf-turnstile-response field.
    resp = requests.post(
        "https://example.com/submit",
        data={"cf-turnstile-response": result.token, "payload": "hello"},
        timeout=30,
    )
    print("submit status:", resp.status_code)


if __name__ == "__main__":
    main()