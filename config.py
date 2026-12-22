import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    smartthings_cli_path: str = "smartthings"
    exporter_port: int = 9815

    @classmethod
    def from_env(cls) -> "Config":
        try:
            smartthings_cli_path = os.environ.get(
                "SMARTTHINGS_CLI_PATH", "smartthings"
            ).strip()
            exporter_port = int(os.environ.get("SMARTTHINGS_EXPORTER_PORT", "9815"))
        except ValueError as exc:
            raise ValueError("Exporter port must be numeric") from exc

        if not smartthings_cli_path:
            raise ValueError("SMARTTHINGS_CLI_PATH must not be empty")
        if not 1 <= exporter_port <= 65535:
            raise ValueError("SMARTTHINGS_EXPORTER_PORT must be between 1 and 65535")

        return cls(
            smartthings_cli_path=smartthings_cli_path,
            exporter_port=exporter_port,
        )
