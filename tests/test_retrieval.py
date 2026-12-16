from graphguard.retrieval.rank import Document, GraphLink, retrieve, tokens


def test_identifier_splitting_preserves_exact():
    assert tokens("amountMinor order_id") == [
        "amountminor",
        "amount",
        "minor",
        "order_id",
        "order",
        "id",
    ]


def test_graph_recovers_file_without_query_word():
    docs = [
        Document("web", "web", "checkout.ts", "submit currency checkout"),
        Document("api", "api", "server.ts", "checkout request"),
        Document("pricing", "pricing", "pricing.py", "quote amount"),
    ]
    links = [
        GraphLink("web", "api", "calls_route", ("e1", "e2", "e3")),
        GraphLink("api", "pricing", "calls_route", ("e4", "e5", "e6")),
    ]
    result = retrieve("add currency support to checkout", docs, links, seed_limit=1)
    assert any(
        item.file_id == "pricing" and any(reason.startswith("graph:") for reason in item.reasons)
        for item in result
    )
    assert next(item for item in result if item.file_id == "pricing").evidence_ids
