import httpx

from app.core.errors import ServiceUnavailable


class JinaReranker:
    """Hosted alternative, for when the in-process model is too slow on a free server."""

    def __init__(self, api_key: str, client: httpx.AsyncClient, model: str = "jina-reranker-v2-base-multilingual"):
        self._api_key = api_key
        self._client = client
        self._model = model

    async def score(self, question: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        try:
            response = await self._client.post(
                "https://api.jina.ai/v1/rerank", timeout=15, headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "query": question, "documents": passages, "return_documents": False})
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ServiceUnavailable("The reranker is busy right now. Try again in a moment.") from error
        scores = [0.0] * len(passages)
        for result in response.json()["results"]:
            scores[result["index"]] = float(result["relevance_score"])
        return scores
