import asyncio
import threading
from pathlib import Path


class FlashRankReranker:
    """A small cross-encoder that runs inside the API process. Loaded on first use."""

    def __init__(self, model: str, cache_dir: Path):
        self._model = model
        self._cache_dir = cache_dir
        self._ranker = None
        self._lock = threading.Lock()

    def _score(self, question: str, passages: list[str]) -> list[float]:
        from flashrank import Ranker, RerankRequest

        # One at a time: parallel runs would multiply memory on a 512 MB server.
        with self._lock:
            if self._ranker is None:
                self._cache_dir.mkdir(parents=True, exist_ok=True)
                self._ranker = Ranker(model_name=self._model, cache_dir=str(self._cache_dir), max_length=256)
                self._ranker.session = _calm_session(self._ranker.session)
            request = RerankRequest(query=question, passages=[{"id": i, "text": p} for i, p in enumerate(passages)])
            scores = [0.0] * len(passages)
            for result in self._ranker.rerank(request):
                scores[result["id"]] = float(result["score"])
            return scores

    async def score(self, question: str, passages: list[str]) -> list[float]:
        return await asyncio.to_thread(self._score, question, passages) if passages else []


def _calm_session(session):
    """The same model on one thread. By default every core gets a thread that spins while it waits for work,
    which took 5 seconds of processor time a question. A free server has a tenth of a processor."""
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return onnxruntime.InferenceSession(session._model_path, options, providers=["CPUExecutionProvider"])
