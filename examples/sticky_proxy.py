#!/usr/bin/env python3
"""Solve a Turnstile widget through a sticky proxy and keep that exit for the redeem.

    PEAK_KEY=... python examples/sticky_proxy.py https://site.example/ <sitekey> http://user:pass@host:port

A token minted on one address and redeemed from another is treated as a new client by most
deployments, and the redeem fails without saying why. One exit for both steps avoids that.
"""
import os
import sys

import requests


def solve(url, sitekey, proxy):
    body = {"task_type": "turnstiletask", "url": url, "sitekey": sitekey, "proxy": proxy}
    r = requests.post("https://api.peak.fo/solve", json=body, timeout=120,
                      headers={"X-API-Key": os.environ["PEAK_KEY"]})
    data = r.json()
    if not data.get("success"):
        raise SystemExit(f"{data.get('error_code')}: {data.get('error')}")
    return data["data"]["token"]


def main() -> int:
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    url, sitekey, proxy = sys.argv[1], sys.argv[2], sys.argv[3]
    tok = solve(url, sitekey, proxy)
    session = requests.Session()
    session.proxies = {"http": proxy, "https": proxy}
    print("token:", tok[:24] + "...")
    print("exit kept for the redeem call:", proxy.split("@")[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
