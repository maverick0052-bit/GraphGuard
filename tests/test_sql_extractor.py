from graphguard.extractors.sql import extract_sql


def test_create_and_dml_table_references():
    assert [
        (item.operation, item.schema, item.table)
        for item in extract_sql(
            "CREATE TABLE public.orders (id BIGINT); INSERT INTO public.orders (id) VALUES (1)"
        )
    ] == [
        ("create_table", "public", "orders"),
        ("writes_table", "public", "orders"),
    ]


def test_select_tables():
    assert {
        item.table
        for item in extract_sql("SELECT * FROM orders JOIN customers ON orders.id = customers.id")
    } == {"orders", "customers"}


def test_insert_select_keeps_read_and_write_direction():
    assert [
        (item.operation, item.table)
        for item in extract_sql("INSERT INTO orders (id) SELECT id FROM drafts")
    ] == [
        ("writes_table", "orders"),
        ("reads_table", "drafts"),
    ]
