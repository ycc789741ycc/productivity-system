from __future__ import annotations

from productivity_system.news.discovery import discover_article_links


def test_discover_links_inside_article_and_main() -> None:
    html = """
    <html><body>
      <nav><a href="/about">About</a></nav>
      <main>
        <article>
          <h2><a href="/post-a">Post A title</a></h2>
        </article>
        <article>
          <a href="/post-b">Post B</a>
        </article>
      </main>
      <footer><a href="/contact">Contact</a></footer>
    </body></html>
    """
    links = discover_article_links(html, "https://example.com/", max_links=10)
    urls = [link.url for link in links]
    assert "https://example.com/post-a" in urls
    assert "https://example.com/post-b" in urls
    # Anchors outside <main>/<article> and not heading-wrapped are dropped.
    assert "https://example.com/about" not in urls
    assert "https://example.com/contact" not in urls


def test_discover_dedupes_and_caps() -> None:
    html = "".join(f"<article><a href='/post-{i}'>P{i}</a></article>" for i in range(5))
    # Add a duplicate.
    html += "<article><a href='/post-1'>dup</a></article>"
    links = discover_article_links(
        f"<html><body>{html}</body></html>", "https://x.test/", max_links=3
    )
    assert len(links) == 3
    assert len({link.url for link in links}) == 3


def test_discover_excludes_offsite_links() -> None:
    html = """
    <article>
      <a href="https://twitter.com/share">Tweet</a>
      <a href="/local-post">Local</a>
    </article>
    """
    links = discover_article_links(html, "https://blog.example.com/", max_links=10)
    urls = [link.url for link in links]
    assert "https://blog.example.com/local-post" in urls
    assert all("twitter.com" not in u for u in urls)


def test_discover_uses_heading_anchors() -> None:
    """Anchors wrapped by an h2 should be picked up even outside <article>."""
    html = """
    <div>
      <h2><a href="/news/today">Today's headline</a></h2>
    </div>
    """
    links = discover_article_links(html, "https://news.example.com/", max_links=5)
    assert any(link.url.endswith("/news/today") for link in links)
