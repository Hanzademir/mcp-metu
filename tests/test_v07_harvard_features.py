"""Unit tests for v0.7 features: RateLimiter, OpenMETU fielded search & record details, Cherry/Generic config."""

from __future__ import annotations

import time

import httpx

from mcp_metu.cli import _cmd_config
from mcp_metu.http_security import RateLimiter
from mcp_metu.library import MetuLibraryClient


def test_rate_limiter_enforces_minimum_interval():
    rl = RateLimiter(requests_per_second=20.0)  # 0.05s min interval
    t0 = time.monotonic()
    rl.wait()
    rl.wait()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.04


def test_openmetu_fielded_search_and_record_details():
    search_html = """
    <html><body>
      <div><a href="/handle/11511/10001">Neural Networks for Grid Control</a> Yılmaz, A. (2024)</div>
      <div><a href="/handle/11511/10002">Legacy Circuits Study</a> Demir, B. (2018)</div>
    </body></html>
    """
    record_html = """
    <html><head>
      <meta name="citation_title" content="Neural Networks for Grid Control" />
      <meta name="citation_author" content="Yılmaz, Ahmet" />
      <meta name="dc.contributor.advisor" content="Prof. Dr. Enver Ever" />
      <meta name="citation_date" content="2024-06-15" />
      <meta name="dcterms.abstract" content="This thesis explores neural control of power grids." />
      <meta name="dc.subject" content="Neural Networks" />
      <meta name="citation_pdf_url" content="https://open.metu.edu.tr/bitstream/handle/11511/10001/thesis.pdf" />
    </head><body></body></html>
    """

    def handler(req: httpx.Request) -> httpx.Response:
        if "/handle/" in req.url.path:
            return httpx.Response(200, text=record_html)
        return httpx.Response(200, text=search_html)

    client = MetuLibraryClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        res = client.search_openmetu(
            query="neural",
            author="Yılmaz",
            year_from=2020,
            year_to=2025,
            include_citations=True,
        )
        assert res["count"] == 1
        assert res["results"][0]["title"] == "Neural Networks for Grid Control"
        assert "bibtex" in res["results"][0]["citations"]

        rec = client.get_openmetu_record("11511/10001")
        assert rec["title"] == "Neural Networks for Grid Control"
        assert rec["year"] == "2024"
        assert "power grids" in rec["abstract"]
        assert rec["pdf_urls"][0].endswith("thesis.pdf")
        assert "@mastersthesis{" in rec["citations"]["bibtex"]
    finally:
        client.close()


def test_cherry_and_generic_config_output(capsys):
    assert _cmd_config("cherry") == 0
    out_cherry = capsys.readouterr().out
    assert "Cherry Studio" in out_cherry
    assert "metu-mcp" in out_cherry

    assert _cmd_config("generic") == 0
    out_gen = capsys.readouterr().out
    assert "metu-mcp" in out_gen
