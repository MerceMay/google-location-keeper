#!/usr/bin/python3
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
EXT = "hhnhplojcganfmfimkeboiipphklcbih"
TRACK = pathlib.Path("/profile/watch-tab.json")
COORDS = {"latitude": float(os.environ.get("LATITUDE", "37.3394")), "longitude": float(os.environ.get("LONGITUDE", "-121.8950"))}


def endpoint(path, method="GET"):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, method=method), timeout=8) as r:
        body = r.read()
        return json.loads(body) if body.startswith((b"{", b"[")) else body


def browser_call(method, params=None, tab=None):
    url = endpoint("/json/version")["webSocketDebuggerUrl"]
    ws = websocket.create_connection(url, timeout=20, suppress_origin=True)
    try:
        def send(identifier, method, params, session=None):
            command = {"id": identifier, "method": method, "params": params or {}}
            if session:
                command["sessionId"] = session
            ws.send(json.dumps(command))
            while True:
                packet = json.loads(ws.recv())
                if packet.get("id") == identifier:
                    if "error" in packet:
                        raise RuntimeError(packet)
                    return packet["result"]
        session = send(1, "Target.attachToTarget", {"targetId": tab["id"], "flatten": True})["sessionId"] if tab else None
        return send(2, method, params, session)
    finally:
        ws.close()


def close(tab_id):
    return browser_call("Target.closeTarget", {"targetId": tab_id})


def evaluate(tab, expression):
    result = browser_call("Runtime.evaluate", {
        "expression": expression, "awaitPromise": True, "returnByValue": True,
    }, tab)
    if "exceptionDetails" in result:
        raise RuntimeError(result)
    return result["result"].get("value")


def setup():
    tab = endpoint(f"/json/new?chrome-extension://{EXT}/options.html", "PUT")
    try:
        result = None
        for _ in range(45):
            try:
                result = evaluate(tab, """(async()=>{if(typeof Browser==='undefined')return null;
                  await Browser.rpc.call(null,'saveFixedPos',[COORDINATES]);
                  await Browser.rpc.call(null,'setFixedPosNoAPI',[true]);
                  const st=await Browser.storage.get();
                  await Browser.rpc.call(null,'saveOptions',[{...st, defaultLevel:'fixed', paused:false}]);
                  const out=await Browser.storage.get();
                  return {level:out.defaultLevel,position:out.fixedPos,title:document.title};
                })()""".replace("COORDINATES", json.dumps(COORDS)))
                if result:
                    break
            except RuntimeError as exc:
                if "Browser.storage.get is not a function" in str(exc):
                    raise
            time.sleep(2)
        if not result or result["level"] != "fixed" or result["position"] != COORDS:
            raise RuntimeError("Extension did not confirm fixed location")
        print(json.dumps(result))
    finally:
        close(tab["id"])


def rotate():
    previous = json.loads(TRACK.read_text()) if TRACK.exists() else {}
    topics = ("coastal geology", "library architecture", "native wildflowers",
              "railway history", "astronomy", "urban birdwatching")
    places = ("California", "Oregon", "Washington", "Nevada", "Arizona")
    query = f"{secrets.choice(topics)} {secrets.choice(places)}"
    url = "https://www.google.com/search?" + urlencode({"q": query})
    tab = endpoint("/json/new?" + url, "PUT")
    try:
        for _ in range(20):
            page = evaluate(tab, "({url:location.href,ready:document.readyState,title:document.title})")
            if page and page["ready"] in ("interactive", "complete") and page["url"].startswith("https://www.google.") and "/search?" in page["url"] and page["title"]:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Google did not load")
    except BaseException:
        close(tab["id"])
        raise
    temporary = TRACK.with_suffix(".tmp")
    temporary.write_text(json.dumps({"id": tab["id"]}))
    temporary.replace(TRACK)
    if previous.get("id") in {p["id"] for p in endpoint("/json/list")}:
        close(previous["id"])
    print(json.dumps({"opened": tab["id"], "previous": previous.get("id"), **page}))


def check():
    target = json.loads(TRACK.read_text())["id"]
    tab = next(p for p in endpoint("/json/list") if p["id"] == target)
    loc = evaluate(tab, """new Promise(resolve=>navigator.geolocation.getCurrentPosition(
      p=>resolve({latitude:p.coords.latitude,longitude:p.coords.longitude}),
      e=>resolve({error:e.code,message:e.message}),{timeout:8000}))""")
    if loc != COORDS:
        raise RuntimeError(f"Browser geolocation differs: {loc}")
    print(json.dumps({"browser": endpoint("/json/version")["Browser"], "geolocation": loc, "page": tab["url"]}))


def daemon():
    """Configure the extension once, then replace the Google tab every INTERVAL_MINUTES."""
    interval = int(os.environ.get("INTERVAL_MINUTES", "30")) * 60
    for attempt in range(30):
        try:
            setup()
            break
        except Exception as exc:  # Chrome may still be starting
            print(f"setup retry {attempt + 1}: {exc}", flush=True)
            time.sleep(5)
    else:
        raise SystemExit("setup failed")
    while True:
        for attempt in range(3):
            try:
                rotate()
                break
            except Exception as exc:  # e.g. a crashed tab: log and retry
                print(f"rotate failed ({attempt + 1}/3): {exc}", flush=True)
                time.sleep(10)
        time.sleep(interval)


{"setup": setup, "rotate": rotate, "check": check, "daemon": daemon}[sys.argv[1]]()

