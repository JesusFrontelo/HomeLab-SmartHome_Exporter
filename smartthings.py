from dataclasses import dataclass
import json
import subprocess
from typing import Any


HEALTH_STATES = {"ONLINE", "OFFLINE", "UNKNOWN"}


class SmartThingsError(Exception):
    """Raised when the SmartThings CLI fails or returns unusable data."""


@dataclass(frozen=True)
class SmartThingsDevice:
    device_id: str
    label: str
    name: str
    manufacturer: str
    model: str
    manufacturer_code: str
    device_type_id: str
    device_type_name: str
    integration_type: str
    network_type: str
    health_state: str


@dataclass(frozen=True)
class SmartThingsAttribute:
    value: Any
    unit: str | None


@dataclass(frozen=True)
class SmartThingsDeviceStatus:
    components: dict[str, dict[str, dict[str, SmartThingsAttribute]]]


class SmartThingsClient:
    def __init__(
        self,
        cli_path: str = "smartthings",
        command_timeout: float = 60,
    ) -> None:
        self._cli_path = cli_path
        self._command_timeout = command_timeout

    def get_devices(self) -> tuple[SmartThingsDevice, ...]:
        payload = self._run_json("devices", "--health", "--json")
        if not isinstance(payload, list):
            raise SmartThingsError("SmartThings CLI device response is not a list")
        return parse_devices(payload)

    def get_device_status(self, device_id: str) -> SmartThingsDeviceStatus:
        payload = self._run_json("devices:status", device_id, "--json")
        return parse_device_status(payload)

    def _run_json(self, *arguments: str) -> Any:
        command = [self._cli_path, *arguments]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=self._command_timeout,
            )
        except FileNotFoundError as exc:
            raise SmartThingsError(
                f"SmartThings CLI executable was not found: {self._cli_path}"
            ) from exc
        except PermissionError as exc:
            raise SmartThingsError(
                f"SmartThings CLI is not executable: {self._cli_path}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise SmartThingsError(
                f"SmartThings CLI command timed out: {' '.join(arguments)}"
            ) from exc

        if result.returncode != 0:
            detail = result.stderr.strip()
            message = (
                f"SmartThings CLI command failed with exit code {result.returncode}"
            )
            if detail:
                message = f"{message}: {detail[-1000:]}"
            raise SmartThingsError(message)

        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise SmartThingsError(
                f"SmartThings CLI command did not return valid JSON: "
                f"{' '.join(arguments)}"
            ) from exc


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def _nested_text(device: dict[str, Any], group: str, key: str) -> str | None:
    nested = device.get(group)
    if not isinstance(nested, dict):
        return None
    return _text(nested.get(key))


def parse_device_status(payload: Any) -> SmartThingsDeviceStatus:
    if not isinstance(payload, dict) or not isinstance(payload.get("components"), dict):
        raise SmartThingsError("SmartThings device status response has no components")

    components: dict[str, dict[str, dict[str, SmartThingsAttribute]]] = {}
    for component_id, capability_payload in payload["components"].items():
        if not isinstance(component_id, str) or not isinstance(capability_payload, dict):
            raise SmartThingsError("SmartThings device status contains an invalid component")

        capabilities: dict[str, dict[str, SmartThingsAttribute]] = {}
        for capability_id, attribute_payload in capability_payload.items():
            if not isinstance(capability_id, str) or not isinstance(attribute_payload, dict):
                continue

            attributes: dict[str, SmartThingsAttribute] = {}
            for attribute_id, raw_attribute in attribute_payload.items():
                if (
                    not isinstance(attribute_id, str)
                    or not isinstance(raw_attribute, dict)
                    or "value" not in raw_attribute
                ):
                    continue
                attributes[attribute_id] = SmartThingsAttribute(
                    value=raw_attribute["value"],
                    unit=_text(raw_attribute.get("unit")),
                )
            capabilities[capability_id] = attributes
        components[component_id] = capabilities

    return SmartThingsDeviceStatus(components=components)


def _first_text(*values: Any, default: str = "unknown") -> str:
    for value in values:
        text = _text(value)
        if text is not None:
            return text
    return default


def parse_devices(items: list[Any]) -> tuple[SmartThingsDevice, ...]:
    devices: list[SmartThingsDevice] = []
    seen_device_ids: set[str] = set()

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise SmartThingsError(f"SmartThings device at index {index} is invalid")

        device_id = _text(item.get("deviceId"))
        if device_id is None:
            raise SmartThingsError(
                f"SmartThings device at index {index} has no deviceId"
            )
        if device_id in seen_device_ids:
            raise SmartThingsError("SmartThings device list contains duplicate IDs")
        seen_device_ids.add(device_id)

        name = _first_text(item.get("name"), default=device_id)
        label = _first_text(item.get("label"), default=name)
        manufacturer = _first_text(
            item.get("manufacturerName"),
            _nested_text(item, "ocf", "manufacturerName"),
        )
        model = _first_text(
            item.get("modelName"),
            item.get("modelNumber"),
            _nested_text(item, "viper", "modelName"),
            _nested_text(item, "ocf", "modelNumber"),
        )
        device_type_id = _first_text(
            item.get("deviceTypeId"),
            _nested_text(item, "dth", "deviceTypeId"),
        )
        device_type_name = _first_text(
            item.get("deviceTypeName"),
            _nested_text(item, "dth", "deviceTypeName"),
        )
        network_type = _first_text(
            item.get("deviceNetworkType"),
            _nested_text(item, "dth", "deviceNetworkType"),
        )
        health = item.get("healthState")
        health_value = health.get("state") if isinstance(health, dict) else health
        health_state = _first_text(health_value, default="UNKNOWN").upper()
        if health_state not in HEALTH_STATES:
            health_state = "UNKNOWN"

        devices.append(
            SmartThingsDevice(
                device_id=device_id,
                label=label,
                name=name,
                manufacturer=manufacturer,
                model=model,
                manufacturer_code=_first_text(item.get("deviceManufacturerCode")),
                device_type_id=device_type_id,
                device_type_name=device_type_name,
                integration_type=_first_text(item.get("type")),
                network_type=network_type,
                health_state=health_state,
            )
        )

    return tuple(sorted(devices, key=lambda device: (device.label.casefold(), device.device_id)))
