"""Async Playwright scanner with SSRF protection and structured DOM extraction."""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import socket
import struct
import time
import zlib
from typing import Optional
from urllib.parse import urlsplit

from .axe_findings import RUN_AXE_JS, axe_source
from ..models import CapturedPage, FailedRequest, ViewportName

VIEWPORTS: dict[str, tuple[int, int]] = {"desktop": (1440, 900), "mobile": (390, 844)}
BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "metadata", "instance-data"}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".home.arpa")


class TargetNotAllowed(ValueError):
    """Raised when a URL is malformed or points at a blocked (private/metadata) target."""


class CrawlError(RuntimeError):
    """Raised for user-facing crawl failures (unreachable, timeout, no browser)."""


class BrowserUnavailable(CrawlError):
    pass


# --------------------------------------------------------------------------- SSRF


def _ip_blocked(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv6Address) and ip.sixtofour:
        return _ip_blocked(ip.sixtofour)
    return not ip.is_global or ip.is_multicast


def _literal_ip(host: str) -> Optional[ipaddress._BaseAddress]:
    """Parse plain, decimal, hex and octal IPv4 forms plus IPv6 literals."""
    h = host.strip("[]")
    try:
        return ipaddress.ip_address(h)
    except ValueError:
        pass
    try:  # handles 2130706433, 0x7f000001, 0177.0.0.1, 127.1
        return ipaddress.IPv4Address(socket.inet_aton(h))
    except (OSError, UnicodeError):
        return None


def validate_target_url(url: str, allow_local: bool = False) -> str:
    """Syntactic + literal-IP validation (no DNS). Returns the normalised URL."""
    if not isinstance(url, str) or not url.strip():
        raise TargetNotAllowed("A target URL is required.")
    url = url.strip()
    try:
        parts = urlsplit(url)
        host = parts.hostname
        _ = parts.port
    except ValueError:
        raise TargetNotAllowed("That does not look like a valid URL.")
    if parts.scheme.lower() not in ("http", "https"):
        raise TargetNotAllowed("Only http:// and https:// URLs can be scanned.")
    if not host:
        raise TargetNotAllowed("The URL has no hostname.")
    if parts.username or parts.password:
        raise TargetNotAllowed("URLs containing credentials are not allowed.")
    if allow_local:
        return url
    lowered = host.lower().rstrip(".")
    if lowered in BLOCKED_HOSTS or lowered.endswith(BLOCKED_SUFFIXES):
        raise TargetNotAllowed("Local and internal hostnames are blocked (SSRF protection).")
    ip = _literal_ip(lowered)
    if ip is not None and _ip_blocked(ip):
        raise TargetNotAllowed(
            "Private, loopback, link-local and cloud-metadata addresses are blocked (SSRF protection)."
        )
    return url


async def assert_public_host(url: str, allow_local: bool = False) -> str:
    """validate_target_url + DNS resolution; every resolved address must be public."""
    url = validate_target_url(url, allow_local)
    if allow_local:
        return url
    host = urlsplit(url).hostname or ""
    if _literal_ip(host.lower()) is not None:
        return url
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.run_in_executor(None, socket.getaddrinfo, host, None), timeout=10
        )
    except (socket.gaierror, asyncio.TimeoutError, UnicodeError):
        raise CrawlError(f"Could not resolve host '{host}'. Check the URL and try again.")
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            continue
        if _ip_blocked(ip):
            raise TargetNotAllowed(
                "That hostname resolves to a private or internal address and is blocked (SSRF protection)."
            )
    return url


# ----------------------------------------------------------------- Sample / PNG


