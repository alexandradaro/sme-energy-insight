"""Walkthrough screenshots of the live app, in one browser session (Playwright, headless Chromium).

Usage (from the app folder):  python tools/take_screenshots.py OUTPUT_FOLDER [APP_URL] [WIDTH]
Default APP_URL: the live app. Pages are reached through the sidebar links so the session (data source, upload) is
kept. Each page is captured at full length once it has finished computing.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
BASE = (sys.argv[2] if len(sys.argv) > 2 else 'https://sme-energy-insight.streamlit.app').rstrip('/')
URL = BASE + '/' if 'localhost' in BASE else BASE + '/~/+/'      # Streamlit Cloud serves the app inside /~/+/
WIDTH, HEIGHT = (int(sys.argv[3]) if len(sys.argv) > 3 else 1440), 900
EXAMPLE_A = 'Company A example (about 7 months, 24/7)'


def wait_idle(page, timeout=420):
    """Wait until Streamlit has finished running the page (no spinner, no 'running' status)."""
    deadline = time.time() + timeout
    page.wait_for_timeout(1500)
    while time.time() < deadline:
        busy = page.evaluate("""() => !!document.querySelector('[data-testid="stSpinner"]') ||
                                 !!document.querySelector('[data-testid="stStatusWidget"] [data-testid="stStatusWidgetRunningIcon"]') ||
                                 /\bStop\b/.test((document.querySelector('[data-testid="stStatusWidget"]') || {}).innerText || '') ||
                                 !document.querySelector('[data-testid="stMain"]')""")
        if not busy:
            page.wait_for_timeout(1500)
            return
        page.wait_for_timeout(1000)
    raise TimeoutError('the app was still running after %d s' % timeout)


def shoot(page, name):
    """Full-length screenshot of the main area: grow the window to the page's height, capture, shrink back."""
    page.mouse.move(WIDTH - 5, HEIGHT - 5)           # pointer off the menu, so no item is shown as hovered
    wait_idle(page)
    height = page.evaluate("""() => {
        const main = document.querySelector('[data-testid="stMain"]');
        return Math.max(main ? main.scrollHeight : 0, document.body.scrollHeight);
    }""")
    page.set_viewport_size({'width': WIDTH, 'height': max(HEIGHT, min(int(height) + 40, 12000))})
    page.wait_for_timeout(800)
    page.screenshot(path=str(OUT / f'{name}.png'))
    page.set_viewport_size({'width': WIDTH, 'height': HEIGHT})
    print('saved', name, flush=True)


def go(page, link_text):
    more = page.locator('[data-testid="stSidebarNavViewButton"]')
    if more.count() and 'more' in more.first.inner_text().lower():      # Streamlit shortens long menus
        more.first.click()
        page.wait_for_timeout(500)
    page.locator('[data-testid="stSidebarNav"]').get_by_role('link', name=link_text, exact=True).click()
    wait_idle(page)


def choose(page, group_text, option, sidebar=False):
    area = page.locator('[data-testid="stSidebar"]') if sidebar else page.locator('[data-testid="stMain"]')
    area.locator('[data-testid="stRadio"]', has_text=group_text).get_by_text(option, exact=True).click()
    wait_idle(page)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': WIDTH, 'height': HEIGHT})
        page.goto(URL, wait_until='domcontentloaded', timeout=180000)
        page.wait_for_selector('[data-testid="stSidebarNav"]', timeout=300000)
        wait_idle(page)

        # Framework stage 1: readiness check
        shoot(page, '01_home')
        for question, answer in [('Do you record electricity', 'Yes'), ('Do you record what each machine', 'Yes'),
                                 ('Do you record production counts', 'No'), ('Do you record stop reasons', 'No'),
                                 ('Is someone responsible', 'Yes'), ('Does management support', 'Yes'),
                                 ('Can someone spend', 'No')]:
            choose(page, question, answer)
        shoot(page, '02_home_starting_point')

        # Guides
        for number, link in [('03', 'Readiness'), ('04', 'Getting data'), ('05', 'Act and improve')]:
            go(page, link)
            shoot(page, f'{number}_guide_{link.lower().replace(" ", "_")}')

        # Company B study example: analysis steps and forecast
        go(page, 'Step 1: Data check')
        choose(page, 'Data', 'Company B (study example)', sidebar=True)
        pages = [('Step 1: Data check', 'step1'), ('Step 2: Idle energy', 'step2'), ('Step 3: State rule', 'step3'),
                 ('Step 4: Context-aware detection', 'step4'), ('Step 5: Priorities', 'step5'), ('Forecast', 'forecast')]
        for i, (link, short) in enumerate(pages):
            go(page, link)
            shoot(page, f'{6 + i:02d}_company_B_{short}')

        # Upload: Company A example file
        go(page, 'Upload your data')
        choose(page, 'Data', EXAMPLE_A)
        page.get_by_text('The data are ready for the analysis steps.').wait_for(timeout=420000)
        wait_idle(page)
        shoot(page, '12_upload_company_A_example')

        go(page, 'Step 1: Data check')
        choose(page, 'Data', 'Your upload', sidebar=True)
        for i, (link, short) in enumerate(pages):
            go(page, link)
            shoot(page, f'{13 + i:02d}_upload_{short}')

        go(page, 'Limits')
        shoot(page, '19_limits')
        go(page, 'About')
        shoot(page, '20_about')
        browser.close()


if __name__ == '__main__':
    main()
