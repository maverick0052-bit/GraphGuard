from pathlib import Path

from graphguard.extractors.python import extract_python
from graphguard.extractors.typescript import extract_typescript
from graphguard.graph.http import HttpCall, HttpRoute, compatible_path, resolve_http


def test_templates_require_service_and_method():
    call = HttpCall("caller", "e1", "http://pricing.local/orders/42", "POST")
    routes = [
        HttpRoute("right", "e2", "pricing", "/orders/{order_id}", "POST"),
        HttpRoute("wrong_service", "e3", "checkout", "/orders/:id", "POST"),
        HttpRoute("wrong_method", "e4", "pricing", "/orders/:id", "GET"),
    ]
    result = resolve_http([call], routes, {"pricing.local": "pricing"})[0]
    assert result.status == "resolved" and result.route == routes[0]
    assert compatible_path("/orders/:id", "/orders/{order_id}")


def test_duplicate_routes_are_ambiguous():
    call = HttpCall("caller", "e1", "http://pricing.local/health", "GET")
    routes = [
        HttpRoute("a", "e2", "pricing", "/health", "GET"),
        HttpRoute("b", "e3", "pricing", "/health", "GET"),
    ]
    assert resolve_http([call], routes, {"pricing.local": "pricing"})[0].status == "ambiguous"


def test_same_path_without_destination_is_unresolved():
    call = HttpCall("caller", "e1", "http://unknown.local/health", "GET")
    route = HttpRoute("a", "e2", "pricing", "/health", "GET")
    assert resolve_http([call], [route], {})[0].status == "unresolved"


def test_fixture_pricing_link_comes_from_source():
    root = Path(__file__).resolve().parents[1] / "fixtures" / "templates"
    caller_file = root / "checkout-api" / "src" / "server.ts"
    route_file = root / "pricing-service" / "app" / "main.py"
    call_nodes = extract_typescript(caller_file.read_text(), str(caller_file)).nodes
    route_nodes = extract_python(route_file.read_text()).nodes
    calls = [
        HttpCall(node.key, "caller-evidence", node.attributes["url"], node.attributes["method"])
        for node in call_nodes
        if node.kind == "http_callsite"
    ]
    routes = [
        HttpRoute(
            node.key,
            "route-evidence",
            "pricing-service",
            node.attributes["path"],
            node.attributes["method"],
        )
        for node in route_nodes
        if node.kind == "route"
    ]
    matches = resolve_http(calls, routes, {"pricing-service.local": "pricing-service"})
    assert any(
        match.status == "resolved" and match.route and match.route.path == "/quote"
        for match in matches
    )
