"""The bridge's /model hooks call upstream's current picker and session-persistence APIs."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import gateway.run as gateway_run
from gateway.claude_bridge.slash import finish_claude_bridge_model_switch
from hermes_cli import model_switch_providers
from hermes_cli.providers import CLAUDE_BRIDGE_PROVIDER_ID


@pytest.mark.asyncio
async def test_model_picker_lists_the_bridge_models(monkeypatch):
    seen = {}

    def lookup(**kwargs):
        seen.update(kwargs)
        return [{"slug": CLAUDE_BRIDGE_PROVIDER_ID, "models": ["claude-opus-5"]}]

    monkeypatch.setattr(model_switch_providers, "list_picker_providers", lookup)
    runner = object.__new__(gateway_run.GatewayRunner)
    runner.claude_bridge = SimpleNamespace(enabled=True, config=SimpleNamespace(models=["claude-opus-5"]))
    runner._thread_metadata_for_source = lambda source, anchor=None: {}
    runner._reply_anchor_for_event = lambda event: None
    adapter = MagicMock()
    adapter.send_model_picker = AsyncMock(return_value=SimpleNamespace(success=True))
    on_selected = MagicMock()
    event = SimpleNamespace(source=SimpleNamespace(chat_id="c1"))

    sent = await runner._send_model_picker(
        event, event.source, adapter, "s1",
        {"current_model": "m", "current_provider": "p"}, on_selected,
    )

    assert sent is True
    assert seen["include_claude_bridge"] is True
    assert seen["claude_bridge_models"] == ["claude-opus-5"]


@pytest.mark.asyncio
async def test_bridge_model_switch_persists_through_the_session_store(tmp_path):
    update_model = AsyncMock()
    mixin = SimpleNamespace(
        persistence=SimpleNamespace(aio=SimpleNamespace(sessions=SimpleNamespace(update_model=update_model))),
        async_session_store=SimpleNamespace(
            get_or_create_session=AsyncMock(return_value=SimpleNamespace(session_id="sid", was_auto_reset=False)),
            set_model_override=AsyncMock(),
        ),
        _session_model_overrides={},
        _evict_cached_agent=lambda key: None,
    )
    result = SimpleNamespace(
        new_model="claude-opus-5", target_provider=CLAUDE_BRIDGE_PROVIDER_ID, provider_label="Claude Bridge",
        api_key="", base_url="", api_mode="", warning_message="",
    )

    await finish_claude_bridge_model_switch(
        mixin, result=result, event=None, source=SimpleNamespace(), session_key="s1",
        current_model="old", current_provider="anthropic", current_base_url="", current_api_key="",
        persist_global=False, config_path=tmp_path / "config.yaml",
    )

    update_model.assert_awaited_once_with("sid", "claude-opus-5", provider=CLAUDE_BRIDGE_PROVIDER_ID)
