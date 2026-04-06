from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Dict, List, Optional
from urllib.parse import urldefrag, urlparse

from playwright.async_api import Page

from .selector import DROPDOWN_TRIGGERS, NAV_SELECTORS, NEXT_SELECTORS, NAV_BLACKLIST

logger = logging.getLogger(__name__)


def normalize_url(url: str) -> str:
    if not url:
        return ""
    clean = urldefrag(url.strip())[0]
    return clean if not clean.lower().startswith("javascript:") else ""


def is_product_url(url: str) -> bool:
    low = url.lower()
    return any(p in low for p in ("/p/", "goodsdetail", "productdetail", "goods"))


def best_item(a: Optional[Dict[str, Any]], b: Dict[str, Any]) -> Dict[str, Any]:
    if a is None:
        return b
    return b if b.get("_score", 0) > a.get("_score", 0) else a


async def auto_scroll(
    page: Page, steps: int = 18, delay: float = 1.6, stable_rounds: int = 2
) -> None:
    last_h, stable = await page.evaluate("() => document.body.scrollHeight"), 0
    for i in range(steps):
        await page.evaluate("window.scrollBy(0, window.innerHeight)")
        await asyncio.sleep(delay + random.uniform(0.0, 0.5))
        new_h = await page.evaluate("() => document.body.scrollHeight")
        if new_h == last_h:
            stable += 1
            if stable >= stable_rounds:
                logger.info(
                    "Auto-scroll stopped early after %s/%s steps (height stable)",
                    i + 1,
                    steps,
                )
                break
        else:
            stable, last_h = 0, new_h


async def try_next_page(page: Page) -> bool:
    for sel in NEXT_SELECTORS:
        loc = page.locator(sel).first
        try:
            if not await loc.count() or not await loc.is_visible():
                continue
            aria_disabled = (await loc.get_attribute("aria-disabled") or "").lower()
            cls_attr = (await loc.get_attribute("class") or "").lower()
            if (
                aria_disabled == "true"
                or await loc.get_attribute("disabled") is not None
            ):
                continue
            if "disabled" in cls_attr:
                continue
            await loc.scroll_into_view_if_needed()
            await loc.click()
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=15_000)
            except Exception:
                pass
            await page.wait_for_timeout(800)
            return True
        except Exception:
            continue
    return False


async def collect_nav_urls(page: Page, base_url: str) -> List[str]:
    base_domain = urlparse(base_url).netloc
    seen: set[str] = set()

    def is_valid(u: str) -> bool:
        if not u:
            return False
        parsed = urlparse(u)
        return (
            parsed.netloc == base_domain and
            u.lower() not in NAV_BLACKLIST and
            not is_product_url(u)
        )

    async def add_urls(urls: List[str]):
        for h in urls:
            u = normalize_url(h)
            if is_valid(u) and u not in seen:
                seen.add(u)

    for sel in NAV_SELECTORS:
        try:
            urls = await page.eval_on_selector_all(
                sel, "(els) => els.map(el => el.href || '')"
            )
            await add_urls(urls)
        except:
            pass

    for trigger_sel in DROPDOWN_TRIGGERS:
        try:
            items = page.locator(trigger_sel)
            count = await items.count()

            for i in range(min(count, 15)):  
                try:
                    item = items.nth(i)
                    await item.hover(timeout=1500)

                    dropdown_urls = await page.eval_on_selector_all(
                        '[class*="dropdown" i] a[href], '
                        '[class*="submenu" i] a[href], '
                        '[class*="sub-menu" i] a[href], '
                        '[class*="flyout" i] a[href]',
                        "(els) => els.map(el => el.href || '')",
                    )

                    await add_urls(dropdown_urls)

                except:
                    continue
        except:
            continue

    try:
        all_urls = await page.eval_on_selector_all(
            "a[href]", "(els) => els.map(e => e.href)"
        )
        await add_urls(all_urls)
    except:
        pass

    return list(seen)

def clean_surrogates(obj):
    if isinstance(obj, str):
        return obj.encode("utf-8", "replace").decode("utf-8", "replace")

    if isinstance(obj, list):
        return [clean_surrogates(i) for i in obj]

    if isinstance(obj, dict):
        return {clean_surrogates(k): clean_surrogates(v) for k, v in obj.items()}

    if isinstance(obj, tuple):
        return tuple(clean_surrogates(i) for i in obj)

    if isinstance(obj, set):
        return {clean_surrogates(i) for i in obj}

    return obj


def sanitize_for_xcom(obj):
    import json

    cleaned = clean_surrogates(obj)

    try:
        json.dumps(cleaned, ensure_ascii=False)
    except Exception as e:
        logger.warning("Failed to JSON serialize XCom payload; falling back to string: %s", e)
        return str(cleaned)

    return cleaned
