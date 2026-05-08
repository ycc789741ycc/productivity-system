from __future__ import annotations

from productivity_system.news.extractor import ReadabilityArticleExtractor


def test_readability_extracts_title_and_text() -> None:
    html = """
    <html>
      <head><title>My Post</title></head>
      <body>
        <nav>nav garbage that should be discarded</nav>
        <article>
          <h1>My Post</h1>
          <p>This is the first paragraph of the article body.</p>
          <p>The second paragraph adds more substantive content for readers.</p>
        </article>
        <footer>footer text we don't want</footer>
      </body>
    </html>
    """
    extractor = ReadabilityArticleExtractor()
    result = extractor.extract(html, "https://example.com/post")
    assert "first paragraph" in result.text
    assert "second paragraph" in result.text
    assert result.title  # readability returns *something*
    assert result.excerpt is not None and len(result.excerpt) > 0


def test_readability_handles_empty_html() -> None:
    extractor = ReadabilityArticleExtractor()
    result = extractor.extract("", "https://example.com/x")
    # Title falls back to URL; text/excerpt may be empty but the call must not raise.
    assert result.title  # URL fallback


def test_readability_strips_scripts_and_styles() -> None:
    html = """
    <html><body><article>
      <script>alert('x')</script>
      <style>.bad{color:red}</style>
      <p>Real content here.</p>
    </article></body></html>
    """
    extractor = ReadabilityArticleExtractor()
    result = extractor.extract(html, "https://example.com/")
    assert "alert" not in result.text
    assert ".bad" not in result.text
    assert "Real content" in result.text
