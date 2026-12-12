-- H5: Anthropic web search 10 USD / 1000 luot (https://platform.claude.com/docs/en/about-claude/pricing).
-- Khong tinh vao credit nguoi dung (credit chi theo token), chi ghi vao usage_logs.cost_upstream.
INSERT INTO model_pricing (provider, model, unit_type, price_usd_per_unit, credit_markup_multiplier, effective_from)
VALUES ('anthropic', 'claude-haiku', 'web_search_call', 0.01, 1.5, now());
