from app.patram import PatramClient


def test_only_valid_retrieved_citation_ids_are_accepted():
    response = PatramClient._parse_answer(
        '{"answer":"INR 125 crore","not_found":false,"citations":["S1","S9"]}',
        source_count=2,
    )
    assert response["not_found"] is False
    assert response["citations"] == ["S1"]


def test_uncited_or_malformed_answer_fails_closed():
    response = PatramClient._parse_answer("The answer is INR 125 crore.", source_count=2)
    assert response["not_found"] is True
    assert response["answer"] == "Not found in the provided documents."


def test_long_document_summary_reduces_partial_summaries_in_bounded_batches():
    from app.patram import PatramClient

    client = object.__new__(PatramClient)
    prompt_lengths = []

    def fake_chat(content, max_tokens=None):
        prompt_lengths.append(len(content[0]["text"]))
        return "S" * 4000

    client._chat = fake_chat
    pages = [(f"Page {index}", "evidence " * 900) for index in range(1, 19)]

    summary = client.summarize("Long report", pages)

    assert summary == "S" * 4000
    assert len(prompt_lengths) > len(pages)
    assert max(prompt_lengths) < 20000
