import sys, asyncio
from playwright.async_api import async_playwright
async def main(url, out, w, h, clicks):
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-angle=swiftshader","--enable-unsafe-swiftshader","--no-sandbox"])
        pg = await b.new_page(viewport={"width": w, "height": h})
        logs = []; pg.on("console", lambda m: logs.append(m.type + ": " + m.text)); pg.on("pageerror", lambda e: logs.append("ERR " + str(e)))
        await pg.goto(url); await pg.wait_for_function("document.getElementById('load').hidden", timeout=90000)
        for c in clicks:
            await pg.click(c); await pg.wait_for_timeout(300)
        await pg.wait_for_timeout(2500)
        await pg.screenshot(path=out, full_page="full" in sys.argv)
        print("\n".join(logs[:12])); await b.close()
a = sys.argv; asyncio.run(main(a[1], a[2], int(a[3]), int(a[4]), [c for c in a[5:] if c != "full"]))
