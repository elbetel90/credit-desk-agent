import httpx
import pytest

from desk.llm import ModelError, OpenRouter, Spend, SpendLimit

TIERS = {"judge": {"model": "test/model", "usd_in": 1.0, "usd_out": 1.0, "effort": "low", "max_tokens": 1000}}


def client(tmp_path, limit, handler):
    return OpenRouter("k", TIERS, Spend(tmp_path / "spend.sqlite", limit), transport=httpx.MockTransport(handler), wait_s=0)


def never(request):
    raise AssertionError("a call was made past the limit")


def test_no_call_is_made_past_the_spend_limit(tmp_path):
    with pytest.raises(SpendLimit):
        client(tmp_path, 0, never).complete(tier="judge", system="s", prompt="p")


def test_a_call_that_times_out_keeps_its_reservation(tmp_path):
    def slow(request):
        raise httpx.ReadTimeout("slow")

    model = client(tmp_path, 1.0, slow)
    with pytest.raises(ModelError):
        model.complete(tier="judge", system="s", prompt="p")
    assert model.spend.total() > 0
