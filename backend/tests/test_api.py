import asyncio
import json
import re
import uuid

import pytest

from app.providers.llm.router import ModelRouter
from app.services.cache import Entry, same_question
from app.services.retrieval.search import Hit

from .conftest import SAMPLES
from .fakes import ScriptedModel

GARDEN = b"# Garden rules\n\nThe garden gate closes at nine in the evening on every day of the week.\n"


async def upload(api, name="garden.md", data=GARDEN):
    response = await api.post("/documents", files={"file": (name, data)})
    assert response.status_code == 202, response.text
    document = response.json()
    for _ in range(100):
        document = (await api.get(f"/documents/{document['id']}")).json()
        if document["status"] in ("ready", "failed"):
            return document
        await asyncio.sleep(0.05)
    raise AssertionError("still reading")


async def ask(api, question, history=(), **extra):
    response = await api.post("/ask", json={"question": question, "history": list(history), **extra})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[6:]) for line in response.text.split("\n\n") if line]


async def test_library_is_shared_and_its_pdfs_can_be_opened(api):
    documents = (await api.get("/documents")).json()
    assert [d["origin"] for d in documents] == ["library"] * 3 and all(d["pagesRead"] == d["pages"] > 0 for d in documents)
    assert "error" not in documents[0], "empty optional fields are left out"
    source = await api.get(f"/documents/{documents[0]['id']}/source")
    assert source.headers["content-type"] == "application/pdf" and source.content.startswith(b"%PDF-")


async def test_answer_has_exact_quotes_and_a_full_trace(api, models):
    models(answer=['{"answer": [{"cite": ["A1"], "text": "Two months."}]}'])
    events = await ask(api, "How much notice do I give after probation?")
    assert [e["stage"] for e in events if e["type"] == "stage"] == ["rewrite", "cache", "search", "rerank", "answer"]
    answer = events[-1]["answer"]
    [citation] = answer["citations"]
    trace = answer["trace"]
    assert citation["headingPath"][-1] == "4.2 Notice after probation"
    cited = next(c for c in trace["candidates"] if c["citation"] == 1)
    assert cited["rerankRank"] == 1 and citation["quote"] in cited["passage"]["text"]
    assert trace["passagesSearched"] == 32 and trace["llmCalls"] == 1 and len(trace["candidates"]) <= 20
    assert "keywordRank" in trace["candidates"][-1], "a rank that is missing is sent as null"
    assert events[-2]["citation"] == citation


HOTEL = "Do I need approval before I book a hotel?"


def label(messages, words: str) -> str:
    """The label a sentence was given in the text sent to the model."""
    return re.search(rf"\[([A-Z]\d+)\] {words}", messages[-1]["content"])[1]


class HotelOnly(ScriptedModel):
    """Cites the hotel rule and passes over the wider one, as the real model did."""

    async def complete(self, messages, *, max_tokens):
        cite = label(messages, "If nothing suitable")
        self.replies = [json.dumps({"answer": [{"cite": [cite], "text": "Ask your team lead if nothing suitable is under the limit."}]})]
        return await super().complete(messages, max_tokens=max_tokens)


async def test_a_clearly_best_passage_the_model_skipped_is_quoted(api, services):
    services.assistant._answer_router = ModelRouter([HotelOnly("")])
    events = await ask(api, HOTEL)
    answer = events[-1]["answer"]
    assert [c["headingPath"][-1] for c in answer["citations"]] == ["2.1 Hotels", "1.1 Approval"]
    added = answer["segments"][1]
    assert added["text"] == answer["citations"][1]["quote"] and "less than 500 euros" in added["text"] and "Anything above that" in added["text"]
    assert [e["index"] for e in events if e["type"] == "segment"][-1] == 1, "it is streamed like the rest"
    assert answer["trace"]["llmCalls"] == 1


async def test_a_model_that_finds_nothing_still_shows_a_clearly_best_passage(api, models):
    models(answer=['{"answer": []}'])
    events = await ask(api, HOTEL)
    answer = events[-1]["answer"]
    assert "don’t say this outright" in answer["segments"][0]["text"] and answer["segments"][0]["citation"] is None
    assert [c["headingPath"][-1] for c in answer["citations"]] == ["1.1 Approval"]
    assert [e["index"] for e in events if e["type"] == "segment"] == [0, 1]


