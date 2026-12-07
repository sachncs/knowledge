"""Tests for knowledge.sources: sectioning, digests, slugs, and fetching."""

from __future__ import annotations

import datetime as dt
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from knowledge.exceptions import FetchError
from knowledge.sources import (
    Fetched,
    Fetcher,
    HtmlSource,
    MarkdownSource,
    Section,
    Source,
    normalize_text,
    slugify,
)


def markdown(text: str) -> list[Section]:
    """Splits Markdown text into sections."""
    return MarkdownSource(Fetched("doc.md", text, "text/markdown")).sections()


def html(text: str) -> list[Section]:
    """Splits HTML text into sections."""
    return HtmlSource(Fetched("doc.html", text, "text/html")).sections()


def titled(sections: list[Section], title: str) -> Section:
    """Returns the section whose last path element is ``title``."""
    return next(section for section in sections if section.path and section.path[-1] == title)


# Markdown sectioning


def test_markdown_splits_on_headings_with_nested_paths() -> None:
    sections = markdown("# Guide\n\nIntro.\n\n## Install\n\nRun it.\n\n## Use\n\nCall it.\n")
    assert [s.path for s in sections] == [("Guide",), ("Guide", "Install"), ("Guide", "Use")]
    assert [s.level for s in sections] == [1, 2, 2]
    assert titled(sections, "Install").text == "Run it."


def test_markdown_heading_inside_fenced_code_is_not_a_heading() -> None:
    text = "# Guide\n\n```sh\n# not a heading\necho hi\n```\n\n## Real\n\nBody.\n"
    sections = markdown(text)
    assert [s.path[-1] for s in sections] == ["Guide", "Real"]
    assert "# not a heading" in titled(sections, "Guide").text


def test_markdown_preamble_before_first_heading() -> None:
    sections = markdown("Some preamble text.\n\n# Title\n\nBody.\n")
    assert sections[0].path == ()
    assert sections[0].level == 0
    assert sections[0].text == "Some preamble text."
    assert sections[0].title == "Introduction"


def test_markdown_no_preamble_section_when_document_starts_with_heading() -> None:
    sections = markdown("# Title\n\nBody.\n")
    assert [s.path for s in sections] == [("Title",)]


def test_markdown_anchor_line_before_heading_is_collected() -> None:
    sections = markdown('# Doc\n\nText.\n\n<a id="lint"></a>\n## Lint\n\nRules.\n')
    lint = titled(sections, "Lint")
    assert lint.anchors == ("lint",)
    assert lint.anchor == "lint"


def test_markdown_several_anchor_lines_keep_order_primary_last() -> None:
    text = (
        '# Doc\n\nText.\n\n<a id="old-name"></a>\n<a id="v2"></a> <a name="lint"></a>\n\n## Lint\n'
    )
    lint = titled(markdown(text), "Lint")
    assert lint.anchors == ("old-name", "v2", "lint")
    assert lint.anchor == "lint"


def test_markdown_anchor_collection_stops_at_content() -> None:
    text = '# Doc\n\n<a id="stale"></a>\nSome prose.\n\n## Lint\n'
    assert titled(markdown(text), "Lint").anchors == ()


def test_markdown_anchor_only_and_comment_lines_are_not_content() -> None:
    text = '# Doc\n\nKept.\n\n<!-- editor note -->\n\n<a id="next"></a>\n## Next\n\n<!-- x -->\n'
    sections = markdown(text)
    assert titled(sections, "Doc").text == "Kept."
    assert titled(sections, "Next").is_empty


def test_markdown_empty_parent_section_is_kept() -> None:
    sections = markdown("# Doc\n\n## Child\n\nBody.\n")
    assert titled(sections, "Doc").is_empty
    assert titled(sections, "Child").plain_text == "Body."


def test_section_title_drops_numbering() -> None:
    assert Section(("Doc", "2.1 Lint rules"), 2, "").title == "Lint rules"


# HTML sectioning


def test_html_headings_h1_to_h6() -> None:
    body = "".join(f"<h{n}>H{n}</h{n}><p>t{n}</p>" for n in range(1, 7))
    sections = html(f"<html><body>{body}</body></html>")
    assert [s.level for s in sections] == [1, 2, 3, 4, 5, 6]
    assert sections[-1].path == ("H1", "H2", "H3", "H4", "H5", "H6")
    assert sections[-1].text == "t6"


def test_html_heading_id_and_nested_anchor() -> None:
    page = (
        "<html><body>"
        '<h1 id="top">Top</h1><p>a</p>'
        '<h2><a name="nested"></a>Nested</h2><p>b</p>'
        '<h2><span><a id="deep">Deep</a></span></h2><p>c</p>'
        "</body></html>"
    )
    sections = html(page)
    assert titled(sections, "Top").anchors == ("top",)
    assert titled(sections, "Nested").anchors == ("nested",)
    assert titled(sections, "Deep").anchors == ("deep",)


def test_html_skips_script_style_and_nav() -> None:
    page = (
        "<html><head><style>p{color:red}</style></head><body>"
        "<nav><p>Menu link</p></nav>"
        "<h1>Title</h1><script>var secret = 1;</script><p>Visible.</p>"
        "</body></html>"
    )
    text = titled(html(page), "Title").text
    assert text == "Visible."


