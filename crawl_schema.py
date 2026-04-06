from pydantic import BaseModel
from typing import Optional, List

class CrawlRequest(BaseModel):
    start_url: str
    max_depth: Optional[int] = 3
    max_pages: Optional[int] = 50
    allowed_patterns: Optional[List[str]] = []
    blocked_patterns: Optional[List[str]] = []
    concurrency: Optional[int] = 3


class CrawlResult(BaseModel):
    content: str