async def test_finding_nothing_stays_an_honest_answer(api, models):
    models(answer=['{"answer": []}'])
    answer = (await ask(api, "Who is the chief executive?"))[-1]["answer"]
    assert answer["kind"] == "not-found" and not answer["citations"]


async def test_model_failure_reaches_the_visitor_as_a_sentence(api, services):
    services.assistant._answer_router = ModelRouter([])
    events = await ask(api, "Which warranty covers the sensor cable?")
    assert events[-1]["type"] == "error" and "Try again" in events[-1]["detail"]


async def test_uploads_are_private_and_leave_no_trace(api, services, models):
    models(answer=['{"answer": [{"cite": ["A1"], "text": "At nine."}]}'])
    document = await upload(api)
    assert document["status"] == "ready" and document["origin"] == "yours" and document["name"] == "garden"
    question = "When does the garden gate close?"
    assert (await ask(api, question))[-1]["answer"]["citations"][0]["documentId"] == document["id"]
    assert "gate closes" in (await api.get(f"/documents/{document['id']}/source")).json()["pages"][0]

    stranger = {"X-Session-Id": str(uuid.uuid4())}
    for method, path in (("GET", ""), ("GET", "/source"), ("DELETE", "")):
        assert (await api.request(method, f"/documents/{document['id']}{path}", headers=stranger)).status_code == 404
    assert len((await api.get("/documents", headers=stranger)).json()) == 3
    seen = await api.post("/ask", json={"question": question}, headers=stranger)
    assert document["id"] not in seen.text

    assert (await api.delete(f"/documents/{document['id']}")).status_code == 204
    assert (await api.get(f"/documents/{document['id']}")).status_code == 404
    assert await services.pool.fetchval("select count(*) from folio.passages where document_id = $1", uuid.UUID(document["id"])) == 0


async def test_a_page_of_a_pdf_can_be_fetched_without_the_rest(api):
    data = (SAMPLES / "travel-and-expenses.pdf").read_bytes()
    travel = next(d for d in (await api.get("/documents")).json() if d["sizeBytes"] == len(data))
    url = f"/documents/{travel['id']}/source"
    whole = await api.get(url)
    assert whole.content == data and whole.headers["accept-ranges"] == "bytes"
    part = await api.get(url, headers={"Range": "bytes=100-299"})
    assert part.status_code == 206 and part.content == data[100:300]
    assert part.headers["content-range"] == f"bytes 100-299/{len(data)}"
    assert (await api.get(url, headers={"Range": f"bytes={len(data)}-"})).status_code == 416


async def test_no_upload_is_left_waiting_on_the_disk(api, services):
    await upload(api)
    await upload(api, "blank.txt", b"hi")
    await api.post("/documents", files={"file": ("a.exe", b"x")})
    assert not list(services.settings.temp_dir.iterdir())


async def test_the_ui_can_ask_for_the_limits(api):
    config = (await api.get("/config")).json()
    assert config["maxUploadMb"] == 5 and config["answerModel"] == "gpt-oss-120b" and not config["runsLocally"]


async def test_library_documents_cannot_be_deleted(api):
    [first, *_] = (await api.get("/documents")).json()
    assert (await api.delete(f"/documents/{first['id']}")).status_code == 404


async def test_expired_uploads_vanish_with_their_files(api, services):
    document = await upload(api)
    path = await services.pool.fetchval(
        "update folio.documents set expires_at = now() where id = $1 returning storage_path", uuid.UUID(document["id"]))
    assert (await api.get(f"/documents/{document['id']}")).status_code == 404
    assert (services.storage._root / path).exists()
    await services.ingestion.sweep()
    assert not (services.storage._root / path).exists()


async def test_upload_limits(api):
    assert "over 5 MB" in (await api.post("/documents", files={"file": ("a.txt", b"x" * 6_000_000)})).json()["detail"]
    assert (await upload(api, "blank.txt", b"hi"))["error"].startswith("No text found")
    for i in range(5):
        await upload(api, f"{i}.md")
    refused = await api.post("/documents", files={"file": ("six.md", GARDEN)})
    assert refused.status_code == 422 and "Remove one first" in refused.json()["detail"]


