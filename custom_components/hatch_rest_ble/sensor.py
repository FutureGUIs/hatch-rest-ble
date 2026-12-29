"""Diagnostic Bluetooth signal strength for troubleshooting range and routing."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components import bluetooth
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HatchRestCoordinator
from .entity import HatchRestEntity

# Reads HA's cached advertisement; no Bluetooth traffic.
SCAN_INTERVAL = timedelta(minutes=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the disabled-by-default signal strength sensor."""
    async_add_entities([HatchRestSignalStrength(entry.runtime_data)])


class HatchRestSignalStrength(HatchRestEntity, SensorEntity):
    """RSSI of the latest advertisement, and which adapter or proxy heard it.

    Updated from advertisements rather than GATT sessions, so it keeps working
    while polls fail - which is when it is most useful.
    """

    _attr_name = "Signal strength"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: HatchRestCoordinator) -> None:
        super().__init__(coordinator, "rssi")
        self._source: str | None = None

    @property
    def available(self) -> bool:
        return self._attr_native_value is not None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        return {"source": self._source}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        address = self.coordinator.address
        self._read_last_advertisement()
        self.async_on_remove(
            bluetooth.async_register_callback(
                self.hass,
                self._async_advertisement,
                bluetooth.BluetoothCallbackMatcher(address=address),
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
        self.async_on_remove(
            bluetooth.async_track_unavailable(
                self.hass, self._async_unavailable, address, connectable=False
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Signal strength comes from advertisements, not device feedback."""

    @property
    def should_poll(self) -> bool:
        """Catch up on advertisements HA did not pass on.

        HA skips callbacks for advertisements identical to the previous one, so
        without this the value could be many minutes old.
        """
        return True

    async def async_update(self) -> None:
        self._read_last_advertisement()

    @callback
    def _read_last_advertisement(self) -> None:
        if info := bluetooth.async_last_service_info(
            self.hass, self.coordinator.address, connectable=False
        ):
            self._update_from(info)

    @callback
    def _update_from(self, info: bluetooth.BluetoothServiceInfoBleak) -> bool:
        if info.rssi == self._attr_native_value and info.source == self._source:
            return False
        self._attr_native_value = info.rssi
        self._source = info.source
        return True

    @callback
    def _async_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        if self._update_from(service_info):
            self.async_write_ha_state()

    @callback
    def _async_unavailable(
        self, _service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        self._attr_native_value = None
        self.async_write_ha_state()
