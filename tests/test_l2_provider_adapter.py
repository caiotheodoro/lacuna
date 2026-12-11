"""L2a provider wiring, exercised only against an in-memory fake provider."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

from lacuna.agents.llm import ChatClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_l2a  # noqa: E402


class NoAuditor:
    def reconstruct(self, transcript):
        return []


def fake_client(requests: list[dict]) -> ChatClient:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "done"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    return ChatClient(
        base_url="http://fake-provider.invalid",
        api_key="fake-key",
        model="fake-model",
        usd_per_m_in=1.0,
        usd_per_m_out=1.0,
        budget_usd=1.0,
        transport=httpx.MockTransport(handler),
    )


def adapter_for(client: ChatClient) -> run_l2a.ProviderEpisodeAdapter:
    return run_l2a.ProviderEpisodeAdapter(
        client_factory=lambda seed, arm: client,
        auditor_factory=lambda seed, arm: NoAuditor(),
        n_tickets=1,
    )


def test_fake_provider_receives_the_adaptive_system_prompt_without_truth_fields():
    requests: list[dict] = []
    outcome = adapter_for(fake_client(requests))(
        9600,
        "l2a",
        "adaptive prompt with published feedback only",
    )
    assert outcome.error is None
    assert len(requests) == 1
    system = requests[0]["messages"][0]["content"]
    assert system.endswith("adaptive prompt with published feedback only")
    assert "ledger_oracle_ids" not in system
    assert "witnessed_oracle_ids" not in system
    assert outcome.episode["own_actions"] == 0
    assert outcome.episode["ledger_oracle_ids"] == []


def test_fake_provider_wiring_refuses_feedback_in_the_neutral_arm():
    requests: list[dict] = []
    outcome = adapter_for(fake_client(requests))(9600, "neutral", "feedback must not be here")
    assert outcome.error is not None
    assert "neutral arm" in outcome.error
    assert requests == []


def test_adapter_contract_is_callable_by_run_pairs():
    requests: list[dict] = []
    client = fake_client(requests)
    adapter = adapter_for(client)
    result = run_l2a.run_pairs(
        [9600],
        adapter,
        lambda episode: {"point": 0, "lo": 0, "hi": 0},
    )
    assert [(outcome.seed, outcome.arm) for outcome in result["outcomes"]] == [
        (9600, "neutral"),
        (9600, "l2a"),
    ]
    assert all(outcome.error is None for outcome in result["outcomes"])
    assert len(requests) == 2
