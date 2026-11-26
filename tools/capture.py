"""Headless screenshots of the console against a running server (Chromium over CDP).
Usage: python tools/capture.py BASE_URL USER PASSWORD OUT_DIR route[@width] ..."""
import asyncio, base64, json, subprocess, sys, tempfile, time, urllib.request
import httpx, websockets

async def main(base, user, pw, out, routes):
    tok = httpx.post(base + "/api/login", json={"username": user, "password": pw}).json()
    prof = tempfile.mkdtemp()
    proc = subprocess.Popen(["chromium-browser", "--headless=new", "--remote-debugging-port=9333", "--no-first-run",
                             f"--user-data-dir={prof}", "--hide-scrollbars", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json")); break
            except Exception: time.sleep(0.2)
        ws_url = [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            n = 0
            async def cmd(method, **params):
                nonlocal n; n += 1; i = n
                await ws.send(json.dumps({"id": i, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i: return m.get("result", {})
            await cmd("Page.enable")
            await cmd("Page.navigate", url=base + "/login"); await asyncio.sleep(2)
            await cmd("Runtime.evaluate", expression=f"localStorage.setItem('console.token', {json.dumps(tok['token'])});"
                      f"localStorage.setItem('console.user', {json.dumps(json.dumps(tok['user']))})")
            for r in routes:
                path, _, w = r.partition("@"); w = int(w or 1440)
                await cmd("Emulation.setDeviceMetricsOverride", width=w, height=900 if w > 600 else 844,
                          deviceScaleFactor=1, mobile=w <= 600)
                await cmd("Page.navigate", url=base + "/#" + path); await asyncio.sleep(6)
                loc = await cmd("Runtime.evaluate", expression="location.pathname")
                print("at", loc.get("result", {}).get("value"))
                shot = await cmd("Page.captureScreenshot", format="png")
                name = (path.strip("/").replace("/", "_") or "wall") + f"-{w}.png"
                open(f"{out}/{name}", "wb").write(base64.b64decode(shot["data"])); print("saved", name)
    finally:
        proc.terminate()

if __name__ == "__main__":
    a = sys.argv
    asyncio.run(main(a[1], a[2], a[3], a[4], a[5:]))
