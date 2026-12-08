from unittest.mock import Mock, patch

from skillissue95.llm import OpenAICompatibleLLM, format_reply


def test_chat_sends_the_configured_api_key_as_bearer_auth() -> None:
    url = "https://api.groq.com/openai/v1/chat/completions"
    client = OpenAICompatibleLLM(url, "test-model", "test-api-key")
    response = Mock()
    response.json.return_value = {
        "choices": [{"message": {"content": "ready", "tool_calls": []}}],
    }

    with patch("skillissue95.llm.requests.post", return_value=response) as post:
        result = client.chat([])

    assert result == "ready"
    assert post.call_args.args[0] == url
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-api-key"


def test_format_reply_limits_sentences_words_and_characters() -> None:
    reply = format_reply("One two three. Four five six. " + "extra " * 40)
    assert reply == "One two three. Four five six."

    long_reply = format_reply(" ".join(["word"] * 30) + ".")
    assert len(long_reply) <= 160
    assert len(long_reply.split()) <= 25
