# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "beautifulsoup4>=4.14.3",
#     "httpx>=0.28.1",
#     "lxml>=6.0.2",
#     "playwright>=1.58.0",
#     "trafilatura>=2.0.0",
# ]
# ///


import argparse
import asyncio
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import List, Optional

import httpx
import trafilatura
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


# -------------------------
# Config
# -------------------------
@dataclass
class FetchConfig:
    timeout_ms: int = 20000
    block_heavy_resources: bool = True
    wait_until: str = "domcontentloaded"  # "domcontentloaded" or "networkidle"
    extra_settle_ms: int = 500
    user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )


# -------------------------
# One-time Playwright browser install (runs in this interpreter env)
# -------------------------
def install_playwright_browsers() -> None:
    # This is the reliable way under uv --script as well:
    # it runs inside the interpreter that has playwright installed.
    subprocess.check_call([sys.executable, "-m", "playwright", "install"])


# -------------------------
# Fast path (optional)
# -------------------------
def fast_fetch_html(url: str, timeout_s: int = 15) -> str:
    headers = {"User-Agent": "Mozilla/5.0"}
    with httpx.Client(timeout=timeout_s, follow_redirects=True, headers=headers) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.text


# Looking if the page is likely JS-rendered. Will use playwright if so. Otherwise, use fast fetch.
def looks_js_rendered(html: str) -> bool:
    """Heuristics: if it looks like a JS shell, we should use the browser renderer."""
    h = (html or "").lower()
    if "enable javascript" in h or "please enable javascript" in h:
        return True
    if len(h) < 5000:
        return True
    return False


# -------------------------
# Playwright render (async)
# -------------------------
async def render_with_playwright(url: str, cfg: FetchConfig) -> str:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent=cfg.user_agent)
        page = await context.new_page()

        if cfg.block_heavy_resources:
            async def route_handler(route):
                req = route.request
                if req.resource_type in ("image", "media", "font"):
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", route_handler)

        try:
            await page.goto(url, wait_until=cfg.wait_until, timeout=cfg.timeout_ms)
        except PlaywrightTimeoutError:
            # Some pages never fully "settle"; grab what we can.
            pass

        if cfg.extra_settle_ms > 0:
            await page.wait_for_timeout(cfg.extra_settle_ms)

        html = await page.content()
        await browser.close()
        return html


# -------------------------
# Text extraction
# -------------------------
def extract_with_trafilatura(html: str, url: Optional[str] = None) -> str:
    text = trafilatura.extract(
        html,
        url=url,
        include_comments=False,
        include_tables=False,
        include_formatting=False,
    )
    return (text or "").strip()


# Beautiful Soup fallback. This is because trafilatura is "opionated" and will skip over some divergent pages.
def bs_fallback(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")

    # Remove non-content tags
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    # Optional boilerplate reduction
    for tag in soup.find_all(["nav", "footer", "header", "aside"]):
        tag.decompose()

    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_main_text(html: str, url: str, min_chars: int = 300) -> str:
    text = extract_with_trafilatura(html, url=url)
    if len(text) >= min_chars:
        return text
    return bs_fallback(html)


# -------------------------
# Chunking / trimming
# -------------------------
def chunk_text(text: str, max_chars: int = 4000) -> List[str]:
    text = text.strip()
    if not text:
        return []
    return [text[i:i + max_chars] for i in range(0, len(text), max_chars)]


def trim_text(text: str, max_chars: int = 12000) -> str:
    return text[:max_chars].strip()


# -------------------------
# Main pipeline
# -------------------------
async def fetch_text(url: str, force_browser: bool, cfg: FetchConfig) -> str:
    html = ""
    if not force_browser:
        try:
            html = fast_fetch_html(url)
        except Exception:
            html = ""

    use_browser = force_browser or (not html) or looks_js_rendered(html)

    if use_browser:
        html = await render_with_playwright(url, cfg)

    return extract_main_text(html, url=url)



def extract_text_from_url(
    url: str,
    *,
    force_browser: bool = False,
    max_chars: int = 24000,
) -> str:
    cfg = FetchConfig()
    text = asyncio.run(fetch_text(url, force_browser, cfg))
    return trim_text(text, max_chars)

def main():
    parser = argparse.ArgumentParser(
        description="Fetch webpage content and extract main text (JS rendering via Playwright when needed)."
    )
    parser.add_argument("url", nargs="?", help="URL to fetch (not required if using --install-browsers)")
    parser.add_argument("--install-browsers", action="store_true",
                        help="Install Playwright browsers (one-time) and exit")
    parser.add_argument("--force-browser", action="store_true",
                        help="Always use Playwright rendering (skip fast HTTP fetch)")
    parser.add_argument("--wait-until", default="domcontentloaded",
                        choices=["domcontentloaded", "networkidle"],
                        help="Playwright navigation wait strategy")
    parser.add_argument("--no-block", action="store_true",
                        help="Do not block images/fonts/media in Playwright")
    parser.add_argument("--timeout-ms", type=int, default=20000,
                        help="Playwright navigation timeout (ms)")
    parser.add_argument("--settle-ms", type=int, default=500,
                        help="Extra settle wait after navigation (ms)")
    parser.add_argument("--max-chars", type=int, default=12000,
                        help="Trim extracted text to this many chars")
    parser.add_argument("--chunk-chars", type=int, default=0,
                        help="If >0, print chunks of this size instead of one blob")

    args = parser.parse_args()

    # One-time browser install path
    if args.install_browsers:
        install_playwright_browsers()
        print("Playwright browsers installed.")
        return

    if not args.url:
        parser.error("the following arguments are required: url (unless you use --install-browsers)")

    cfg = FetchConfig(
        timeout_ms=args.timeout_ms,
        block_heavy_resources=not args.no_block,
        wait_until=args.wait_until,
        extra_settle_ms=args.settle_ms,
    )

    text = asyncio.run(fetch_text(args.url, args.force_browser, cfg))
    text = trim_text(text, args.max_chars)

    if args.chunk_chars and args.chunk_chars > 0:
        chunks = chunk_text(text, args.chunk_chars)
        for i, ch in enumerate(chunks, start=1):
            print(f"\n--- CHUNK {i}/{len(chunks)} ---\n{ch}")
    else:
        print(text)


if __name__ == "__main__":
    main()
