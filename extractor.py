class Extractor:
    async def extract(self, page, url: str) -> dict:
        try:
            title = await page.title()

            text = (await page.inner_text("body"))[:1000]

            return {
                "url": url,
                "title": title,
                "content": text
            }
        except:
            return {"url": url}