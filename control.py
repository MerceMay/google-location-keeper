#!/usr/bin/python3
"""Keep a headed Chrome pinned to a fixed location and searching Google.

daemon  Run forever: every INTERVAL_MINUTES open a new Google search tab with a
        fixed geolocation, then close the previous one. The DevTools session must
        stay attached, because the override is dropped when the session closes.
check   Ask the current tab for its geolocation and compare with the configured one.
"""
import json
import os
import pathlib
import secrets
import sys
import time
import urllib.request
from urllib.parse import urlencode

import websocket

BASE = "http://127.0.0.1:19229"
TRACK = pathlib.Path("/profile/watch-tab.json")
COORDS = {"latitude": float(os.environ.get("LATITUDE", "37.3394")),
          "longitude": float(os.environ.get("LONGITUDE", "-121.8950"))}
TIMEZONE = os.environ.get("TIMEZONE", "")  # e.g. America/Los_Angeles; empty keeps the system zone
ORIGIN = "https://www.google.com"
TOPICS = ("coastal geology", "library architecture", "native wildflowers",
          "railway history", "astronomy", "urban birdwatching")
PLACES = ("California", "Oregon", "Washington", "Nevada", "Arizona")


def endpoint(path, method="GET"):
    request = urllib.request.Request(BASE + path, method=method)
    with urllib.request.urlopen(request, timeout=8) as response:
        body = response.read()
        return json.loads(body) if body.startswith((b"{", b"[")) else body


class Cdp:
    """One browser-level DevTools connection that multiplexes tab sessions."""

    def __init__(self):
        url = endpoint("/json/version")["webSocketDebuggerUrl"]
        self.ws = websocket.create_connection(url, timeout=30, suppress_origin=True)
        self.next_id = 0

    def call(self, method, params=None, session=None):
        self.next_id += 1
        command = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            command["sessionId"] = session
        self.ws.send(json.dumps(command))
        while True:
            packet = json.loads(self.ws.recv())
            if packet.get("id") == self.next_id:
                if "error" in packet:
                    raise RuntimeError(packet["error"])
                return packet["result"]

    def attach(self, target_id):
        return self.call("Target.attachToTarget", {"targetId": target_id, "flatten": True})["sessionId"]

    def evaluate(self, session, expression):
        result = self.call("Runtime.evaluate", {
            "expression": expression, "awaitPromise": True, "returnByValue": True}, session)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def close(self):
        self.ws.close()


def open_search(cdp):
    """Open a Google search tab with the fixed location applied; returns (target_id, session)."""
    query = f"{secrets.choice(TOPICS)} {secrets.choice(PLACES)}"
    url = "https://www.google.com/search?" + urlencode({"q": query})
    cdp.call("Browser.grantPermissions", {"origin": ORIGIN, "permissions": ["geolocation"]})
    target_id = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    try:
        session = cdp.attach(target_id)
        cdp.call("Emulation.setGeolocationOverride", {**COORDS, "accuracy": 25}, session)
        if TIMEZONE:
            cdp.call("Emulation.setTimezoneOverride", {"timezoneId": TIMEZONE}, session)
        cdp.call("Page.navigate", {"url": url}, session)
        for _ in range(30):
            page = cdp.evaluate(session, "({url:location.href,ready:document.readyState,title:document.title})")
            if page["ready"] in ("interactive", "complete") and "/search?" in page["url"] and page["title"]:
                return target_id, session, page
            time.sleep(1)
        raise RuntimeError("Google did not load")
    except BaseException:
        cdp.call("Target.closeTarget", {"targetId": target_id})
        raise


def daemon():
    interval = int(os.environ.get("INTERVAL_MINUTES", "30")) * 60
    for attempt in range(30):  # Chrome may still be starting
        try:
            cdp = Cdp()
            break
        except Exception as exc:
            print(f"waiting for Chrome ({attempt + 1}): {exc}", flush=True)
            time.sleep(2)
    else:
        raise SystemExit("Chrome did not start")
    previous = None
    while True:
        try:
            target_id, session, page = open_search(cdp)
            TRACK.write_text(json.dumps({"id": target_id}))
            if previous:
                cdp.call("Target.closeTarget", {"targetId": previous})
            previous = target_id
            print(json.dumps({"opened": target_id, "title": page["title"]}), flush=True)
            time.sleep(interval)
        except Exception as exc:  # e.g. a crashed tab or dropped connection: reconnect and retry
            print(f"rotate failed: {exc}", flush=True)
            time.sleep(10)
            try:
                cdp.close()
                cdp = Cdp()
                previous = None
            except Exception as reconnect:
                print(f"reconnect failed: {reconnect}", flush=True)


def check():
    target = json.loads(TRACK.read_text())["id"]
    tab = next(p for p in endpoint("/json/list") if p["id"] == target)
    cdp = Cdp()
    try:
        session = cdp.attach(target)
        location = cdp.evaluate(session, """new Promise(resolve=>navigator.geolocation.getCurrentPosition(
          p=>resolve({latitude:p.coords.latitude,longitude:p.coords.longitude}),
          e=>resolve({error:e.code,message:e.message}),{timeout:8000}))""")
    finally:
        cdp.close()
    if location != COORDS:
        raise SystemExit(f"Browser geolocation differs: {location} != {COORDS}")
    print(json.dumps({"browser": endpoint("/json/version")["Browser"], "geolocation": location, "page": tab["url"]}))


{"daemon": daemon, "check": check}[sys.argv[1]]()
