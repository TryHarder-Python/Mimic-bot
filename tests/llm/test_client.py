from types import SimpleNamespace

import httpx2
import openai
import pytest

from mimicbot.llm.client import LLMClient, LLMError


class FakeCompletions:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.calls = content, error, []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def client_with(completions):
    fake = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return LLMClient("http://x", "key", "model-x", max_tokens=77, temperature=0.5, client=fake)


async def test_complete_returns_text():
    comp = FakeCompletions(content="привіт")
    assert await client_with(comp).complete([{"role": "user", "content": "hi"}]) == "привіт"
    sent = comp.calls[0]
    assert sent["model"] == "model-x" and sent["max_tokens"] == 77 and sent["temperature"] == 0.5


async def test_complete_none_content_is_empty():  # Review Focus #1
    assert await client_with(FakeCompletions(content=None)).complete([]) == ""


async def test_complete_wraps_errors():
    err = openai.APIConnectionError(request=httpx2.Request("POST", "http://x"))
    with pytest.raises(LLMError):
        await client_with(FakeCompletions(error=err)).complete([])


async def test_complete_wraps_timeout():
    with pytest.raises(LLMError):
        await client_with(FakeCompletions(error=TimeoutError())).complete([])


async def test_complete_no_choices_is_empty():
    comp = FakeCompletions()

    async def create(**kwargs):
        return SimpleNamespace(choices=[])

    comp.create = create
    assert await client_with(comp).complete([]) == ""


async def test_reasoning_effort_sent_only_when_set():
    comp = FakeCompletions(content="ok")
    await client_with(comp).complete([])
    assert "reasoning_effort" not in comp.calls[0]
    fake = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    await LLMClient("http://x", "k", "m", reasoning_effort="low", client=fake).complete([])
    assert comp.calls[1]["reasoning_effort"] == "low"
