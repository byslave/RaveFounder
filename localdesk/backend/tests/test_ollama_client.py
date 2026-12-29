from app.ollama_client import build_chat_payload, strip_thinking


def test_chat_payload_disables_thinking_and_sets_context_window():
    payload = build_chat_payload(
        messages=[{"role": "user", "content": "Merhaba"}],
        model="qwen3:4b",
        num_ctx=4096,
    )
    assert payload["model"] == "qwen3:4b"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"]["num_ctx"] == 4096


def test_strip_thinking_returns_only_final_answer():
    raw = "internal reasoning</think>\n\nMerhaba, size nasıl yardımcı olabilirim?"
    assert strip_thinking(raw) == "Merhaba, size nasıl yardımcı olabilirim?"
