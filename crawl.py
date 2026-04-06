from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from src.api.schemas.base import BaseSuccessDataResponse
from src.api.schemas.crawl import CrawlRequest
from src.api.services.crawl import CrawlService, get_crawl_service

router = APIRouter(prefix="/crawl", tags=["Crawl"])

@router.post("/", response_model=BaseSuccessDataResponse[Dict[str, Any]])
async def crawl_and_extract_url(
    payload: CrawlRequest, # Ini sudah jadi objek Pydantic
    service: CrawlService = Depends(get_crawl_service),
):
    # Langsung kirim objeknya, gak usah model_dump()
    result = await service.crawl(payload) 

    if not result:
        raise HTTPException(status_code=502, detail="Crawl failed")

    return BaseSuccessDataResponse(data={"results": result})