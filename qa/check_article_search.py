"""執行 build.py 後，以本機建置檔檢查文章分類與搜尋選字。"""
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import sync_playwright

PUBLIC = Path(__file__).resolve().parents[1] / "public"
ARTICLES = "https://local.test/articles/"


def serve_local(route):
    url = urlsplit(route.request.url)
    path = (PUBLIC / url.path.lstrip("/")).resolve()
    if url.hostname != "local.test" or PUBLIC not in path.parents:
        return route.abort()
    if path.is_dir():
        path /= "index.html"
    return route.fulfill(path=path) if path.is_file() else route.abort()


def check(page):
    page.goto(ARTICLES)
    summary = page.locator("#kb-h1, #kb-stats, .kb-count")
    default = summary.all_text_contents()
    assert page.locator("#kb-h1").inner_text().strip()
    page.goto(ARTICLES + "?topic=einvoice")
    assert page.url == ARTICLES + "?topic=einvoice"
    assert page.locator("#kb-h1").inner_text() != default[0]
    for topic in ("__proto__", "constructor", "unknown-topic"):
        page.goto(ARTICLES + "?topic=" + topic)
        assert page.url == ARTICLES
        assert summary.all_text_contents() == default
        assert page.locator(".kb-empty").is_hidden()

    page.keyboard.press("Control+k")
    query = page.locator("#sd-q")
    query.fill("綠界")
    selected = page.locator('#sd-list [aria-selected="true"] a')
    target = urljoin(ARTICLES, selected.get_attribute("href"))
    assert target.startswith(ARTICLES) and target != ARTICLES
    for flags in ({"isComposing": True}, {"keyCode": 229}):
        for key in ("ArrowDown", "ArrowUp", "Enter"):
            assert query.evaluate("""(el, opts) => el.dispatchEvent(
                new KeyboardEvent('keydown', {bubbles:true, cancelable:true, ...opts})
            )""", dict(flags, key=key))
    query.press("Enter")
    page.wait_for_url(target)


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for width in (1440, 375):
                page = browser.new_page(viewport={"width": width, "height": 850})
                page.set_default_timeout(4000)
                page.route("**/*", serve_local)
                check(page)
                page.close()
        finally:
            browser.close()
