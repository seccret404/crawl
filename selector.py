from __future__ import annotations

_PRODUCT_PATTERNS = ("/p/", "GoodsDetail", "goods", "product", "detail")

NAV_BLACKLIST = [
    "login", "member", "mypage", "cart", "checkout", "register", 
    "join", "password", "help", "contact", "about", "faq", "order"
]

PRODUCT_SELECTOR = ", ".join(f'a[href*=\"{p}\"]' for p in _PRODUCT_PATTERNS)

_NEXT_LABELS = ["Next", "Berikutnya", "Selanjutnya", "下一頁", "下一页", "›", "»"]
_NEXT_ARIA = ["Next", "Berikutnya", "Selanjutnya", "下一頁", "下一页"]
NEXT_SELECTORS = [
    'a[data-test-id="nextlink"]',
    'a[rel="next"]',
    *[f'{t}[aria-label*="{label}" i]' for t in ("a", "button") for label in _NEXT_ARIA],
    *[f'{t}:has-text("{label}")' for t in ("a", "button") for label in _NEXT_LABELS],
    *[f'{t}[class*="next" i]' for t in ("a", "button")],
]

NAV_SELECTORS = [
    "nav a[href]",
    "header nav a[href]",
    '[role="navigation"] a[href]',
    '[class*="nav" i] a[href]',
    '[class*="menu" i] a[href]',
    "header a[href]",
]

DROPDOWN_TRIGGERS = [
    '[class*="nav" i] > li',
    '[class*="menu" i] > li',
    "nav > ul > li",
    "header ul > li",
]

PRICE_REGEX = r"(?:Rp|IDR|NT\\$|NTD|TWD|\\$)\\s?[0-9.,]+|[0-9]{1,3}(?:[.,][0-9]{3})+"
