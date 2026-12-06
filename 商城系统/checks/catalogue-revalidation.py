"""Verify that repeat visits reuse the catalogue and real inventory changes invalidate it."""

import argparse
import gzip
from http.client import HTTPConnection
from importlib import import_module
import json
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import sync_playwright

api = import_module("store-journey").api


def fetch(address, encoding, validator=None):
    headers = {"Accept-Encoding": encoding}
    if validator is not None:
        headers["If-None-Match"] = validator
    connection = HTTPConnection(address.hostname, address.port, timeout=30)
    try:
        connection.request("GET", "/api/store/catalogue", headers=headers)
        response = connection.getresponse()
        assert response.getheader("Vary") == "Accept-Encoding"
        assert response.getheader("Cache-Control") == "private, no-cache"
        return response.status, response.getheader("ETag"), response.read()
    finally:
        connection.close()


def check_browser(origin):
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844})
        session = page.context.new_cdp_session(page)
        session.send("Network.enable")
        requests, statuses = {}, {}
        session.on("Network.requestWillBeSent", lambda e: requests.update({e["requestId"]: e["request"]["url"]}))
        session.on("Network.responseReceivedExtraInfo", lambda e: statuses.update({e["requestId"]: e["statusCode"]}))
        for path in ["/", "/compare?sku=SHOP-04-01-01&sku=SHOP-04-02-01"]:
            page.goto(origin + path, wait_until="networkidle")
        transfers = [statuses.get(key) for key, url in requests.items() if url == origin + "/api/store/catalogue"]
        assert transfers == [200, 304], transfers
        print("Chromium storefront to comparison: first download 200, repeat validation 304.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin", required=True)
    args = parser.parse_args()
    origin = args.isolated_origin.rstrip("/")
    address = urlsplit(origin)
    if address.scheme != "http" or address.hostname != "127.0.0.1" or not address.port or address.port in (8761, 8768):
        parser.error("Provide a disposable local storefront.")
    check_browser(origin)
    status, tag, body = fetch(address, "gzip")
    assert status == 200 and tag.startswith('W/"')
    catalogue = gzip.decompress(body)
    assert fetch(address, "identity") == (200, tag, catalogue)
    for validator in [tag, '"older", '+tag[2:], "*"]:
        assert fetch(address, "gzip", validator) == (304, tag, b"")
    assert fetch(address, "gzip", '"older"') == (200, tag, body)
    offers = [item for group in json.loads(catalogue)["products"] for item in group["variants"]]
    selected = next(item for item in offers if item["stock"] >= 5)
    token = api(origin, "demo-login", {"account": "demo-01"})["token"]
    order = api(origin, "demo-orders", {"request": str(uuid4()), "destination_id": "north-home",
                "lines": [{"sku": selected["id"], "quantity": 1}]}, token)["order"]
    try:
        status, reserved_tag, updated = fetch(address, "gzip", tag)
        assert status == 200 and reserved_tag != tag
        current = next(item for group in json.loads(gzip.decompress(updated))["products"]
                       for item in group["variants"] if item["id"] == selected["id"])
        assert current["stock"] == selected["stock"] - 1
        assert fetch(address, "gzip", reserved_tag) == (304, reserved_tag, b"")
    finally:
        api(origin, "demo-orders/cancel", {"order_id": order["id"]}, token)
    assert fetch(address, "gzip", reserved_tag) == (200, tag, body)
    print(f"Repeat body {len(body):,} -> 0 bytes. Reservation and cancellation each served the correct fresh stock.")


if __name__ == "__main__":
    main()