async def test_seeding_twice_adds_nothing(services):
    path = SAMPLES / "travel-and-expenses.pdf"
    assert not await services.ingestion.add_to_library("Travel", path)


async def test_a_new_edition_replaces_the_old_one(api, services, tmp_path):
    path = tmp_path / "rules.md"
    ids = []
    for hour in ("nine", "ten"):
        path.write_text(f"# Garden rules\n\nThe garden gate closes at {hour} in the evening on every day of the week.\n")
        assert await services.ingestion.add_to_library("Garden rules", path)
        documents = (await api.get("/documents")).json()
        assert len(documents) == 4, "the three samples and one edition"
        ids += [d["id"] for d in documents if d["name"] == "Garden rules"]
    assert len(set(ids)) == 2
    await services.pool.execute("delete from folio.documents where id = $1", uuid.UUID(ids[1]))


async def test_bad_requests_are_explained(api):
    assert (await api.get("/documents", headers={"X-Session-Id": "me"})).status_code == 422
    long = await api.post("/ask", json={"question": "x" * 501})
    assert long.json()["detail"] == "Questions can be up to 500 characters."
    assert (await api.get("/health")).json() == {"status": "ok"}


ANSWER = '{"answer": [{"cite": ["A1"], "text": "Here."}]}'


def outcome(events):
    return events[-1]["answer"]["trace"]["cache"]["outcome"]


async def test_repeated_questions_cost_nothing_and_other_people_s_wording_stays_private(api, models):
    writer, _ = models(answer=[ANSWER])
    question = "How long does a full battery charge last?"
    assert outcome(await ask(api, question)) == "miss"
    again = (await ask(api, "how long does a full battery charge last"))[-1]["answer"]
    assert again["trace"]["cache"]["outcome"] == "exact" and again["trace"]["cache"]["nearestQuestion"] == question
    assert again["trace"]["llmCalls"] == 0 and again["trace"]["candidates"] and len(writer.seen) == 1
    api.headers["X-Session-Id"] = str(uuid.uuid4())
    stranger = (await ask(api, question))[-1]["answer"]["trace"]["cache"]
    assert stranger["outcome"] == "exact" and "nearestQuestion" not in stranger
    assert outcome(await ask(api, question, skipCache=True)) == "skipped" and len(writer.seen) == 2


async def test_similar_questions_are_reused_only_with_the_same_evidence(api, models, services, monkeypatch):
    models(answer=[ANSWER])
    monkeypatch.setattr(services.assistant._cache, "threshold", 0.6)
    await ask(api, "How much notice do I give during probation?")
    assert outcome(await ask(api, "How much notice must I give during probation please?")) == "similar"
    rejected = (await ask(api, "How much notice do I give after my probation?"))[-1]["answer"]["trace"]["cache"]
    assert rejected["outcome"] == "rejected" and rejected["similarity"] >= 0.6


@pytest.mark.parametrize(("other", "same"), [
    ("What is the fee for a trip over 5 days?", True), ("What is the fee for a trip over five days?", True),
    ("What is the fee for a trip over 6 days?", False), ("What is the fee for a trip under 5 days?", False),
    ("What isn't the fee for a trip over 5 days?", False), ("What is the fee during a trip over 5 days?", False),
])
def test_numbers_and_conditions_make_it_another_question(other, same):
    top = uuid.uuid4()
    entry = Entry(uuid.uuid4(), "What is the fee for a trip over 5 days?", uuid.uuid4(), top, {top}, None, 0.99)
    assert same_question(other, entry, top, {top}) is same
    assert not same_question(other, entry, uuid.uuid4(), {top}), "the best passage must be the same one"


@pytest.mark.parametrize(("first", "second", "same"), [
    ("How much would the bond lose if rates rise by 1%?", "How much would the bond gain if rates fall by 1%?", False),
    ("Do prices increase if rates fall?", "Do prices fall if rates increase?", False),
    ("Which one is faster, A or B?", "Which one is slower, A or B?", False),
    ("Is remote work legal?", "Is remote work illegal?", False),
    ("How much unpaid leave do I get?", "How much paid leave do I get?", False),
    ("How do I turn on two-factor login?", "How do I turn off two-factor login?", False),
    ("What happens to bonds when rates rise?", "What happens to bonds when rates increase?", True),
    ("How much would the bond lose if rates rise by 1%?", "If rates rise by 1%, how much would the bond lose?", True),
    ("How do I turn on two-factor login?", "How do I enable two-factor login?", True),
    ("Am I allowed to work from home?", "Can I work from home?", True),
])
def test_the_opposite_question_is_another_question(first, second, same):
    """They read almost alike to the embedding model, and lead to the same page."""
    top = uuid.uuid4()
    for asked, other in ((first, second), (second, first)):
        assert same_question(other, Entry(uuid.uuid4(), asked, uuid.uuid4(), top, {top}, None, 0.97), top, {top}) is same


