from graphguard.retrieval.chunk_index import ChunkDocument, retrieve_chunks
from graphguard.retrieval.rank import GraphLink


def test_snapshot_index_is_reused_and_graph_recovers_unmatched_file(tmp_path):
    documents = [
        ChunkDocument(
            "c1",
            "web",
            "web",
            "checkout.ts",
            "e1",
            1,
            3,
            "a" * 64,
            "currency checkout request",
            ("checkout",),
        ),
        ChunkDocument(
            "c2",
            "api",
            "api",
            "server.ts",
            "e2",
            1,
            3,
            "b" * 64,
            "checkout request handler",
            ("handler",),
        ),
        ChunkDocument(
            "c3",
            "pricing",
            "pricing",
            "pricing.py",
            "e3",
            1,
            3,
            "c" * 64,
            "quote amount",
            ("quote",),
        ),
    ]
    links = [
        GraphLink("web", "api", "calls_route", ("call", "mapping", "route")),
        GraphLink("api", "pricing", "calls_route", ("call2", "mapping2", "route2")),
    ]
    first = retrieve_chunks(
        "snapshot", "currency checkout", documents, links, tmp_path, seed_limit=1
    )
    second = retrieve_chunks(
        "snapshot", "currency checkout", documents, links, tmp_path, seed_limit=1
    )
    assert first.cache_status == "built"
    assert second.cache_status == "disk_hit"
    assert any(
        item["file_id"] == "pricing" and "route2" in item["evidence_ids"] for item in second.files
    )
