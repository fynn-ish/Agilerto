"""Open the real page in a real browser with the internet BLOCKED and check that everything works.
Optional developer tool. Needs:   pip install playwright   and   playwright install chromium

    python tools/e2e_offline.py                          # against http://127.0.0.1:8000
    python tools/e2e_offline.py --url http://127.0.0.1:8000 --screenshot offline.png

Every request to any address except the server is blocked and counted. The test passes only if the page works
and nothing tried to reach the outside world.
"""
import argparse
import sys
from urllib.parse import urlparse


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--screenshot")
    ap.add_argument("--channel", help="Use an installed Chromium channel, such as msedge")
    a = ap.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed. Run:  pip install playwright   then   playwright install chromium")
        return 2

    server = urlparse(a.url).hostname
    results, blocked, js_errors = [], [], []

    def check(ok, name, detail=""):
        results.append(ok)
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=a.channel)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.route("**/*", lambda route: route.continue_() if urlparse(route.request.url).hostname == server
                  else (blocked.append(route.request.url), route.abort()))
        page = ctx.new_page()
        page.on("pageerror", lambda e: js_errors.append(str(e)))
        page.goto(a.url, wait_until="load")
        page.get_by_role("button", name="Open emergency hotlines").click()
        hotlines = page.get_by_role("dialog", name="Emergency Hotlines")
        check(hotlines.get_by_role("link", name="Call National Emergency Hotline at 911").is_visible(), "911 is available offline")
        page.keyboard.press("Escape")

        page.get_by_role("button", name="Find Help", exact=True).click()
        page.get_by_text("Offline map ready (PMTiles)", exact=True).wait_for(timeout=15000)
        page.wait_for_selector(".fmark", timeout=15000)
        markers = page.locator(".fmark").count()
        check(markers > 0, "Facility markers are on the map", f"{markers} markers")
        check(page.get_by_role("region", name="Facility list").get_by_role("listitem").count() > 0, "Facility list is filled")

        painted_tiles = """() => [...document.querySelectorAll('canvas.leaflet-tile')].filter(c => {
            try { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) if (d[i]) return true } catch (e) {} return false }).length"""
        page.wait_for_function(painted_tiles, timeout=15000)
        check(page.evaluate(painted_tiles) > 0, "Offline map is drawn from local tiles")

        with page.expect_response(lambda r: "/api/facilities?" in r.url and "radius_km=50" in r.url) as response:
            page.get_by_role("combobox", name="Search radius", exact=True).select_option("50")
        check(response.value.json()["radius_km"] == 50, "Facilities queries support a 50 km radius")
        check(page.get_by_role("application", name="Map of nearby facilities within 50 km", exact=False).is_visible()
              and page.locator(".search-radius-ring").is_visible(), "Map shows the search radius circle")

        page.get_by_role("button", name="Updates", exact=True).click()
        page.get_by_role("heading", name="Official Advisories").wait_for()
        check(page.get_by_role("heading", name="WEATHER", exact=True).is_visible(), "Updates shows weather and advisories")
        page.get_by_role("button", name="News", exact=True).click()
        check(page.get_by_role("heading", name="DISASTER NEWS", exact=True).is_visible(), "News tab is available offline")

        page.get_by_role("button", name="Safety Guides", exact=True).click()
        page.get_by_role("button", name="Earthquake", exact=False).click()
        check(page.get_by_role("dialog", name="Earthquake").get_by_text("Secure heavy furniture and appliances to walls", exact=True).is_visible(),
              "Safety guide is bundled for offline access")
        page.keyboard.press("Escape")

        page.get_by_role("button", name="Home", exact=True).click()
        page.locator("#chat-input").fill("Tulong! May sunog sa bahay namin")
        page.get_by_role("button", name="Send question", exact=True).click()
        page.wait_for_selector("text=Mukhang emergency", timeout=15000)
        check(True, "The assistant answers an emergency with no internet")
        page.locator("#chat-input").fill("Should I evacuate?")
        page.get_by_role("button", name="Send question", exact=True).click()
        page.wait_for_selector("text=Something I can’t answer", timeout=15000)
        check(True, "The assistant politely refuses an evacuation decision")

        if a.screenshot:
            page.screenshot(path=a.screenshot)
        browser.close()

    check(not blocked, "Nothing tried to reach the internet", f"blocked requests: {sorted(set(blocked))[:5]}" if blocked else "")
    check(not js_errors, "No JavaScript errors", "; ".join(js_errors[:2]))
    print(f"\n{results.count(True)} of {len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
