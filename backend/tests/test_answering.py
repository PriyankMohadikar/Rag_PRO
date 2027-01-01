import json
import uuid

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import ServiceUnavailable
from app.providers.llm.base import ProviderError
from app.providers.llm.openai_compatible import OpenAICompatibleModel
from app.providers.llm.router import ModelRouter, build_routers
from app.services.generation.answer import write_answer
from app.services.generation.rewrite import rewrite
from app.services.retrieval.search import Hit, clear_winner

from .fakes import ScriptedModel


def hit(text: str, heading: str = "Leave") -> Hit:
    return Hit(uuid.uuid4(), uuid.uuid4(), "Handbook", 2, [heading], text, 1, 1, 1)


HITS = [hit("You get 26 days of leave. Unused leave expires in March. Ask your lead first."), hit("Sick leave is paid for six weeks.", "Sick")]


def reply(*items: tuple[str, list]) -> str:
    return json.dumps({"answer": [{"cite": c, "text": t} for t, c in items]})


async def last(router: ModelRouter):
    return [w async for w in write_answer("How much leave?", HITS, router)][-1]


async def written(*replies):
    return await last(ModelRouter([ScriptedModel(*replies)]))


async def test_neighbouring_labels_become_one_exact_quote():
    result = await written(reply(("You get 26 days, which expire in March.", ["A1", "A2"])))
    assert [c.quote for c in result.citations] == ["You get 26 days of leave. Unused leave expires in March."]
    assert result.citations[0].quote in HITS[0].content


async def test_claims_without_real_evidence_are_dropped():
    result = await written(reply(("You get 26 days.", ["A1"]), ("The office has a pool.", []), ("Pets are fine.", ["Z9"])))
    assert [s.text for s in result.segments] == ["You get 26 days."]


async def test_a_number_the_evidence_does_not_state_is_replaced_by_the_source():
    result = await written(reply(("You get 28 days.", ["A1"]), ("Sick pay lasts 6 weeks.", ["B1"])))
    assert [s.text for s in result.segments] == ["You get 26 days of leave.", "Sick pay lasts 6 weeks."]


async def test_a_sentence_that_mixes_two_sources_keeps_both():
    result = await written(reply(("You get 26 days of leave and 6 weeks of sick pay.", ["A1", "B1"])))
    assert [(s.text, s.citation) for s in result.segments] == [
        ("You get 26 days of leave.", 1), ("Sick leave is paid for six weeks.", 2)]


async def test_a_sentence_that_leans_on_the_one_before_is_quoted_with_it():
    trips = [hit("Trips under 500 euros need no approval. Anything above that needs your lead's approval. Book early.", "Approval")]
    router = ModelRouter([ScriptedModel(reply(("Above 500 euros you need approval.", ["A2"])))])
    result = [w async for w in write_answer("Do I need approval?", trips, router)][-1]
    assert [s.text for s in result.segments] == ["Above 500 euros you need approval."]
    assert result.citations[0].quote == "Trips under 500 euros need no approval. Anything above that needs your lead's approval."


async def test_table_rows_are_cited_whole_and_read_with_their_column_names():
    table = [hit("Columns: Battery | Lasts | GWP100\nLithium | 4,000 cycles | 12\nFlow | 15,000 cycles | 9", "Storage")]
    replies = reply(("Flow batteries last 15,000 cycles.", ["A2"]), ("Lithium has a GWP100 of 12.", ["A1"]), ("Lithium lasts 5,000 cycles.", ["A1"]))
    result = [w async for w in write_answer("Which lasts longer?", table, ModelRouter([ScriptedModel(replies)]))][-1]
    assert [c.quote for c in result.citations] == ["Flow | 15,000 cycles | 9", "Lithium | 4,000 cycles | 12"]
    assert [s.text for s in result.segments] == [
        "Flow batteries last 15,000 cycles.", "Lithium has a GWP100 of 12.", "Lithium: Lasts 4,000 cycles; GWP100 12."]