def test_html_pre_keeps_line_breaks() -> None:
    page = "<html><body><h1>Code</h1><pre>line one\n    line two</pre></body></html>"
    assert "line one\n    line two" in titled(html(page), "Code").text


def test_html_prefers_main_over_body() -> None:
    page = (
        "<html><body><div><h1>Chrome</h1><p>Outside.</p></div>"
        "<main><h1>Real</h1><p>Inside.</p></main></body></html>"
    )
    sections = html(page)
    assert [s.path for s in sections] == [("Real",)]
    assert sections[0].text == "Inside."


def test_html_prefers_article_over_body() -> None:
    page = (
        "<html><body><aside><p>Sidebar.</p></aside>"
        "<article><h1>Post</h1><p>Words.</p></article></body></html>"
    )
    sections = html(page)
    assert [s.path for s in sections] == [("Post",)]


def test_html_block_containing_heading_is_walked() -> None:
    page = "<html><body><h1>A</h1><blockquote><h2>B</h2><p>inner</p></blockquote></body></html>"
    sections = html(page)
    assert titled(sections, "B").text == "inner"


# Section.digest


def test_digest_stable_under_whitespace_and_markup() -> None:
    plain = Section(("Doc", "Lint"), 2, "Always run the linter before you commit.")
    styled = Section(("Doc", "Lint"), 2, "Always run   the **linter**\nbefore you `commit`.\n")
    assert plain.digest == styled.digest


def test_digest_changes_with_content() -> None:
    first = Section(("Doc", "Lint"), 2, "Always run the linter.")
    assert first.digest != Section(("Doc", "Lint"), 2, "Never run the linter.").digest
    assert first.digest != Section(("Doc", "Format"), 2, "Always run the linter.").digest


def test_digest_is_hex_sha256() -> None:
    digest = Section(("A",), 1, "x").digest
    assert len(digest) == 64
    assert all(ch in "0123456789abcdef" for ch in digest)


# slugify and normalize_text


@pytest.mark.parametrize(
    ("heading", "slug"),
    [
        ("2.1 Lint", "lint"),
        ("2.1. Lint Rules", "lint-rules"),
        ("§ 3 Scope", "scope"),
        ("10 Things", "things"),
        ("Use `ruff` & *mypy*!", "use-ruff-mypy"),
        ("Café Ünïcode", "cafe-unicode"),
        ("../../etc/passwd", "etc-passwd"),
        ("日本語", "section"),
        ("", "section"),
    ],
)
def test_slugify(heading: str, slug: str) -> None:
    assert slugify(heading) == slug


def test_slugify_is_filesystem_safe_and_bounded() -> None:
    for heading in ["a/b\\c:d*e?f", "x" * 200, "..", "  -- Lead --  ", "A.B"]:
        slug = slugify(heading)
        assert slug and len(slug) <= 60
        assert set(slug) <= set("abcdefghijklmnopqrstuvwxyz0123456789-")
        assert not slug.startswith("-") and not slug.endswith("-")


def test_normalize_text() -> None:
    assert normalize_text("  “Use”  **bold**\n\n`code` ‘x’ ") == "\"Use\" bold code 'x'"
    assert normalize_text("a <!-- hidden --> b") == "a b"
    assert normalize_text('see <a href="#x">link</a>') == "see link"
    assert normalize_text("ﬁle") == "file"


# Source.open


@pytest.mark.parametrize(
    ("content_type", "text", "kind"),
    [
        ("text/html", "# Not markdown", HtmlSource),
        ("application/xhtml+xml", "<p>x</p>", HtmlSource),
        ("text/plain", "  \n<!DOCTYPE html><html><body></body></html>", HtmlSource),
        ("text/markdown", "<html><body></body></html>", HtmlSource),
        ("text/markdown", "# Title", MarkdownSource),
        ("text/plain", "plain words", MarkdownSource),
    ],
)
def test_source_open_picks_reader(content_type: str, text: str, kind: type[Source]) -> None:
    assert type(Source.open(Fetched("x", text, content_type))) is kind


def test_source_title_from_first_h1_else_location() -> None:
    assert Source.open(Fetched("a.md", "Pre.\n\n# 1. Guide\n", "text/markdown")).title == "Guide"
    assert Source.open(Fetched("/docs/notes.md", "## Only h2\n", "text/markdown")).title == "notes"


# Fetcher.read_file


def test_read_file_markdown_and_html(tmp_path: Path) -> None:
    md = tmp_path / "doc.md"
    md.write_text("# Hi\n", encoding="utf-8")
    page = tmp_path / "page.HTML"
    page.write_text("<p>x</p>", encoding="utf-8")
    fetched = Fetcher().read_file(str(md))
    assert fetched.text == "# Hi\n"
    assert fetched.content_type == "text/markdown"
    assert fetched.last_modified is not None and fetched.last_modified.tzinfo is not None
    assert Fetcher().read_file(str(page)).content_type == "text/html"


