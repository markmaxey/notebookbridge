from pytest_bdd import given, scenarios, then, when

from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter

scenarios("../../features/processing_targets/boilerplate_filter.feature")


@given(
    "a raw web HTML string with navbars, cookie banners, and article text",
    target_fixture="raw_html",
)
def raw_html_fixture() -> str:
    return """
    <html>
      <head><title>Test Article</title></head>
      <body>
        <nav><a href="/home">Home</a><a href="/about">About</a></nav>
        <div class="cookie-banner">Accept cookies to continue</div>
        <main><article><h1>Core Knowledge Title</h1>
        <p>This is high density content for NotebookLM.</p></article></main>
        <footer>Copyright 2026 WidgetCorp</footer>
      </body>
    </html>
    """


@when("the BoilerplateFilter cleans the HTML payload", target_fixture="clean_text")
def clean_html_payload(raw_html: str) -> str:
    filter_instance = BoilerplateFilter()
    return filter_instance.clean_html(raw_html)


@then("the resulting text should contain the core article paragraphs")
def verify_core_content(clean_text: str) -> None:
    assert "Core Knowledge Title" in clean_text
    assert "This is high density content for NotebookLM." in clean_text


@then("the navigation menus and cookie banners should be completely removed")
def verify_noise_stripped(clean_text: str) -> None:
    assert "Accept cookies to continue" not in clean_text
    assert "Copyright 2026 WidgetCorp" not in clean_text
