"""Read the Rest's state or stored programs on demand, and add programs."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HatchRestCoordinator
from .entity import HatchRestEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Keep refresh available even when the last program read failed."""
    async_add_entities(
        [
            HatchRestRefreshState(entry.runtime_data),
            HatchRestRefreshPrograms(entry.runtime_data),
            HatchRestAddProgram(entry.runtime_data),
        ]
    )


class HatchRestRefreshState(HatchRestEntity, ButtonEntity):
    """Read the live light, sound and power now instead of at the next poll."""

    _attr_name = "Refresh state"
    _attr_icon = "mdi:sync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: HatchRestCoordinator) -> None:
        super().__init__(coordinator, "refresh_state")

    @property
    def available(self) -> bool:
        """Stay usable after a failed poll, when it is needed most."""
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_refresh_state()


class HatchRestRefreshPrograms(HatchRestEntity, ButtonEntity):
    """Refresh the same table managed in the original Hatch app."""

    _attr_name = "Refresh programs"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: HatchRestCoordinator) -> None:
        super().__init__(coordinator, "refresh_programs")

    async def async_press(self) -> None:
        await self.coordinator.program_coordinator.async_refresh_programs()


class HatchRestAddProgram(HatchRestEntity, ButtonEntity):
    """Create a program in the first free slot; it appears as a new device."""

    _attr_name = "Add program"
    _attr_icon = "mdi:calendar-plus"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: HatchRestCoordinator) -> None:
        super().__init__(coordinator, "add_program")

    async def async_press(self) -> None:
        await self.coordinator.program_coordinator.async_add_program()
