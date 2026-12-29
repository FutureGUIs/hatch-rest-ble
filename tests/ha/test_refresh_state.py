"""The button that reads the Rest's live state without waiting for a poll."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hatch_rest_ble.protocol import HatchRestError

pytestmark = pytest.mark.asyncio

BUTTON = "button.nursery_rest_refresh_state"
LIGHT = "light.nursery_rest_light"


async def _setup(hass, config_entry):
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return config_entry.runtime_data


def _press(hass):
    return hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )


async def test_press_reads_live_state_now(hass, config_entry, mock_client, rest_state):
    await _setup(hass, config_entry)
    assert hass.states.get(LIGHT).state == "on"
    reads = mock_client.async_update.await_count
    programs = mock_client.async_get_programs.await_count
    mock_client.async_update.return_value = replace(rest_state, power=False)
    await _press(hass)
    assert mock_client.async_update.await_count == reads + 1
    assert hass.states.get(LIGHT).state == "off"
    # A read only: no command, and not the ~100-request program table.
    mock_client.async_control.assert_not_awaited()
    assert mock_client.async_get_programs.await_count == programs


async def test_failed_press_reports_why_and_button_stays_usable(
    hass, config_entry, mock_client
):
    await _setup(hass, config_entry)
    mock_client.async_update.side_effect = HatchRestError("out of range")
    with pytest.raises(HomeAssistantError, match="Could not read.*out of range"):
        await _press(hass)
    assert hass.states.get(LIGHT).state == "unavailable"
    assert hass.states.get(BUTTON).state != "unavailable"
    mock_client.async_update.side_effect = None
    await _press(hass)
    assert hass.states.get(LIGHT).state == "on"


async def test_repeated_presses_share_one_read(
    hass, config_entry, mock_client, rest_state
):
    coordinator = await _setup(hass, config_entry)
    reads = mock_client.async_update.await_count
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_update():
        started.set()
        await release.wait()
        return rest_state

    mock_client.async_update.side_effect = slow_update
    presses = [asyncio.create_task(coordinator.async_refresh_state()) for _ in range(4)]
    await asyncio.wait_for(started.wait(), 1)
    # Giving up on one press must not cancel the read the others wait for.
    presses[0].cancel()
    await asyncio.sleep(0)
    release.set()
    results = await asyncio.gather(*presses, return_exceptions=True)
    assert isinstance(results[0], asyncio.CancelledError)
    assert results[1:] == [None, None, None]
    assert mock_client.async_update.await_count == reads + 1


async def test_unload_during_a_press_reports_an_error(hass, config_entry, mock_client):
    coordinator = await _setup(hass, config_entry)
    started = asyncio.Event()

    async def stuck_update():
        started.set()
        await asyncio.Event().wait()

    mock_client.async_update.side_effect = stuck_update
    press = asyncio.create_task(coordinator.async_refresh_state())
    await asyncio.wait_for(started.wait(), 1)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    with pytest.raises(HomeAssistantError, match="unloading"):
        await asyncio.wait_for(press, 1)
