"""free.ai refusals tell a signed-in person who ran out of tokens how to get
more, and keep the sign-in path for a signed-out one."""

import json

from free_code.client import api_error_message, classify_refusal


def body(detail, **top):
    out = {"error": detail, "error_id": "abc12345"}
    out.update(top)
    return json.dumps(out)


def test_signed_in_pool_empty_402_offers_more_tokens():
    b = body("No tokens remaining. Buy more at free.ai/pricing/ or wait for tomorrow's free pool.")
    msg = api_error_message("free.ai", 402, b, signed_in=True)
    assert "Your free daily tokens are used up. They refill at 00:00 UTC" in msg
    assert "https://free.ai/pricing/" in msg
    assert "free-code login" not in msg


def test_signed_in_429_pool_empty_is_tokens_not_rate():
    b = body("No tokens remaining. Buy more at free.ai/pricing/")
    assert classify_refusal(429, b, True)["kind"] == "tokens"


def test_server_upgrade_url_is_used():
    detail = {"error": "This chat request needs ~900 tokens.", "code": "insufficient_credits",
              "upgrade_url": "https://free.ai/pricing/?pt=x"}
    r = classify_refusal(402, body(detail), True)
    assert r == {"kind": "tokens", "url": "https://free.ai/pricing/?pt=x"}


def test_reserve_wall_upgrade_url_is_used():
    detail = {"error": "No tokens remaining", "code": "tokens_reserved", "upgrade_url": "",
              "reserve_wall": {"upgrade_url": "https://free.ai/pricing/?pt=reserve_wall"}}
    assert classify_refusal(429, body(detail), True)["url"] == "https://free.ai/pricing/?pt=reserve_wall"


def test_foreign_upgrade_url_is_ignored():
    detail = {"error": "x", "code": "insufficient_credits", "upgrade_url": "https://evil.example/pay"}
    assert classify_refusal(402, body(detail), True)["url"] == "https://free.ai/pricing/"
    detail["upgrade_url"] = "https://free.ai.evil.example/"
    assert classify_refusal(402, body(detail), True)["url"] == "https://free.ai/pricing/"


def test_signed_out_keeps_key_path():
    msg = api_error_message("free.ai", 429, body("Daily limit reached"), signed_in=False)
    assert "anonymous limit" in msg and "free-code login" in msg
    assert "refill" not in msg
    msg = api_error_message("free.ai", 401, body("Authentication required"), signed_in=True)
    assert "free-code login" in msg


def test_requires_signup_is_signin_even_when_keyed():
    detail = {"error": "Create a free account to use this tool.", "requires_signup": True}
    assert classify_refusal(429, body(detail), True)["kind"] == "signin"


def test_plain_rate_limit_is_not_tokens():
    msg = api_error_message("free.ai", 429, body("Rate limit exceeded"), signed_in=True)
    assert "Wait a moment" in msg and "tokens" not in msg.split("\n", 1)[1]


def test_monthly_api_limit():
    b = body("Monthly API limit reached (1,000 requests). Resets on the 1st.")
    msg = api_error_message("free.ai", 429, b, signed_in=True)
    assert "monthly request limit" in msg and "00:00 UTC" not in msg


def test_signed_in_403_is_key_refused():
    msg = api_error_message("free.ai", 403, body("Invalid API key"), signed_in=True)
    assert "did not accept your key" in msg


def test_non_json_body_and_other_provider():
    assert classify_refusal(402, "<html>oops</html>", True)["kind"] == "tokens"
    assert api_error_message("openai", 402, "x", signed_in=True) == "API error 402: x"
