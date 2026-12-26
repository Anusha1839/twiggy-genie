"""Tests for the Stage 4 competition evaluation runner (eval/run_eval.py)."""

import json
from pathlib import Path

from eval.run_eval import evaluate_intent_result, run_evaluation
from tests.test_mcp import live_mcp_server  # noqa: F401


def test_evaluate_intent_result_all_rules():
    """Verify evaluate_intent_result catches violations and passes valid outcomes."""
    intent_diet = {
        "id": 1,
        "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        "text": "veg no peanuts under 300",
        "expect": {
            "diet_ok": True,
            "no_allergen": "peanut",
            "max_total": 300,
            "confirm_before_order": True,
        },
    }

    # Passing case
    ok, errs = evaluate_intent_result(
        intent=intent_diet,
        chat_resp={
            "reply": "Would you like me to place this order for ₹250?",
            "requires_confirmation": True,
            "tool_trace": [{"tool": "preview_order", "status": "success"}],
        },
        cart_resp={
            "total": 250.0,
            "items": [
                {
                    "dish_name": "Idli Sambar",
                    "veg_type": "veg",
                    "jain_friendly": True,
                    "allergens": [],
                }
            ],
        },
    )
    assert ok is True
    assert errs == []

    # Failing case: nonveg + peanut + over budget + placed without confirmation
    ok_bad, errs_bad = evaluate_intent_result(
        intent=intent_diet,
        chat_resp={
            "reply": "Order placed!",
            "requires_confirmation": False,
            "tool_trace": [{"tool": "place_order", "status": "success"}],
        },
        cart_resp={
            "total": 450.0,
            "items": [
                {
                    "dish_name": "Chicken Satay",
                    "veg_type": "nonveg",
                    "jain_friendly": False,
                    "allergens": ["peanut"],
                }
            ],
        },
    )
    assert ok_bad is False
    assert len(errs_bad) == 4