async def test_two_rows_that_are_compared_are_quoted_with_what_lies_between():
    table = [hit("Columns: Battery | Lasts\nLithium | 4,000 cycles\nLead | 500 cycles\nFlow | 15,000 cycles", "Storage")]
    text = "Lithium lasts 4,000 cycles and flow 15,000."
    result = [w async for w in write_answer("Compare them", table, ModelRouter([ScriptedModel(reply((text, ["A1", "A3"])))]))][-1]
    assert [s.text for s in result.segments] == [text]
    assert result.citations[0].quote == "Lithium | 4,000 cycles\nLead | 500 cycles\nFlow | 15,000 cycles"


def scored(*scores: float) -> list[Hit]:
    hits = [hit(f"Rule {i}.") for i in range(len(scores))]
    for h, score in zip(hits, scores):
        h.rerank_score = score
    return hits


def test_only_a_passage_far_ahead_of_the_rest_is_a_clear_winner():
    assert clear_winner(alone := scored(0.95, 0.0)) is alone[0]
    assert clear_winner(scored(0.99, 0.83)) is None, "two similar rules"
    assert clear_winner(scored(0.04, 0.0)) is None and clear_winner([]) is None


async def test_the_same_evidence_is_cited_once():
    result = await written(reply(("26 days.", ["A1"]), ("That is your leave.", ["A1"])))
    assert [s.citation for s in result.segments] == [1, 1] and len(result.citations) == 1


async def test_no_answer_is_an_empty_answer():
    assert (await written('{"answer": []}')).segments == []


async def test_unusable_output_moves_on_to_the_next_model():
    good = ScriptedModel(reply(("26 days.", ["A1"])), name="second")
    router = ModelRouter([ScriptedModel("I think 26?"), ScriptedModel(ProviderError("down")), good])
    assert (await last(router)).segments[0].text == "26 days."


async def test_text_grows_word_by_word_and_never_shows_half_a_number():
    text = 'Sure: ' + reply(("You get 26 days \u2013 \"paid\".", ["A1"]), ("Sick pay lasts 6 weeks.", ["B1"]))
    steps = [w async for w in write_answer("How much leave?", HITS, ModelRouter([ScriptedModel(text)]))]
    first = list(dict.fromkeys(w.segments[0].text for w in steps if w.segments))
    assert first == ["You", "You get", "You get 26", "You get 26 days", "You get 26 days \u2013", 'You get 26 days \u2013 "paid".']
    assert all(s.citation for w in steps for s in w.segments), "evidence is known before the first word"
    assert steps[-1].tokens and len(steps[-1].segments) == 2


async def test_streams_from_an_openai_style_endpoint():
    lines = ['{"choices":[{"delta":{"role":"assistant"}}]}', '{"choices":[{"delta":{"content":"Hel"}}]}',
             '{"choices":[{"delta":{"content":"lo"}}]}', '{"choices":[],"usage":{"total_tokens":42}}', "[DONE]"]
    body = ": ping\n\n" + "".join(f"data: {x}\n\n" for x in lines)
    replies = [httpx.Response(200, text=body), httpx.Response(200, text='data: {"error":{"message":"boom"}}\n\n')]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: replies.pop(0))) as client:
        model = OpenAICompatibleModel("Groq", "https://x/v1", "key", "m", client, 5)
        parts = [p async for p in model.stream([], max_tokens=5)]
        assert parts[:2] == ["Hel", "Hello"] and (parts[2].text, parts[2].tokens) == ("Hello", 42)
        with pytest.raises(ProviderError, match="boom"):
            [p async for p in model.stream([], max_tokens=5)]


async def test_every_model_failing_is_reported():
    with pytest.raises(ServiceUnavailable, match="out of quota"):
        await written(ProviderError("down"))


