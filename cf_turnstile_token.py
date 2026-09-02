"""cf-turnstile-token: obtain Cloudflare Turnstile tokens from the command line.

Reads a Turnstile sitekey from a page (or takes it directly), submits a solve
task to the Peak API, and returns a valid ``cf-turnstile-response`` token ready
to inject into a request or form.

Designed for operators, QA pipelines, and integration engineers who need a
repeatable, scriptable way to get through a Turnstile wall without standing up
a full browser.

Typical use::

    cf-turnstile-token --sitekey 0x4AAAAAAAxxxx --url https://example.com/

    cf-turnstile-token --page https://example.com/protected
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Optional
from urllib.request import Request, urlopen

__version__ = "1.0.0"

DEFAULT_API_URL = "https://api.peak.fo/solve"
ENV_API_KEY = "PEAK_API_KEY"

_SITEKEY_RE = re.compile(
    r"""data-sitekey\s*=\s*["']([^"']+)["']"""
    r"""|(?:sitekey|render)\s*[:=]\s*["']([^"']+)["']""",
    re.I,
)


class PeakError(RuntimeError):
    """Raised when the solve request fails or returns an error."""


@dataclass
class SolveResult:
    token: str
    raw: dict


def read_page(url: str, timeout: float = 30.0) -> str:
    """Fetch a page and return its text body."""
    req = Request(url, headers={"User-Agent": "cf-turnstile-token/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def extract_sitekey(html: str) -> Optional[str]:
    """Return the first Turnstile sitekey found in a page, or None."""
    for match in _SITEKEY_RE.finditer(html):
        candidate = next((g for g in match.groups() if g), None)
        if candidate:
            return candidate.strip()
    return None


def build_payload(
    sitekey: str,
    url: str,
    proxy: Optional[str] = None,
    action: Optional[str] = None,
    cdata: Optional[str] = None,
) -> dict:
    """Build the Peak solve payload (see https://peak.fo/docs/turnstile)."""
    payload = {"task_type": "turnstiletask", "sitekey": sitekey, "url": url}
    if proxy:
        payload["proxy"] = proxy
    if action:
        payload["action"] = action
    if cdata:
        payload["cdata"] = cdata
    return payload


def solve(
    api_key: str,
    sitekey: str,
    url: str,
    proxy: Optional[str] = None,
    action: Optional[str] = None,
    cdata: Optional[str] = None,
    api_url: str = DEFAULT_API_URL,
    timeout: float = 180.0,
    retries: int = 3,
) -> SolveResult:
    """Submit a Turnstile solve to Peak and return the token.

    Raises :class:`PeakError` on failure.
    """
    if not api_key:
        raise PeakError(
            "No API key. Set PEAK_API_KEY or pass --api-key "
            "(get a free key at https://peak.fo, code PEAKGH)."
        )
    payload = build_payload(sitekey, url, proxy, action, cdata)
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "X-API-Key": api_key,
        "Content-Type": "application/json",
    }
    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        req = Request(api_url, data=body, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # network / HTTP / JSON
            last_err = exc
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise PeakError(f"Peak request failed after {retries} attempts: {exc}") from exc
        if not data.get("success"):
            raise PeakError(data.get("error") or "Peak solve failed")
        token = (data.get("data") or {}).get("token")
        if not token:
            raise PeakError("Peak response missing data.token")
        return SolveResult(token=token, raw=data)
    raise PeakError(f"Peak request failed: {last_err}")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cf-turnstile-token",
        description="Obtain a Cloudflare Turnstile token via the Peak API.",
    )
    parser.add_argument("--sitekey", help="Turnstile sitekey (0x...)")
    parser.add_argument("--page", help="URL of a page to auto-extract the sitekey from")
    parser.add_argument("--url", help="Target page URL (must end with '/')")
    parser.add_argument("--proxy", help="Proxy in http://user:pass@ip:port format")
    parser.add_argument("--action", help="Optional Turnstile action value")
    parser.add_argument("--cdata", help="Optional Turnstile cdata value")
    parser.add_argument("--api-key", default=os.environ.get(ENV_API_KEY, ""))
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument("--output", choices=["text", "json"], default="text")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    sitekey = args.sitekey
    if not sitekey and args.page:
        html = read_page(args.page)
        sitekey = extract_sitekey(html)
        if not sitekey:
            print(f"error: no Turnstile sitekey found on {args.page}", file=sys.stderr)
            return 2
        print(f"sitekey: {sitekey}", file=sys.stderr)
    if not sitekey:
        parser.error("either --sitekey or --page is required")
    if not args.url:
        parser.error("--url is required (target page URL, ending with '/')")

    try:
        result = solve(
            args.api_key,
            sitekey,
            args.url,
            proxy=args.proxy,
            action=args.action,
            cdata=args.cdata,
            api_url=args.api_url,
            retries=args.retries,
        )
    except PeakError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.output == "json":
        print(json.dumps({"token": result.token, "success": True}, indent=2))
    else:
        print(result.token)
    return 0


if __name__ == "__main__":
    sys.exit(main())