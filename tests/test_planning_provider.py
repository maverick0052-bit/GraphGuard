from __future__ import annotations

import json

import httpx
import pytest
from graphguard.planning.providers import OllamaPlanner, ProviderOutputError
from graphguard.planning.schemas import CompactPlan


def test_ollama_adapter_sends_bounded_structured_request_and_records_actual_usage():
    observed = {}

    def respond(request: httpx.Request) -> httpx.Response:
        observed.update(json.loads(request.content))
        return httpx.Response(200, json={
            "response": CompactPlan(
                summary="Needs review", facts=[], changes=[], verification=[], risks=[], unknowns=[],
            ).model_dump_json(),
            "prompt_eval_count": 137, "eval_count": 24,
        })

    planner = OllamaPlanner("local-test", transport=httpx.MockTransport(respond))
    result = planner.generate("bounded prompt")
    assert observed["prompt"] == "bounded prompt"
    assert observed["stream"] is False
    assert observed["format"] == "json"
    assert observed["options"]["num_predict"] == 1200
    assert result.usage["input_tokens"] == 137
    assert result.usage["output_tokens"] == 24
    assert result.usage["total_tokens"] == 161


def test_ollama_adapter_rejects_remote_endpoint_and_invalid_output():
    with pytest.raises(ValueError, match="loopback"):
        OllamaPlanner("model", base_url="https://example.com")
    planner = OllamaPlanner(
        "model", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"response": '{"facts":[]}'})
        ),
    )
    with pytest.raises(ProviderOutputError):
        planner.generate("prompt")


def test_ollama_adapter_preserves_usage_on_malformed_output():
    planner = OllamaPlanner("model", transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={"response": "{}", "prompt_eval_count": 47, "eval_count": 3})
    ))
    with pytest.raises(ProviderOutputError) as error:
        planner.generate("prompt")
    assert error.value.raw_output == "{}"
    assert error.value.usage["total_tokens"] == 50