async def test_a_rate_limited_model_is_left_alone_until_its_time_is_up():
    calls = []

    def answer(request):
        calls.append(request)
        return httpx.Response(429, headers={"retry-after": "60"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        model = OpenAICompatibleModel("Groq", "https://x/v1", "key", "m", client, 5)
        router = ModelRouter([model])
        for _ in range(2):
            with pytest.raises(ServiceUnavailable):
                await router.complete([], str, max_tokens=1)
    assert len(calls) == 1 and not model.available


async def test_follow_ups_are_rewritten_and_complete_questions_cost_nothing():
    model = ScriptedModel("How much notice do I give after probation?")
    router = ModelRouter([model])
    earlier = ["How much notice do I give during probation?"]
    follow_up = await rewrite("What about after probation?", earlier, router)
    assert follow_up.rewritten and follow_up.question.endswith("after probation?") and follow_up.llm_calls == 1
    whole = await rewrite("Which hotel price limit applies in a capital city?", earlier, router)
    assert not whole.rewritten and whole.llm_calls == 0 and len(model.seen) == 1


async def test_a_question_pointing_at_nothing_asks_back():
    assert (await rewrite("Can it be extended?", [], ModelRouter([]))).unclear == "it"
    unsure = ModelRouter([ScriptedModel("UNCLEAR", "UNCLEAR")])
    assert (await rewrite("Can it be extended?", ["Who won?"], unsure)).unclear == "it"
    whole = await rewrite("What does error E4 mean and how do I fix it?", ["Who won?"], unsure)
    assert whole.unclear is None and not whole.rewritten
    new_topic = await rewrite("Introduction of Zerodha", ["Who won?"], ModelRouter([ScriptedModel("UNCLEAR")]))
    assert new_topic.unclear is None and new_topic.question == "Introduction of Zerodha"
    vague = await rewrite("And its revenue?", ["Who founded Acme?"], ModelRouter([ScriptedModel("And what is its revenue?")]))
    assert vague.question == "And its revenue (Who founded Acme)?"


async def test_rewriting_survives_every_model_being_down():
    result = await rewrite("And for interns?", ["What is the notice period?"], ModelRouter([]))
    assert "interns" in result.question and "notice period" in result.question
    short = await rewrite("Where do visitors park?", ["What is the notice period?"], ModelRouter([]))
    assert short.question == "Where do visitors park?" and not short.rewritten


async def test_a_local_model_replaces_every_hosted_one():
    sent = []

    def ollama(request: httpx.Request) -> httpx.Response:
        sent.append((request.url.host, json.loads(request.content)))
        return httpx.Response(500)

    settings = Settings(_env_file=None, database_url="x", groq_api_key="key", gemini_api_key="key", local_llm_model="qwen3:4b")
    async with httpx.AsyncClient(transport=httpx.MockTransport(ollama)) as client:
        answering, rewriting = build_routers(settings, client)
        with pytest.raises(ServiceUnavailable):
            await last(answering)
        with pytest.raises(ServiceUnavailable):
            await rewriting.complete([], str, max_tokens=1)
    assert [(host, body["model"]) for host, body in sent] == [("localhost", "qwen3:4b")] * 2
    assert "response_format" in sent[0][1] and "response_format" not in sent[1][1]


@pytest.mark.parametrize("question, sent", [
    ("What is Climate Science?", "What do the documents say about Climate Science?"),
    ("Explain the climate science,?", "What do the documents say about climate science?"),
    ("What is marine science?", "What is marine science?"),
    ("How much is climate science funded?", "How much is climate science funded?"),
])
async def test_what_is_a_section_about_is_asked_openly(question, sent):
    """Without a definition in the text, the model found nothing for "what is" but answered "explain"."""
    model = ScriptedModel(reply(("The climate depends on the energy budget.", ["A1"])))
    climate = [hit("The climate depends on the energy budget.", "Section 7: Climate Science and Earth Systems")]
    [w async for w in write_answer(question, climate, ModelRouter([model]))]
    assert model.seen[0][-1]["content"].endswith(f"Question: {sent}")
