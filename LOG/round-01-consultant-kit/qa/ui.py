from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(
        executable_path=__import__("os").environ.get("CHROMIUM"), args=["--no-sandbox"]
    )
    page = b.new_page(viewport={"width": 390, "height": 860})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((Path("PLE-Wire-Review.html").resolve()).as_uri())
    page.wait_for_function("document.querySelector('#plan').width>500")
    page.screenshot(path="/tmp/review-a.png")
    for r in "ABCDEF":
        page.locator(f'#rows button[data-key="{r}"]').click()
        assert "Row " + r in page.locator("#line").text_content()
    page.locator("#modes button").nth(1).click()
    for opt in [
        "q1",
        "q2",
        "left",
        "right",
        "overlay",
        "wire",
        "words",
        "source",
        "q1",
    ]:
        page.locator(f'#looks button[data-key="{opt}"]').click()
        assert (
            page.locator(f'#looks button[data-key="{opt}"]').get_attribute(
                "aria-pressed"
            )
            == "true"
        )
    page.screenshot(path="/tmp/review-b.png")
    with page.expect_download() as f:
        page.locator("#getsvg").click()
    print(f.value.suggested_filename)
    for n in ["M-101", "F-101", "A-301", "E-101", "A-601", "A-602", "A-101"]:
        page.locator("#sheet").select_option(n)
        page.wait_for_function("n=>!!images[n]", arg=n)
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    print("page errors", errors)
    assert not errors
    b.close()
