from graphguard.extractors.python import extract_python
from graphguard.extractors.typescript import extract_typescript
from graphguard.graph.imports import resolve_import_path


def test_python_relative_alias_and_call():
    result = extract_python(
        "from .pricing import quote_amount as price\ndef quote(x):\n    return price(x)\n"
    )
    assert result.imports[0].module == ".pricing"
    assert result.imports[0].imported_name == "quote_amount"
    assert result.imported_calls[0].alias == "price"
    assert resolve_import_path("app/main.py", ".pricing", "python", {"app/pricing.py"}) == (
        "app/pricing.py",
        "resolved",
    )


def test_typescript_named_alias_and_call():
    result = extract_typescript(
        "import { saveOrder as persist } from './store';\nexport function checkout() { return persist(); }",
        "src/server.ts",
    )
    assert result.imports[0].imported_name == "saveOrder"
    assert result.imported_calls[0].alias == "persist"
    assert resolve_import_path("src/server.ts", "./store", "typescript", {"src/store.ts"}) == (
        "src/store.ts",
        "resolved",
    )


def test_import_ambiguity_and_escape():
    assert (
        resolve_import_path(
            "src/main.ts", "./store", "typescript", {"src/store.ts", "src/store/index.ts"}
        )[1]
        == "ambiguous_local_import"
    )
    assert (
        resolve_import_path("src/main.ts", "../../outside", "typescript", {"outside.ts"})[1]
        == "path_escape_or_empty"
    )