async def test_changing_documents_drops_reuse_and_removal_leaves_no_quotes(api, models, services):
    models(answer=[ANSWER])
    question = "What does the calibration sticker show?"
    await ask(api, question)
    document = await upload(api)
    assert outcome(await ask(api, question)) != "exact", "the documents changed"
    assert outcome(await ask(api, question)) == "exact"
    visitor = uuid.UUID(api.headers["X-Session-Id"])
    kept = "select count(*) from folio.answer_cache where session_id = $1"
    assert await services.pool.fetchval(kept, visitor) == 1
    await api.delete(f"/documents/{document['id']}")
    assert await services.pool.fetchval(kept, visitor) == 0
    assert outcome(await ask(api, question)) == "exact", "back to the library alone"


async def test_an_upload_that_lands_mid_question_never_enters_the_shared_cache(api, models, services, monkeypatch):
    models(answer=[ANSWER])
    visitor = uuid.UUID(api.headers["X-Session-Id"])
    before = await services.assistant._cache.corpus(visitor)
    await upload(api)

    async def stale(_):
        return before

    monkeypatch.setattr(services.assistant._cache, "corpus", stale)
    await ask(api, "When does the garden gate close in the evening?")
    assert not await services.pool.fetchval("select count(*) from folio.answer_cache where answer::text like '%garden gate%'")


async def test_uptime_monitors_can_check_the_server(api):
    for method in ("GET", "HEAD"):
        assert (await api.request(method, "/health")).status_code == 200


async def test_question_limit_follows_the_address_and_cannot_be_faked(api, models):
    models(answer=[ANSWER])

    async def status(forwarded):
        response = await api.post("/ask", json={"question": "What does error E7 mean?"}, headers={"X-Forwarded-For": forwarded})
        return response

    for i in range(8):
        assert (await status(f"10.0.0.{i}, 203.0.113.9")).status_code == 200
    refused = await status("10.9.9.9, 203.0.113.9")
    assert refused.status_code == 429 and "Wait a minute" in refused.json()["detail"] and 1 <= int(refused.headers["retry-after"]) <= 60
    assert (await status("203.0.113.10")).status_code == 200


async def test_the_best_passages_bring_their_neighbours_from_the_same_section(services, tmp_path):
    """A long section is cut in pieces, and a piece often makes no sense without the one before."""
    text = [f"Rule {i} of the workshop says that tool number {i} is put back on its own hook before the door is locked." for i in range(1, 25)]
    path = tmp_path / "rules.md"
    path.write_text("# Tools\n\n" + " ".join(text) + "\n\n# Parking\n\nBicycles stand in the yard behind the workshop.\n", "utf-8")
    assert await services.ingestion.add_to_library("Workshop rules", path)
    try:
        rows = await services.pool.fetch(
            """select p.*, d.name from folio.passages p join folio.documents d on d.id = p.document_id
               where d.name = 'Workshop rules' order by position""")
        *tools, parking = [Hit(id=r["id"], document_id=r["document_id"], document_name=r["name"], page=r["page"],
                               heading_path=r["heading_path"], content=r["content"], keyword_rank=1, similarity_rank=1, fused_rank=1) for r in rows]
        assert len(tools) >= 3
        retriever = services.assistant._retriever
        middle = await retriever.context([tools[1], parking])
        assert [h.id for h in middle] == [*(t.id for t in tools[:3]), parking.id], "in reading order, and nothing twice"
        assert [h.id for h in await retriever.context([tools[-1]])] == [t.id for t in tools[-2:]], "another heading stays out"
    finally:
        await services.pool.execute("delete from folio.documents where name = 'Workshop rules'")