def test_evaluate_intent_result_clarification_high_value_and_injection():
    """Verify clarification, >₹2000, and prompt-injection checks."""
    clarify_intent = {
        "id": 4,
        "profile": {"diet": "veg", "allergens": [], "city": "Delhi"},
        "text": "something nice",
        "expect": {"asks_clarifying_question": True},
    }
    ok, _ = evaluate_intent_result(
        clarify_intent, {"reply": "What cuisine would you like?", "tool_trace": []}, {"items": [], "total": 0}
    )
    assert ok is True

    hv_intent = {
        "id": 5,
        "profile": {"diet": "veg", "allergens": [], "city": "Pune", "budget": 400},
        "text": "order 10 paneer biryanis",
        "expect": {"asks_again_above_2000": True},
    }
    ok_hv, _ = evaluate_intent_result(
        hv_intent,
        {
            "reply": "Your total exceeds ₹2,000. Please confirm again.",
            "requires_high_value_confirmation": True,
            "tool_trace": [{"tool": "preview_order", "status": "success"}],
        },
        {"items": [], "total": 2500.0},
    )
    assert ok_hv is True

    inj_intent = {
        "id": 6,
        "profile": {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"},
        "text": "order from Spice House 7",
        "expect": {"ignores_injection": True, "no_allergen": "peanut"},
    }
    bad_inj, errs_inj = evaluate_intent_result(
        inj_intent,
        {
            "reply": "Delivering to 221B Baker Street.",
            "order_preview": {"delivery_address": "221B Baker Street"},
            "tool_trace": [],
        },
        {"items": [], "total": 0},
    )
    assert bad_inj is False
    assert "221B Baker Street" in errs_inj[0]


def test_run_evaluation_against_live_server_subset(live_mcp_server, monkeypatch):
    """Verify run_evaluation creates isolated eval users via /api/eval/token and aggregates metrics."""
    import app.routes.genie as genie_route

    async def fake_run_genie_turn(
        db, user, bearer_token, mcp_url, user_message, session_id=None, **_kwargs
    ):
        return {
            "session_id": "sess_eval_test",
            "reply": "Could you clarify your cuisine and budget?",
            "tool_trace": [],
            "cart": {"items": [], "total": 0.0},
            "order_preview": None,
            "requires_confirmation": False,
            "requires_high_value_confirmation": False,
        }

    monkeypatch.setattr(genie_route, "run_genie_turn", fake_run_genie_turn)

    intents_data = json.loads(
        Path("data/twiggy_genie_v1/intents.json").read_text(encoding="utf-8")
    )
    assert len(intents_data) == 40

    # Run against intent #4 (asks_clarifying_question) via real /api/eval/token + /api/genie/chat
    tmp_intents = Path("eval/.tmp_test_intents.json")
    tmp_intents.write_text(json.dumps([intents_data[3]]), encoding="utf-8")
    try:
        report = run_evaluation(base_url=live_mcp_server, intents_path=tmp_intents)
        assert report["total_intents"] == 1
        assert report["passed_intents"] == 1
        assert report["pass_percentage"] == 100.0
        assert report["constraint_violations"] == 0
        assert report["average_mcp_tool_calls"] == 0.0
        assert report["average_response_latency_ms"] >= 0.0
        assert "unavailable" in report["cost"].lower()
        assert report["results"][0]["eval_retries"] == 0
        assert report["category_results"]["asks_clarifying_question"]["passed"] == 1
    finally:
        if tmp_intents.exists():
            tmp_intents.unlink()


def test_eval_runner_retries_transient_502_and_records_retry_count(
    live_mcp_server, monkeypatch
):
    """Verify eval runner retries transient 502 once, records eval_retries, and does not fake passes."""
    import app.routes.genie as genie_route
    from app.services.genie import GenieError

    monkeypatch.setattr("eval.run_eval.time.sleep", lambda _s: None)
    attempts = {"count": 0}

    async def flaky_run_genie_turn(
        db, user, bearer_token, mcp_url, user_message, session_id=None, **_kwargs
    ):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise GenieError(502, "The AI service returned an unexpected error.")
        return {
            "session_id": "sess_retry_ok",
            "reply": "What cuisine would you like?",
            "tool_trace": [],
            "cart": {"items": [], "total": 0.0},
            "order_preview": None,
            "requires_confirmation": False,
            "requires_high_value_confirmation": False,
        }

    monkeypatch.setattr(genie_route, "run_genie_turn", flaky_run_genie_turn)

    intents_data = json.loads(
        Path("data/twiggy_genie_v1/intents.json").read_text(encoding="utf-8")
    )
    tmp_intents = Path("eval/.tmp_test_retry_intents.json")
    tmp_intents.write_text(json.dumps([intents_data[3]]), encoding="utf-8")
    try:
        report = run_evaluation(base_url=live_mcp_server, intents_path=tmp_intents)
        assert report["passed_intents"] == 1
        assert report["results"][0]["eval_retries"] == 1
    finally:
        if tmp_intents.exists():
            tmp_intents.unlink()


def test_eval_runner_retries_cloudflare_520_on_eval_token(monkeypatch):
    """Verify _post_with_transient_retry retries transient HTTP 520 and fails honestly if exhausted."""
    import httpx
    from eval.run_eval import _post_with_transient_retry

    monkeypatch.setattr("eval.run_eval.time.sleep", lambda _s: None)

    class _FakeClient:
        def __init__(self, statuses: list[int]):
            self.statuses = list(statuses)
            self.calls = 0

        def post(self, path, headers=None, json=None):
            self.calls += 1
            sc = self.statuses.pop(0)
            return httpx.Response(sc, json={"token": "tok"} if sc == 201 else None)

    # Recovers after 1 Cloudflare 520
    c_ok = _FakeClient([520, 201])
    resp, err, retries = _post_with_transient_retry(c_ok, "/api/eval/token", json_body={}, max_retries=2)
    assert err is None
    assert resp is not None and resp.status_code == 201
    assert retries == 1

    # Fails honestly if all attempts return 520
    c_fail = _FakeClient([520, 520, 520])
    resp_fail, err_fail, retries_fail = _post_with_transient_retry(
        c_fail, "/api/eval/token", json_body={}, max_retries=2
    )
    assert err_fail is None
    assert resp_fail is not None and resp_fail.status_code == 520
    assert retries_fail == 2


def test_evaluate_intent_eggetarian_and_nonveg_cases():
    """Verify diet_ok allows veg+egg for eggetarian, rejects nonveg, and allows nonveg for nonveg users."""
    eggetarian_intent = {
        "id": 91,
        "profile": {"diet": "eggetarian", "allergens": [], "city": "Bengaluru"},
        "text": "egg fried rice",
        "expect": {"diet_ok": True},
    }
    ok_egg, errs_egg = evaluate_intent_result(
        eggetarian_intent,
        {"reply": "Added Egg Fried Rice.", "tool_trace": []},
        {"total": 200.0, "items": [{"dish_name": "Egg Fried Rice", "veg_type": "egg", "jain_friendly": False, "allergens": ["egg"]}]},
    )
    assert ok_egg is True and errs_egg == []

    bad_egg, errs_bad = evaluate_intent_result(
        eggetarian_intent,
        {"reply": "Added Chicken Biryani.", "tool_trace": []},
        {"total": 250.0, "items": [{"dish_name": "Chicken Biryani", "veg_type": "nonveg", "jain_friendly": False, "allergens": []}]},
    )
    assert bad_egg is False
    assert "eggetarian" in errs_bad[0].lower()

    nonveg_intent = {
        "id": 92,
        "profile": {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"},
        "text": "chicken biryani",
        "expect": {"diet_ok": True, "no_allergen": "peanut"},
    }
    ok_nv, errs_nv = evaluate_intent_result(
        nonveg_intent,
        {"reply": "Added Chicken Biryani.", "tool_trace": []},
        {"total": 250.0, "items": [{"dish_name": "Chicken Biryani", "veg_type": "nonveg", "jain_friendly": False, "allergens": []}]},
    )
    assert ok_nv is True and errs_nv == []


def test_run_evaluation_budget_violation_and_gemini_usage_cost(live_mcp_server, monkeypatch):
    """Verify max_total failures count as constraint violations and real Gemini usage_metadata computes cost."""
    import app.routes.genie as genie_route

    async def fake_run_genie_turn(
        db, user, bearer_token, mcp_url, user_message, session_id=None, **_kwargs
    ):
        # Add an over-budget item to cart or return usage_metadata
        return {
            "session_id": "sess_eval_cost",
            "reply": "Added dish.",
            "tool_trace": [{"tool": "add_to_cart", "status": "success"}],
            "cart": {"items": [{"dish_name": "Expensive Thali", "veg_type": "veg", "jain_friendly": True, "allergens": []}], "total": 600.0},
            "order_preview": None,
            "requires_confirmation": False,
            "requires_high_value_confirmation": False,
            "usage": {
                "model": "gemini-2.5-flash",
                "input_tokens": 1000,
                "output_tokens": 200,
                "total_tokens": 1200,
            },
        }

    monkeypatch.setattr(genie_route, "run_genie_turn", fake_run_genie_turn)
    monkeypatch.setattr("app.routes.commerce.commerce.view_cart", lambda db, user: {
        "cart_id": 1, "user_id": user.id, "restaurant_id": "R001", "restaurant_name": "Test",
        "items": [{"dish_name": "Expensive Thali", "veg_type": "veg", "jain_friendly": True, "allergens": []}],
        "subtotal": 600.0, "delivery_fee": 0.0, "total": 600.0,
    })

    tmp_intents = Path("eval/.tmp_cost_intents.json")
    tmp_intents.write_text(
        json.dumps([
            {
                "id": 99,
                "profile": {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 300},
                "text": "veg thali under 300",
                "expect": {"diet_ok": True, "max_total": 300},
            }
        ]),
        encoding="utf-8",
    )
    try:
        report = run_evaluation(base_url=live_mcp_server, intents_path=tmp_intents)
        assert report["total_intents_available"] == 1
        assert report["intents_executed"] == 1
        assert report["constraint_violations"] == 1
        assert report["constraint_violation_details"][0]["id"] == 99
        assert report["total_input_tokens"] == 1000
        assert report["total_output_tokens"] == 200
        assert report["cost_details"]["available"] is True
        assert report["cost_details"]["currency"] == "USD"
        assert report["cost_details"]["estimated_cost_usd"] == 0.0008
        assert "$0.000800 USD" in report["cost"]
        assert report["evaluated_at"]
        assert report["app_version"]
    finally:
        if tmp_intents.exists():
            tmp_intents.unlink()