def make_png(width: int, height: int, accent: tuple[int, int, int] = (184, 255, 44)) -> str:
    """Tiny dependency-free PNG (dark grid + accent bar) returned as base64."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            if y < 28:
                px = (18, 24, 29)
            elif y < 34 and x < width * 0.45:
                px = accent
            elif x % 40 == 0 or y % 40 == 0:
                px = (30, 40, 48)
            else:
                px = (11, 15, 18)
            rows.extend(px)

    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(rows), 9))
    png += chunk(b"IEND", b"")
    return base64.b64encode(png).decode()


SAMPLE_TEXT = (
    "Acme Cloud — Leverage our robust, synergistic paradigm to ideate and utilize best-in-class workflows. "
    "Sign up now. Create your account: Email, Password, Company, Phone, Promo code. Submit. "
    "Ask our AI assistant anything. Click here to learn more. Error 0x80070057: operation failed. "
    "Pricing | Docs | Blog | Contact"
)


def sample_pages(url: str, viewports: list[ViewportName]) -> list[CapturedPage]:
    """Built-in offline snapshot used when the target cannot be crawled in Demo Mode."""
    pages: list[CapturedPage] = []
    for vp in viewports:
        w, h = VIEWPORTS[vp]
        mobile = vp == "mobile"
        pages.append(
            CapturedPage.model_validate(
                {
                    "viewport": vp,
                    "width": w,
                    "height": h,
                    "url": url,
                    "final_url": url,
                    "title": "Acme Cloud — Sign up",
                    "lang": None,
                    "status": 200,
                    "meta_viewport": None if mobile else "width=device-width, initial-scale=1",
                    "visible_text": SAMPLE_TEXT,
                    "headings": [
                        {"level": 1, "text": "Acme Cloud", "selector": "h1.hero"},
                        {"level": 3, "text": "Why teams choose us", "selector": "section.why > h3"},
                        {"level": 1, "text": "Create your account", "selector": "main > h1"},
                    ],
                    "elements": [
                        {"tag": "input", "selector": "input#email", "label": "", "type": "email", "placeholder": "Email", "required": True, "width": 280, "height": 36},
                        {"tag": "input", "selector": "input#password", "label": "", "type": "password", "placeholder": "Password", "required": True, "width": 280, "height": 36},
                        {"tag": "input", "selector": "input#company", "label": "Company", "type": "text", "width": 280, "height": 36},
                        {"tag": "input", "selector": "input#promo", "label": "Promo code", "type": "text", "width": 280, "height": 36},
                        {"tag": "textarea", "selector": "textarea#notes", "label": "", "placeholder": "Anything else?", "width": 280, "height": 80},
                        {"tag": "input", "selector": "input.chat-input", "label": "", "type": "text", "placeholder": "Ask our AI assistant anything", "width": 240, "height": 32},
                        {"tag": "button", "selector": "form#signup > button", "label": "Submit", "text": "Submit", "width": 90, "height": 36},
                        {"tag": "a", "selector": "a.learn-more", "label": "Click here", "text": "Click here", "href": "#", "width": 70, "height": 16},
                        {"tag": "button", "selector": "button.icon-menu", "label": "", "text": "", "width": 20, "height": 20},
                        {"tag": "div", "selector": "div.cta", "label": "Get started", "text": "Get started", "role": "button", "tabindex": 3, "width": 120, "height": 40},
                    ],
                    "images_missing_alt": [
                        {"selector": "img.hero-image", "src": "/static/hero.png"},
                        {"selector": "img.logo-strip", "src": "/static/logos.svg"},
                    ],
                    "forms": [
                        {"selector": "form#signup", "action": "/signup", "method": "post", "field_count": 6, "novalidate": True, "has_submit": True, "fields": ["email", "password", "company", "promo", "notes"]}
                    ],
                    "console_errors": [
                        "Uncaught TypeError: Cannot read properties of undefined (reading 'map') at /static/app.js:412:17",
                        "Failed to load resource: the server responded with a status of 404 ()",
                    ],
                    "failed_requests": [
                        {"url": "https://cdn.example.test/fonts/inter.woff2", "status": 404},
                        {"url": "https://api.example.test/v1/session", "status": 500},
                    ],
                    "contrast_issues": [
                        {"selector": "p.subtitle", "text": "Trusted by 10,000 teams", "ratio": 2.4, "required": 4.5, "fg": "rgb(170,170,170)", "bg": "rgb(255,255,255)"}
                    ],
                    "horizontal_overflow": mobile,
                    "load_ms": 840,
                    "source": "sample",
                    "screenshot_b64": make_png(w // 4, h // 4, (34, 211, 238) if mobile else (184, 255, 44)),
                }
            )
        )
    return pages


# ----------------------------------------------------------------- Extraction JS

EXTRACT_JS = r"""
() => {
  const clip = (s, n) => { s = (s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  const visible = el => {
    const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const esc = v => (window.CSS && CSS.escape) ? CSS.escape(v) : v.replace(/[^a-zA-Z0-9_-]/g, '\\$&');
  const selector = el => {
    if (el.id) return '#' + esc(el.id);
    const parts = []; let e = el;
    while (e && e.nodeType === 1 && parts.length < 4) {
      let p = e.tagName.toLowerCase();
      if (e.classList && e.classList.length) p += '.' + esc(e.classList[0]);
      const sib = e.parentElement ? Array.from(e.parentElement.children).filter(c => c.tagName === e.tagName) : [];
      if (sib.length > 1) p += ':nth-of-type(' + (sib.indexOf(e) + 1) + ')';
      parts.unshift(p); e = e.parentElement;
      if (e && e.id) { parts.unshift('#' + esc(e.id)); break; }
    }
    return parts.join(' > ');
  };
  const labelOf = el => {
    const al = el.getAttribute('aria-label'); if (al) return clip(al, 80);
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(/\s+/).map(i => { const n = document.getElementById(i); return n ? n.textContent : ''; }).join(' '); if (t.trim()) return clip(t, 80); }
    if (el.labels && el.labels.length) return clip(Array.from(el.labels).map(l => l.textContent).join(' '), 80);
    const cl = el.closest && el.closest('label'); if (cl) return clip(cl.textContent, 80);
    const tag = el.tagName.toLowerCase();
    if (['button', 'a', 'summary'].includes(tag) || el.getAttribute('role') === 'button') {
      const t = clip(el.innerText || el.textContent, 80); if (t) return t;
      const img = el.querySelector('img[alt]'); if (img && img.alt) return clip(img.alt, 80);
    }
    if (tag === 'input' && ['submit', 'button', 'reset'].includes(el.type)) return clip(el.value, 80);
    return el.getAttribute('title') ? clip(el.getAttribute('title'), 80) : '';
  };
  const parseRGB = c => { const m = (c || '').match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = ({ r, g, b }) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = el => { let e = el; while (e) { const c = parseRGB(getComputedStyle(e).backgroundColor); if (c && c.a > 0.5) return c; e = e.parentElement; } return { r: 255, g: 255, b: 255, a: 1 }; };

  const out = {};
  out.title = document.title || '';
  out.lang = document.documentElement.getAttribute('lang');
  const mv = document.querySelector('meta[name=viewport]'); out.meta_viewport = mv ? mv.getAttribute('content') : null;
  out.visible_text = (document.body && document.body.innerText) || '';
  out.horizontal_overflow = document.scrollingElement ? document.scrollingElement.scrollWidth > window.innerWidth + 1 : false;

  out.headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).filter(visible).slice(0, 60)
    .map(h => ({ level: +h.tagName[1], text: clip(h.textContent, 100), selector: selector(h) }));

  const interactive = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=checkbox],[role=tab],[tabindex]';
  out.elements = Array.from(document.querySelectorAll(interactive)).filter(visible).slice(0, 150).map(el => {
    const r = el.getBoundingClientRect(); const aria = {};
    for (const a of el.attributes) if (a.name.startsWith('aria-')) aria[a.name] = clip(a.value, 60);
    const ti = el.getAttribute('tabindex');
    return {
      tag: el.tagName.toLowerCase(), selector: selector(el), label: labelOf(el), text: clip(el.innerText || '', 60),
      role: el.getAttribute('role'), type: el.getAttribute('type'), name: el.getAttribute('name'),
      placeholder: el.getAttribute('placeholder'), autocomplete: el.getAttribute('autocomplete'),
      href: el.tagName === 'A' ? clip(el.getAttribute('href'), 120) : null,
      required: el.required === true || el.getAttribute('aria-required') === 'true', disabled: !!el.disabled,
      tabindex: ti !== null && ti !== '' && !isNaN(+ti) ? +ti : null,
      maxlength: el.maxLength > 0 && el.maxLength < 524288 ? el.maxLength : null,
      pattern: el.getAttribute('pattern'), aria, width: Math.round(r.width), height: Math.round(r.height)
    };
  });

  out.images_missing_alt = Array.from(document.querySelectorAll('img:not([alt])')).filter(visible).slice(0, 30)
    .map(i => ({ selector: selector(i), src: clip(i.getAttribute('src'), 120) }));

  out.forms = Array.from(document.querySelectorAll('form')).slice(0, 15).map(f => ({
    selector: selector(f), action: clip(f.getAttribute('action'), 120), method: (f.getAttribute('method') || 'get').toLowerCase(),
    field_count: f.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea').length,
    novalidate: f.noValidate, has_submit: !!f.querySelector('[type=submit],button:not([type=button])'),
    fields: Array.from(f.querySelectorAll('input,select,textarea')).slice(0, 20).map(i => i.name || i.id || i.type || i.tagName.toLowerCase())
  }));

  const contrast = []; const seen = new Set();
  const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  let n, count = 0;
  while ((n = walker.nextNode()) && count < 400) {
    const t = (n.nodeValue || '').trim(); const el = n.parentElement;
    if (!t || !el || seen.has(el) || !visible(el)) continue;
    seen.add(el); count++;
    const cs = getComputedStyle(el); const fg = parseRGB(cs.color); const bg = bgOf(el);
    if (!fg) continue;
    const mix = fg.a < 1 ? { r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a) } : fg;
    const l1 = lum(mix), l2 = lum(bg); const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    const px = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight, 10) >= 700;
    const required = (px >= 24 || (px >= 18.66 && bold)) ? 3 : 4.5;
    if (ratio < required && contrast.length < 25)
      contrast.push({ selector: selector(el), text: clip(t, 60), ratio: Math.round(ratio * 100) / 100, required, fg: cs.color, bg: `rgb(${bg.r},${bg.g},${bg.b})` });
  }
  out.contrast_issues = contrast;
  return out;
}
"""


# --------------------------------------------------------------------- Crawling


async def _run_axe(page) -> tuple[list[dict], bool]:
    """Inject vendored axe-core over CDP (not subject to the page's CSP) and collect violations. Never raises."""
    try:
        await page.evaluate(axe_source())
        result = await asyncio.wait_for(page.evaluate(RUN_AXE_JS), timeout=20)
        return (result if isinstance(result, list) else []), True
    except Exception:  # noqa: BLE001 - axe is an enhancement; the crawl must still succeed
        return [], False


def _truncate(text: str, limit: int = 6000) -> str:
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sp = cut.rfind(" ")
    if sp > limit * 0.8:
        cut = cut[:sp]
    return cut.rstrip() + " …[truncated]"


async def crawl_target(
    url: str,
    viewports: list[ViewportName],
    *,
    timeout_sec: int = 45,
    allow_local: bool = False,
) -> list[CapturedPage]:
    """Scan `url` at each viewport with Playwright. Raises CrawlError / TargetNotAllowed."""
    url = await assert_public_host(url, allow_local)
    try:
        from playwright.async_api import Error as PWError
        from playwright.async_api import TimeoutError as PWTimeout
        from playwright.async_api import async_playwright
    except ImportError as exc:  # pragma: no cover
        raise BrowserUnavailable("Playwright is not installed. Run: pip install playwright && playwright install chromium") from exc

    host_cache: dict[str, bool] = {}

    async def host_ok(req_url: str) -> bool:
        if req_url.startswith(("data:", "blob:", "about:")):
            return True
        try:
            host = urlsplit(req_url).hostname or ""
        except ValueError:
            return False
        if host in host_cache:
            return host_cache[host]
        try:
            await assert_public_host(req_url, allow_local)
            ok = True
        except (TargetNotAllowed, CrawlError):
            ok = False
        host_cache[host] = ok
        return ok

    async with async_playwright() as pw:
        browser = None
        launch_err: Optional[Exception] = None
        for extra in ({}, {"channel": "chromium"}):  # 2nd try: full Chromium in new-headless mode
            try:
                browser = await pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"], **extra)
                break
            except PWError as exc:
                launch_err = exc
        if browser is None:
            raise BrowserUnavailable(
                "Chromium could not be started. Run `playwright install chromium` (and `playwright install-deps` on Linux)."
            ) from launch_err

        async def scan_one(vp: ViewportName) -> CapturedPage:
            w, h = VIEWPORTS[vp]
            ctx = await browser.new_context(
                viewport={"width": w, "height": h},
                is_mobile=vp == "mobile",
                has_touch=vp == "mobile",
                device_scale_factor=1,
                service_workers="block",
                accept_downloads=False,
                user_agent=(
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1 PhantomQA/1.0"
                    if vp == "mobile"
                    else "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 PhantomQA/1.0"
                ),
            )
            try:
                page = await ctx.new_page()
                console_errors: list[str] = []
                failed: list[FailedRequest] = []

                async def route_handler(route):  # SSRF guard for every sub-request & redirect
                    if await host_ok(route.request.url):
                        await route.continue_()
                    else:
                        await route.abort("blockedbyclient")

                await page.route("**/*", route_handler)
                page.on("console", lambda m: console_errors.append(m.text[:300]) if m.type == "error" and len(console_errors) < 20 else None)
                page.on("pageerror", lambda e: console_errors.append(("Uncaught " + str(e))[:300]) if len(console_errors) < 20 else None)
                page.on(
                    "response",
                    lambda r: failed.append(FailedRequest(url=r.url[:200], status=r.status))
                    if r.status >= 400 and len(failed) < 30
                    else None,
                )
                t0 = time.perf_counter()
                try:
                    resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_sec * 1000)
                except PWTimeout:
                    raise CrawlError(f"The page did not load within {timeout_sec}s.")
                except PWError as exc:
                    msg = str(exc)
                    if "blockedbyclient" in msg.lower():
                        raise TargetNotAllowed("The page redirected to a blocked internal address.")
                    if "ERR_NAME_NOT_RESOLVED" in msg:
                        raise CrawlError("The site's hostname could not be resolved.")
                    if "ERR_CONNECTION_REFUSED" in msg:
                        raise CrawlError("The site refused the connection.")
                    if "ERR_CERT" in msg or "SSL" in msg:
                        raise CrawlError("The site has an invalid TLS certificate.")
                    raise CrawlError("The site could not be reached.")
                try:
                    await page.wait_for_load_state("networkidle", timeout=6000)
                except PWTimeout:
                    pass
                load_ms = int((time.perf_counter() - t0) * 1000)
                data = await page.evaluate(EXTRACT_JS)
                axe_violations, axe_ran = await _run_axe(page)
                data["axe_violations"], data["axe_ran"] = axe_violations, axe_ran
                shot = await page.screenshot(type="png", full_page=False)
                data["visible_text"] = _truncate(data.get("visible_text", ""))
                return CapturedPage.model_validate(
                    {
                        **data,
                        "viewport": vp,
                        "width": w,
                        "height": h,
                        "url": url,
                        "final_url": page.url,
                        "status": resp.status if resp else None,
                        "console_errors": console_errors,
                        "failed_requests": [f.model_dump() for f in failed],
                        "load_ms": load_ms,
                        "source": "playwright",
                        "screenshot_b64": base64.b64encode(shot).decode(),
                    }
                )
            finally:
                await ctx.close()

        try:
            results = await asyncio.gather(*(scan_one(v) for v in viewports), return_exceptions=True)
        finally:
            await browser.close()

    pages = [r for r in results if isinstance(r, CapturedPage)]
    if not pages:
        for r in results:
            if isinstance(r, (CrawlError, TargetNotAllowed)):
                raise r
        raise CrawlError("The site could not be scanned.")
    return pages
