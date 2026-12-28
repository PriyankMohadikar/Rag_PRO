from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import ClientAddress, Services, Visitor
from app.core.errors import BadRequest
from app.schemas.api import AskRequest

router = APIRouter(tags=["ask"])


@router.post("/ask")
async def ask(body: AskRequest, services: Services, visitor: Visitor, address: ClientAddress) -> StreamingResponse:
    question = " ".join(body.question.split())
    if not question:
        raise BadRequest("Type a question first.")
    await services.limits.spend("ask", address)
    # Only recent questions matter, and the rest of the list is whatever the browser sent.
    history = [q[:600] for q in body.history[-10:]]

    async def events() -> AsyncIterator[str]:
        async for event in services.assistant.ask(question, history, visitor, body.skip_cache):
            yield f"data: {event.model_dump_json()}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
