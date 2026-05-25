from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.naive_rag import stream_answer


router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, description="User question for the Naive RAG pipeline")
    top_k: int = Field(default=4, ge=1, le=10)


@router.post("/chat")
async def chat(request: ChatRequest) -> StreamingResponse:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="query is required")

    async def event_stream():
        async for event in stream_answer(request.query.strip(), top_k=request.top_k):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
