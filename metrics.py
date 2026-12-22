import math
from typing import Any

from prometheus_client import CollectorRegistry, Gauge

from smartthings import SmartThingsAttribute, SmartThingsDevice, SmartThingsDeviceStatus


BURNER_COMPONENTS = tuple(f"burner-{number:02d}" for number in range(1, 7))
COOKTOP_COMPONENTS = ("main", "hood", *BURNER_COMPONENTS)
COUNTDOWN_UNIT_SECONDS = {
    "s": 1,
    "sec": 1,
    "second": 1,
    "seconds": 1,
    "min": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hr": 3600,
    "hour": 3600,
    "hours": 3600,
}


class ExporterMetrics:
    def __init__(
        self,
        registry: CollectorRegistry | None = None,
    ) -> None:
        self.registry = registry or CollectorRegistry()
        self.api_up = Gauge(
            "smarthome_smartthings_api_up",
            "Whether the latest SmartThings device discovery succeeded.",
            registry=self.registry,
        )
        self.last_success = Gauge(
            "smarthome_exporter_last_success_timestamp_seconds",
            "Unix timestamp of the last successful SmartThings device discovery.",
            registry=self.registry,
        )
        self.devices_discovered = Gauge(
            "smarthome_smartthings_devices_discovered",
            "Number of devices returned by the latest SmartThings discovery.",
            registry=self.registry,
        )
        self.device_info = Gauge(
            "smarthome_smartthings_device_info",
            "Inventory information for a device registered in SmartThings.",
            [
                "device_id",
                "label",
                "name",
                "manufacturer",
                "model",
                "manufacturer_code",
                "device_type_id",
                "device_type_name",
                "integration_type",
                "network_type",
            ],
            registry=self.registry,
        )
        self.device_health = Gauge(
            "smarthome_smartthings_device_health",
            "One-hot SmartThings device health state.",
            ["device_id", "state"],
            registry=self.registry,
        )
        self.device_status_api_up = Gauge(
            "smarthome_smartthings_device_status_api_up",
            "Whether the latest status request for a device succeeded.",
            ["device_id"],
            registry=self.registry,
        )
        self.device_status_last_success = Gauge(
            "smarthome_smartthings_device_status_last_success_timestamp_seconds",
            "Unix timestamp of the last successful status request for a device.",
            ["device_id"],
            registry=self.registry,
        )
        self.cooktop_component_enabled = Gauge(
            "smarthome_smartthings_cooktop_component_enabled",
            "Whether a cooktop component is enabled according to SmartThings.",
            ["device_id", "component"],
            registry=self.registry,
        )
        self.cooktop_operating_state = Gauge(
            "smarthome_smartthings_cooktop_operating_state",
            "One-hot current cooktop operating state.",
            ["device_id", "state"],
            registry=self.registry,
        )
        self.cooktop_operating_state_supported = Gauge(
            "smarthome_smartthings_cooktop_operating_state_supported",
            "One-hot cooktop operating state supported by the device.",
            ["device_id", "state"],
            registry=self.registry,
        )
        self.component_switch_on = Gauge(
            "smarthome_smartthings_component_switch_on",
            "Whether a SmartThings component switch is on.",
            ["device_id", "component"],
            registry=self.registry,
        )
        self.burner_heating_level = Gauge(
            "smarthome_smartthings_burner_heating_level",
            "Current burner heating level; this is not power in watts.",
            ["device_id", "component"],
            registry=self.registry,
        )
        self.burner_heating_level_limit = Gauge(
            "smarthome_smartthings_burner_heating_level_limit",
            "Minimum or maximum supported manual heating level.",
            ["device_id", "component", "bound"],
            registry=self.registry,
        )
        self.burner_heating_mode = Gauge(
            "smarthome_smartthings_burner_heating_mode",
            "One-hot current burner heating mode.",
            ["device_id", "component", "mode"],
            registry=self.registry,
        )
        self.burner_heating_mode_supported = Gauge(
            "smarthome_smartthings_burner_heating_mode_supported",
            "One-hot burner heating mode supported by the device.",
            ["device_id", "component", "mode"],
            registry=self.registry,
        )
        self.burner_residual_heat_state = Gauge(
            "smarthome_smartthings_burner_residual_heat_state",
            "One-hot burner residual heat state.",
            ["device_id", "component", "state"],
            registry=self.registry,
        )
        self.component_countdown_seconds = Gauge(
            "smarthome_smartthings_component_countdown_seconds",
            "Current or starting component countdown in seconds.",
            ["device_id", "component", "kind"],
            registry=self.registry,
        )
        self.component_countdown_state = Gauge(
            "smarthome_smartthings_component_countdown_state",
            "One-hot component countdown status.",
            ["device_id", "component", "state"],
            registry=self.registry,
        )
        self.hood_connection_state = Gauge(
            "smarthome_smartthings_hood_connection_state",
            "One-hot current hood connection state.",
            ["device_id", "state"],
            registry=self.registry,
        )
        self.hood_fan_speed = Gauge(
            "smarthome_smartthings_hood_fan_speed",
            "Current hood fan speed level.",
            ["device_id"],
            registry=self.registry,
        )
        self.hood_fan_speed_limit = Gauge(
            "smarthome_smartthings_hood_fan_speed_limit",
            "Minimum or maximum settable hood fan speed.",
            ["device_id", "bound"],
            registry=self.registry,
        )
        self.hood_fan_speed_supported = Gauge(
            "smarthome_smartthings_hood_fan_speed_supported",
            "One-hot hood fan speed supported by the device.",
            ["device_id", "speed"],
            registry=self.registry,
        )
        self.hood_lamp_brightness_state = Gauge(
            "smarthome_smartthings_hood_lamp_brightness_state",
            "One-hot current hood lamp brightness state.",
            ["device_id", "state"],
            registry=self.registry,
        )
        self.hood_lamp_brightness_supported = Gauge(
            "smarthome_smartthings_hood_lamp_brightness_supported",
            "One-hot hood lamp brightness supported by the device.",
            ["device_id", "brightness"],
            registry=self.registry,
        )
        self.cooktop_lock_state = Gauge(
            "smarthome_smartthings_cooktop_lock_state",
            "One-hot current cooktop lock state.",
            ["device_id", "state"],
            registry=self.registry,
        )

        self._known_status_device_ids: set[str] = set()
        self._device_status_series: dict[
            str, dict[tuple[int, tuple[str, ...]], tuple[Gauge, tuple[str, ...]]]
        ] = {}

        self.api_up.set(0)
        self.last_success.set(0)
        self.devices_discovered.set(0)

    def record_success(
        self,
        devices: tuple[SmartThingsDevice, ...],
        timestamp: float,
    ) -> None:
        self._clear_device_metrics()
        current_device_ids = {device.device_id for device in devices}
        for removed_device_id in self._known_status_device_ids - current_device_ids:
            self._remove_device_status(removed_device_id)
        for device_id in current_device_ids:
            self.device_status_api_up.labels(device_id).set(0)
            if device_id not in self._known_status_device_ids:
                self.device_status_last_success.labels(device_id).set(0)
        self._known_status_device_ids = current_device_ids

        self.api_up.set(1)
        self.last_success.set(timestamp)
        self.devices_discovered.set(len(devices))

        for device in devices:
            self.device_info.labels(
                device.device_id,
                device.label,
                device.name,
                device.manufacturer,
                device.model,
                device.manufacturer_code,
                device.device_type_id,
                device.device_type_name,
                device.integration_type,
                device.network_type,
            ).set(1)
            self.device_health.labels(
                device.device_id,
                device.health_state,
            ).set(1)

    def record_device_status(
        self,
        device_id: str,
        status: SmartThingsDeviceStatus,
        timestamp: float,
    ) -> None:
        self._clear_device_status_series(device_id)
        self.device_status_api_up.labels(device_id).set(1)
        self.device_status_last_success.labels(device_id).set(timestamp)

        main_capabilities = status.components.get("main", {})
        if "custom.cooktopOperatingState" not in main_capabilities:
            return

        disabled = self._attribute(
            device_id,
            status,
            "main",
            "custom.disabledComponents",
            "disabledComponents",
        )
        if disabled is not None and isinstance(disabled.value, list):
            disabled_components = {
                component
                for component in disabled.value
                if isinstance(component, str)
            }
            for component in COOKTOP_COMPONENTS:
                self._set_status_metric(
                    self.cooktop_component_enabled,
                    device_id,
                    (component,),
                    float(component not in disabled_components),
                )

        self._record_state(
            self.cooktop_operating_state,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "main",
                "custom.cooktopOperatingState",
                "cooktopOperatingState",
            ),
        )
        self._record_supported_values(
            self.cooktop_operating_state_supported,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "main",
                "custom.cooktopOperatingState",
                "supportedCooktopOperatingState",
            ),
        )
        self._record_switch(device_id, status, "main")
        self._record_state(
            self.cooktop_lock_state,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "main",
                "samsungce.kidsLockControl",
                "lockState",
            ),
        )

        for component in BURNER_COMPONENTS:
            capability = "samsungce.cooktopHeatingPower"
            self._record_number(
                self.burner_heating_level,
                device_id,
                (component,),
                self._attribute(device_id, status, component, capability, "manualLevel"),
            )
            for bound, attribute_name in (
                ("min", "manualLevelMin"),
                ("max", "manualLevelMax"),
            ):
                self._record_number(
                    self.burner_heating_level_limit,
                    device_id,
                    (component, bound),
                    self._attribute(
                        device_id, status, component, capability, attribute_name
                    ),
                )
            self._record_state(
                self.burner_heating_mode,
                device_id,
                (component,),
                self._attribute(
                    device_id, status, component, capability, "heatingMode"
                ),
            )
            self._record_supported_values(
                self.burner_heating_mode_supported,
                device_id,
                (component,),
                self._attribute(
                    device_id, status, component, capability, "supportedHeatingModes"
                ),
            )
            self._record_state(
                self.burner_residual_heat_state,
                device_id,
                (component,),
                self._attribute(
                    device_id,
                    status,
                    component,
                    "samsungce.surfaceResidualHeat",
                    "surfaceResidualHeat",
                ),
            )
            self._record_countdown(device_id, status, component)

        self._record_switch(device_id, status, "hood")
        self._record_state(
            self.hood_connection_state,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "hood",
                "samsungce.connectionState",
                "connectionState",
            ),
        )
        self._record_number(
            self.hood_fan_speed,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "hood",
                "samsungce.hoodFanSpeed",
                "hoodFanSpeed",
            ),
        )
        for bound, attribute_name in (
            ("min", "settableMinFanSpeed"),
            ("max", "settableMaxFanSpeed"),
        ):
            self._record_number(
                self.hood_fan_speed_limit,
                device_id,
                (bound,),
                self._attribute(
                    device_id,
                    status,
                    "hood",
                    "samsungce.hoodFanSpeed",
                    attribute_name,
                ),
            )
        self._record_supported_values(
            self.hood_fan_speed_supported,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "hood",
                "samsungce.hoodFanSpeed",
                "supportedHoodFanSpeed",
            ),
        )
        self._record_state(
            self.hood_lamp_brightness_state,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "hood",
                "samsungce.lamp",
                "brightnessLevel",
            ),
        )
        self._record_supported_values(
            self.hood_lamp_brightness_supported,
            device_id,
            (),
            self._attribute(
                device_id,
                status,
                "hood",
                "samsungce.lamp",
                "supportedBrightnessLevel",
            ),
        )
        self._record_countdown(device_id, status, "hood")

    def record_device_status_failure(self, device_id: str) -> None:
        self.device_status_api_up.labels(device_id).set(0)

    def record_failure(self) -> None:
        self.api_up.set(0)

    def _attribute(
        self,
        device_id: str,
        status: SmartThingsDeviceStatus,
        component: str,
        capability: str,
        attribute: str,
    ) -> SmartThingsAttribute | None:
        return (
            status.components.get(component, {})
            .get(capability, {})
            .get(attribute)
        )

    def _record_switch(
        self,
        device_id: str,
        status: SmartThingsDeviceStatus,
        component: str,
    ) -> None:
        attribute = self._attribute(
            device_id, status, component, "switch", "switch"
        )
        if attribute is None or not isinstance(attribute.value, str):
            return
        switch_value = attribute.value.casefold()
        if switch_value in {"on", "off"}:
            self._set_status_metric(
                self.component_switch_on,
                device_id,
                (component,),
                float(switch_value == "on"),
            )

    def _record_countdown(
        self,
        device_id: str,
        status: SmartThingsDeviceStatus,
        component: str,
    ) -> None:
        capability = "samsungce.countDownTimer"
        for kind, attribute_name in (
            ("current", "currentValue"),
            ("start", "startValue"),
        ):
            attribute = self._attribute(
                device_id, status, component, capability, attribute_name
            )
            seconds = _duration_seconds(attribute)
            if seconds is not None:
                self._set_status_metric(
                    self.component_countdown_seconds,
                    device_id,
                    (component, kind),
                    seconds,
                )
        self._record_state(
            self.component_countdown_state,
            device_id,
            (component,),
            self._attribute(device_id, status, component, capability, "status"),
        )

    def _record_number(
        self,
        metric: Gauge,
        device_id: str,
        labels: tuple[str, ...],
        attribute: SmartThingsAttribute | None,
    ) -> None:
        number = _number(attribute.value) if attribute is not None else None
        if number is not None:
            self._set_status_metric(metric, device_id, labels, number)

    def _record_state(
        self,
        metric: Gauge,
        device_id: str,
        labels: tuple[str, ...],
        attribute: SmartThingsAttribute | None,
    ) -> None:
        state = _state_value(attribute.value) if attribute is not None else None
        if state is not None:
            self._set_status_metric(
                metric, device_id, (*labels, state), 1
            )

    def _record_supported_values(
        self,
        metric: Gauge,
        device_id: str,
        labels: tuple[str, ...],
        attribute: SmartThingsAttribute | None,
    ) -> None:
        if attribute is None or not isinstance(attribute.value, list):
            return
        for value in attribute.value:
            label_value = _label_value(value)
            if label_value is not None:
                self._set_status_metric(
                    metric,
                    device_id,
                    (*labels, label_value),
                    1,
                )

    def _set_status_metric(
        self,
        metric: Gauge,
        device_id: str,
        labels: tuple[str, ...],
        value: float,
    ) -> None:
        label_values = (device_id, *labels)
        metric.labels(*label_values).set(value)
        self._device_status_series.setdefault(device_id, {})[
            (id(metric), label_values)
        ] = (metric, label_values)

    def _clear_device_status_series(self, device_id: str) -> None:
        series = self._device_status_series.pop(device_id, {})
        for metric, labels in series.values():
            metric.remove(*labels)

    def _remove_device_status(self, device_id: str) -> None:
        self._clear_device_status_series(device_id)
        self.device_status_api_up.remove(device_id)
        self.device_status_last_success.remove(device_id)

    def _clear_device_metrics(self) -> None:
        self.device_info.clear()
        self.device_health.clear()


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _label_value(value: Any) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    number = _number(value)
    if number is None:
        return None
    return str(int(number)) if number.is_integer() else format(number, "g")


def _state_value(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    state = value.strip()
    if not state or len(state) > 64:
        return None
    return state


def _duration_seconds(attribute: SmartThingsAttribute | None) -> float | None:
    if attribute is None or attribute.unit is None:
        return None
    number = _number(attribute.value)
    factor = COUNTDOWN_UNIT_SECONDS.get(attribute.unit.casefold())
    if number is None or factor is None:
        return None
    return number * factor
