from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
import langextract as lx
from langextract import exceptions as lx_exceptions
from langextract import factory as lx_factory
from langextract import providers as lx_providers
from playwright.async_api import async_playwright

from config import CONFIG
from src.api.reference.extractions_examples import examples as exp

from .extractor import PROMPT_DESCRIPTION, extract_products, simplify_result
from .selector import PRODUCT_SELECTOR
from .utils import auto_scroll, best_item, collect_nav_urls, normalize_url, sanitize_for_xcom, try_next_page

logger = logging.getLogger(__name__)


class CrawlService:
    def __init__(self):
        lx_providers.load_builtins_once()
        lx_providers.load_plugins_once()
        self.model_id = CONFIG.LANGEXTRACT_MODEL_ID
        self.provider = CONFIG.LANGEXTRACT_PROVIDER
        self.api_key = CONFIG.LANGEXTRACT_API_KEY
        self.base_url = CONFIG.LANGEXTRACT_BASE_URL
        self._lx_config = self._build_lx_config()

    def _build_lx_config(self) -> lx_factory.ModelConfig:
        kwargs = {
            k: v
            for k, v in [("api_key", self.api_key), ("base_url", self.base_url)]
            if v
        }
        return lx_factory.ModelConfig(
            model_id=self.model_id,
            provider=self.provider,
            provider_kwargs=kwargs,
        )

    async def crawl_and_extract(self, url: str, max_pages: int) -> dict[str, Any]:
        raw_items = await self._discover_products(url, max_pages)

        if not raw_items:
            return {"source_url": url, "total_found": 0, "products": []}

        logger.info("Extracting %s products via LLM...", len(raw_items))

        products = await asyncio.gather(
            *[
                asyncio.to_thread(self._extract, item["raw_text"], item["url"])
                for item in raw_items
            ],
            return_exceptions=True
        )

        products = [
            p for p in products
            if p is not None and not isinstance(p, Exception)
        ]

        result = {
            "source_url": url,
            "total_found": len(products),
            "products": products,
        }

        return sanitize_for_xcom(result)  

    def _extract(self, raw_text: str, url: str) -> dict[str, Any]:
        result = self._langextract_sync(raw_text)
        return {"url": url, "raw_text": raw_text, **result}

    def _langextract_sync(self, raw_text: str) -> dict[str, Any]:
        for attempt in range(1, 4):
            try:
                doc = lx.extract(
                    text_or_documents=raw_text,
                    prompt_description=PROMPT_DESCRIPTION,
                    examples=exp or [],
                    config=self._lx_config,
                    show_progress=False,
                )
                return simplify_result(doc.extractions)
            except lx_exceptions.InferenceRuntimeError as e:
                if attempt >= 3:
                    return {"error": str(e)}
                time.sleep(2**attempt)
            except Exception as e:
                logger.error("LangExtract error: %s", e)
                return {}
        return {}

    async def _discover_products(
        self, start_url: str, max_pages: int
    ) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        visited: set[str] = set()
        queue: list[str] = [start_url]
        budget = 0

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                )
                page.set_default_timeout(90_000)
                page.set_default_navigation_timeout(90_000)

                while queue and budget < max_pages:
                    url = normalize_url(queue.pop(0))
                    if not url or url in visited:
                        continue

                    try:
                        for attempt in range(3):
                            try:
                                logger.info(
                                    "Visiting %s (%s/%s) attempt %s/3",
                                    url,
                                    budget + 1,
                                    max_pages,
                                    attempt + 1,
                                )
                                await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
                                break
                            except Exception as e:
                                estr = str(e)
                                if "ERR_NAME_NOT_RESOLVED" in estr and attempt < 2:
                                    logger.warning("DNS Fail on %s. Retry %s/3...", url, attempt + 1)
                                    await asyncio.sleep(5)
                                    continue
                                if "Timeout" in estr and attempt < 2:
                                    logger.warning("Timeout loading %s. Retry %s/3...", url, attempt + 1)
                                    await asyncio.sleep(2)
                                    continue
                                raise e

                        await page.wait_for_timeout(2000)

                        if not visited:
                            nav_links = await collect_nav_urls(page, url)
                            logger.info(
                                "Queued %s fallback category links", len(nav_links)
                            )
                            for nl in nav_links:
                                if nl not in visited and nl not in queue:
                                    queue.append(nl)

                        pages_used, items = await self._crawl_with_pagination(
                            page,
                            url,
                            page_limit=max_pages - budget,
                            global_offset=budget,
                        )
                        budget += pages_used
                        visited.add(url)

                        for item in items:
                            item_url = normalize_url(item.get("url", ""))
                            if item_url:
                                found[item_url] = best_item(
                                    found.get(item_url), {**item, "url": item_url}
                                )

                        if budget < max_pages and queue:
                            logger.info(
                                "Pagination end. Jumping to next category in queue..."
                            )

                    except Exception as e:
                        visited.add(url)
                        logger.error("Skipping %s due to error: %s", url, e)
                
                await browser.close()
        except Exception as e:
            logger.error("Browser fatal error: %s", e)

        return list(found.values())

    async def _crawl_with_pagination(
        self,
        page,
        listing_url: str,
        page_limit: int,
        global_offset: int = 0,
    ) -> tuple[int, list[dict[str, Any]]]:
        items: list[dict[str, Any]] = []
        for i in range(page_limit):
            try:
                await page.wait_for_selector(PRODUCT_SELECTOR, timeout=10_000)
            except Exception:
                pass

            await auto_scroll(page)
            batch = await extract_products(page)
            logger.info(
                "Page %s (global %s) -> %s items on %s",
                i + 1,
                global_offset + i + 1,
                len(batch),
                listing_url,
            )
            items.extend(batch)

            if i >= page_limit - 1 or not await try_next_page(page):
                return i + 1, items
        return page_limit, items


def get_crawl_service() -> CrawlService:
    return CrawlService()