def test_read_file_missing_raises_fetch_error(tmp_path: Path) -> None:
    with pytest.raises(FetchError):
        Fetcher().read_file(str(tmp_path / "missing.md"))
    with pytest.raises(FetchError):
        Fetcher().fetch(str(tmp_path / "missing.md"))


# Fetcher.fetch_url against a local server


class Server:
    """A local HTTP server that replays scripted responses per path."""

    def __init__(self) -> None:
        """Starts the server on a free port."""
        self.routes: dict[str, list[tuple[int, dict[str, str], bytes]]] = {}
        self.hits: dict[str, int] = {}
        routes, hits = self.routes, self.hits

        class Handler(BaseHTTPRequestHandler):
            """Serves the next scripted response for the path."""

            def do_GET(self) -> None:  # noqa: N802 - http.server API
                """Replies with the scripted status, headers, and body."""
                hits[self.path] = hits.get(self.path, 0) + 1
                script = routes[self.path]
                status, headers, body = script.pop(0) if len(script) > 1 else script[0]
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                if "Content-Length" not in headers and "X-No-Length" not in headers:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                """Keeps test output quiet."""

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path: str) -> str:
        """Returns the full URL for a path."""
        return f"http://127.0.0.1:{self.httpd.server_address[1]}{path}"


@pytest.fixture
def server() -> Iterator[Server]:
    """Runs a local scripted HTTP server for one test."""
    running = Server()
    yield running
    running.httpd.shutdown()
    running.httpd.server_close()


def test_fetch_url_200_with_charset_and_last_modified(server: Server) -> None:
    body = "<h1>Café</h1>".encode("iso-8859-1")
    headers = {
        "Content-Type": "text/html; charset=iso-8859-1",
        "Last-Modified": "Wed, 21 Oct 2026 07:28:00 GMT",
    }
    server.routes["/page"] = [(200, headers, body)]
    fetched = Fetcher(retry_delay=0).fetch(server.url("/page"))
    assert fetched.text == "<h1>Café</h1>"
    assert fetched.content_type == "text/html"
    assert fetched.location == server.url("/page")
    assert fetched.last_modified == dt.datetime(2026, 10, 21, 7, 28, tzinfo=dt.UTC)


def test_fetch_url_without_last_modified(server: Server) -> None:
    server.routes["/md"] = [(200, {"Content-Type": "text/markdown"}, b"# Hi")]
    fetched = Fetcher(retry_delay=0).fetch_url(server.url("/md"))
    assert fetched.text == "# Hi"
    assert fetched.last_modified is None


def test_fetch_url_404_is_not_retried(server: Server) -> None:
    server.routes["/gone"] = [(404, {}, b"nope")]
    with pytest.raises(FetchError, match="404"):
        Fetcher(retries=3, retry_delay=0).fetch_url(server.url("/gone"))
    assert server.hits["/gone"] == 1


def test_fetch_url_retries_500_then_succeeds(server: Server) -> None:
    server.routes["/flaky"] = [(500, {}, b"boom"), (200, {"Content-Type": "text/html"}, b"ok")]
    fetched = Fetcher(retries=3, retry_delay=0).fetch_url(server.url("/flaky"))
    assert fetched.text == "ok"
    assert server.hits["/flaky"] == 2


def test_fetch_url_exhausted_retries_raise(server: Server) -> None:
    server.routes["/down"] = [(503, {}, b"down")]
    with pytest.raises(FetchError, match="503"):
        Fetcher(retries=2, retry_delay=0).fetch_url(server.url("/down"))
    assert server.hits["/down"] == 2


def test_fetch_url_oversized_declared_body(server: Server) -> None:
    server.routes["/big"] = [(200, {"Content-Type": "text/html"}, b"x" * 100)]
    with pytest.raises(FetchError, match="too large"):
        Fetcher(retry_delay=0, max_bytes=10).fetch_url(server.url("/big"))


def test_fetch_url_oversized_undeclared_body(server: Server) -> None:
    server.routes["/stream"] = [
        (200, {"Content-Type": "text/html", "X-No-Length": "1"}, b"y" * 100)
    ]
    with pytest.raises(FetchError, match="too large"):
        Fetcher(retry_delay=0, max_bytes=10).fetch_url(server.url("/stream"))


def test_fetch_url_connection_refused_raises(server: Server) -> None:
    url = server.url("/x")
    server.httpd.shutdown()
    server.httpd.server_close()
    with pytest.raises(FetchError):
        Fetcher(retries=1, retry_delay=0, timeout=2).fetch_url(url)


# Known defects in HTML sectioning


def test_html_keeps_text_in_div() -> None:
    page = "<html><body><h1>T</h1><div>Loose text in a div.</div></body></html>"
    assert "Loose text in a div." in titled(html(page), "T").text


def test_html_prefers_main_even_without_child_elements() -> None:
    page = "<html><body><h1>Chrome</h1><p>noise</p><main>Main text only.</main></body></html>"
    assert "noise" not in " ".join(section.text for section in html(page))


def test_html_single_paragraph_fragment_keeps_text() -> None:
    assert [section.text for section in html("<p>Only paragraph.</p>")] == ["Only paragraph."]
