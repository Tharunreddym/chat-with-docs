import pytest

from app.services.answer import CitationFilter
from app.services.search import fuse, words
from tests.conftest import FakeEmbedder, ask, upload

WARRANTY = b"The warranty lasts two years. Keep the receipt."
RETURNS = b"Refunds are paid within ten working days. Shipping is free over fifty dollars."


def test_searches_several_documents_at_once(client):
    # The first version failed here: it used the word list of one document on the vectors of another.
    upload(client, "warranty.txt", WARRANTY)
    upload(client, "returns.txt", RETURNS)
    assert ask(client, "How long does the warranty last?")["sources"][0]["filename"] == "warranty.txt"
    assert ask(client, "When are refunds paid?")["sources"][0]["filename"] == "returns.txt"


def test_searches_only_the_selected_documents(client):
    first = upload(client, "one.txt", b"The answer is red.")
    upload(client, "two.txt", b"The answer is blue.")
    sources = ask(client, "What is the answer?", document_ids=[first["id"]])["sources"]
    assert [s["filename"] for s in sources] == ["one.txt"]


def test_finds_other_words_with_the_same_meaning(client, use_embedder):
    use_embedder(FakeEmbedder())
    upload(client, "returns.txt", b"A refund takes ten days.")
    upload(client, "bike.txt", b"The battery needs four hours.")
    assert ask(client, "When do I get my cash?")["sources"][0]["filename"] == "returns.txt"


def test_a_question_is_never_query_syntax(client):
    upload(client, "a.txt", b"Cats AND dogs.")
    for question in ['"', "cats OR", "NEAR(cats dogs)", "text:cats*", "' ; DROP TABLE chunks; --", "???", "the of and"]:
        assert ask(client, question)["error"] is None


def test_says_so_when_nothing_matches(client, model_server):
    upload(client, "a.txt", WARRANTY)
    answer = ask(client, "Who won the football game?")
    assert "could not find" in answer["text"]
    assert answer["cited"] == []


def test_without_a_model_the_best_sentences_answer(client):
    upload(client, "a.txt", WARRANTY)
    answer = ask(client, "How long does the warranty last?")
    assert "The warranty lasts two years. [1]" in answer["text"]
    assert answer["cited"] == [1]


def test_the_model_gets_numbered_passages_and_the_rules(smart_client, model_server):
    upload(smart_client, "a.txt", WARRANTY)
    model_server.replies = ["It lasts two years [1]."]
    answer = ask(smart_client, "How long does the warranty last?")
    assert (answer["text"], answer["cited"]) == ("It lasts two years [1].", [1])
    system, question = model_server.requests[0]["messages"]
    assert "Do not guess" in system["content"]
    assert "[1] a.txt, page 1:\nThe warranty lasts two years." in question["content"]
    # Text from documents is never part of the rules.
    assert "warranty" not in system["content"]


def test_the_sentence_is_also_found_when_the_number_follows_the_period(smart_client, model_server):
    upload(smart_client, "a.txt", b"Shops open at nine. The warranty lasts two years. Keep the receipt.")
    model_server.replies = ["Hello there. The warranty lasts two years. [1] Shops are nice."]
    answer = ask(smart_client, "How long does the warranty last?")
    assert answer["quotes"] == {"1": "The warranty lasts two years."}


def test_the_sentence_behind_a_claim_is_found(smart_client, model_server):
    document = upload(smart_client, "a.txt", b"Shops open at nine. The warranty lasts two years. Keep the receipt.")
    model_server.replies = ["Your warranty is valid for two years [1]. Shops are nice."]
    answer = ask(smart_client, "Tell me about the warranty")
    assert answer["quotes"] == {"1": "The warranty lasts two years."}
    params = {"chunk": answer["sources"][0]["chunk_id"], "quote": answer["quotes"]["1"]}
    page = smart_client.get(f"/api/documents/{document['id']}/pages/1", params=params).json()
    assert page["text"][slice(*page["highlight"])] == "The warranty lasts two years."
    params["quote"] = "Something that is not there"
    page = smart_client.get(f"/api/documents/{document['id']}/pages/1", params=params).json()
    assert page["text"][slice(*page["highlight"])] == page["text"]


def test_invented_citations_are_removed(smart_client, model_server):
    upload(smart_client, "a.txt", WARRANTY)
    model_server.replies = ["Two years [1][7], see [9]."]
    answer = ask(smart_client, "How long does the warranty last?")
    assert (answer["text"], answer["cited"]) == ("Two years [1], see .", [1])


def test_follow_up_questions_are_understood(smart_client, model_server):
    upload(smart_client, "a.txt", WARRANTY)
    upload(smart_client, "b.txt", RETURNS)
    model_server.replies = ["How long does the warranty last?", "Two years [1]."]
    answer = ask(smart_client, "Is there a warranty?", "Yes [1].", "And how long does it last?")
    assert answer["question"] == "How long does the warranty last?"
    assert answer["sources"][0]["filename"] == "a.txt"


def test_follow_up_still_works_when_rewriting_fails(smart_client, model_server):
    upload(smart_client, "a.txt", WARRANTY)
    model_server.replies = [500, "Two years [1]."]
    answer = ask(smart_client, "Tell me about the warranty", "It exists [1].", "How long?")
    assert answer["text"] == "Two years [1]."


@pytest.mark.parametrize(("status", "words"), [(429, "busy"), (401, "key or model name"), (503, "Try again")])
def test_model_errors_are_explained_without_details(smart_client, model_server, status, words):
    upload(smart_client, "a.txt", WARRANTY)
    model_server.replies = [status]
    answer = ask(smart_client, "How long does the warranty last?")
    assert words in answer["error"]
    assert "secret" not in answer["error"]


def test_questions_are_limited_and_checked(client, settings):
    good = {"messages": [{"role": "user", "content": "Hello?"}]}
    for bad in [{"messages": []}, {"messages": [{"role": "system", "content": "x"}]}]:
        assert client.post("/api/chat/stream", json=bad).status_code == 422
    last_is_answer = {"messages": [{"role": "assistant", "content": "x"}]}
    assert client.post("/api/chat/stream", json=last_is_answer).status_code == 400
    codes = [client.post("/api/chat/stream", json=good).status_code for _ in range(settings.questions_per_minute + 1)]
    assert (codes[0], codes[-1]) == (200, 429)


@pytest.mark.parametrize("size", [1, 2, 5, 100])
def test_citation_filter_works_for_any_split(size):
    text = "One [1], two [2, 9], list[0], [x] and [12"
    checked = CitationFilter(2)
    out = "".join(checked.feed(text[i : i + size]) for i in range(0, len(text), size)) + checked.finish()
    assert out == "One [1], two [2], list, [x] and [12"
    assert checked.cited == [1, 2]


def test_fusion_trusts_meaning_and_uses_words_to_decide():
    assert fuse([9, 2], [1, 2, 3])[:3] == [1, 2, 3]
    assert fuse([3], [1, 2, 3]) == [1, 3, 2]
    assert fuse([7, 8], []) == [7, 8]


def test_words_skip_filler():
    assert words("What is the Price of it?") == ["price"]


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "version": "2.0.0", "model": None, "embeddings": None}
