import logging
import threading
import time
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from prometheus_client import make_wsgi_app

from config import Config
from metrics import ExporterMetrics
from smartthings import SmartThingsClient, SmartThingsError


LOGGER = logging.getLogger("smarthome_exporter")


class _ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


def _poll_once(
    client: SmartThingsClient,
    metrics: ExporterMetrics,
) -> None:
    try:
        devices = client.get_devices()
    except (SmartThingsError, ValueError):
        LOGGER.exception("SmartThings device discovery failed")
        metrics.record_failure()
        return

    metrics.record_success(devices, time.time())
    LOGGER.info("Discovered %s SmartThings devices", len(devices))
    for device in devices:
        try:
            status = client.get_device_status(device.device_id)
        except (SmartThingsError, ValueError):
            LOGGER.exception(
                "SmartThings device status request failed for %s",
                device.device_id,
            )
            metrics.record_device_status_failure(device.device_id)
        else:
            metrics.record_device_status(
                device.device_id,
                status,
                time.time(),
            )


def _make_metrics_app(
    client: SmartThingsClient,
    metrics: ExporterMetrics,
):
    prometheus_app = make_wsgi_app(metrics.registry)
    scrape_lock = threading.Lock()

    def metrics_app(environ, start_response):
        if (
            environ.get("REQUEST_METHOD") == "GET"
            and environ.get("PATH_INFO") == "/metrics"
        ):
            with scrape_lock:
                _poll_once(client, metrics)
                return prometheus_app(environ, start_response)
        return prometheus_app(environ, start_response)

    return metrics_app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = Config.from_env()
    metrics = ExporterMetrics()
    client = SmartThingsClient(config.smartthings_cli_path)
    server = make_server(
        "0.0.0.0",
        config.exporter_port,
        _make_metrics_app(client, metrics),
        server_class=_ThreadingWSGIServer,
        handler_class=_QuietRequestHandler,
    )
    LOGGER.info(
        "SmartHome Exporter listening on port %s; querying SmartThings on each /metrics scrape",
        config.exporter_port,
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Stopping SmartHome Exporter")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
