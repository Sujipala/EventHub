"""
Capture screenshots of the key screens for your report / GitHub README.

    pip install playwright && playwright install chromium
    python manage.py migrate && python manage.py seed_demo
    python manage.py runserver            # in another terminal
    python scripts/capture_screenshots.py

Images are written to docs/screenshots/.
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
PWD = "Demo@12345"

PUBLIC = [("home", "/"), ("explore", "/events/?sort=popular"), ("calendar", "/events/calendar/"), ("login", "/accounts/login/"), ("register", "/accounts/register/")]
USER = [("my-registrations", "/registrations/"), ("favorites", "/events/favorites/"), ("notifications", "/notifications/"), ("profile", "/accounts/profile/")]
ORGANIZER = [("organizer-dashboard", "/manage/organizer/"), ("create-event", "/events/new/")]
ADMIN = [("admin-overview", "/manage/overview/"), ("admin-events", "/manage/events/?status=pending"), ("admin-users", "/manage/users/"), ("admin-categories", "/manage/categories/")]


def shoot(page, name, url, mobile=False):
    page.goto(BASE + url, wait_until="networkidle")
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / f"{'m-' if mobile else ''}{name}.png"), full_page=True)
    print("saved", name)


def login(context, username):
    page = context.new_page()
    page.goto(BASE + "/accounts/login/")
    page.fill("#id_username", username)
    page.fill("#id_password", PWD)
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")
    return page


with sync_playwright() as p:
    browser = p.chromium.launch()
    desktop = browser.new_context(viewport={"width": 1366, "height": 900})
    page = desktop.new_page()
    for n, u in PUBLIC:
        shoot(page, n, u)
    # event detail (first event card on the explore page)
    page.goto(BASE + "/events/")
    page.click(".event-card h3 a")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=str(OUT / "event-detail.png"), full_page=True)

    for username, pages in (("user1", USER), ("organizer1", ORGANIZER), ("admin", ADMIN)):
        ctx = browser.new_context(viewport={"width": 1366, "height": 900})
        pg = login(ctx, username)
        for n, u in pages:
            shoot(pg, n, u)
        ctx.close()

    mobile = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    mp = mobile.new_page()
    shoot(mp, "home", "/", mobile=True)
    shoot(mp, "explore", "/events/", mobile=True)
    browser.close()
