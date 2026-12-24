from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url

from app import config, worker
from app.clients import service_url
from app.database import database_url
from app.main import create_app


@pytest.fixture
def private_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    settings = {
        "SUPPLIERS_DATABASE_URL": "sqlite:///local.db",
        "INVENTORY_URL": "https://inventory.test/",
        "PAYMENT_URL": "https://payment.test",
        "RABBITMQ_URL": "amqp://broker.test:5672/%2F",
        "RABBITMQ_EXCHANGE": "test.events",
    }
    for key in settings:
        monkeypatch.delenv(key, raising=False)
    path.write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", path)
    return path


def test_api_reads_service_file_and_prefers_environment(private_file, monkeypatch):
    monkeypatch.chdir(private_file.parent)
    monkeypatch.setenv("PAYMENT_URL", "https://override.test/")
    assert Path(make_url(database_url()).database) == config.SERVICE_DIR / "local.db"
    with TestClient(create_app()) as client:
        upstreams = client.app.state.upstreams
        assert upstreams.inventory == "https://inventory.test"
        assert upstreams.payment == "https://override.test"
        assert "inventory.test" not in client.get("/openapi.json").text


@pytest.mark.usefixtures("private_file")
def test_worker_reads_broker_and_exchange(monkeypatch):
    connect = Mock()
    connection = connect.return_value
    connection.process_data_events.side_effect = StopIteration
    monkeypatch.setattr(worker.pika, "BlockingConnection", connect)
    with pytest.raises(StopIteration):
        worker.main()
    assert connect.call_args.args[0].host == "broker.test"
    assert (
        connection.channel.return_value.exchange_declare.call_args.kwargs["exchange"]
        == "test.events"
    )


def test_empty_override_and_missing_key_fail_closed(private_file, monkeypatch):
    monkeypatch.setenv("INVENTORY_URL", " ")
    with pytest.raises(RuntimeError, match="INVENTORY_URL"):
        service_url("INVENTORY_URL")
    private_file.write_text("", encoding="utf-8")
    with pytest.raises(RuntimeError, match="SUPPLIERS_DATABASE_URL"):
        database_url()


def test_invalid_urls_do_not_appear_in_errors(monkeypatch):
    monkeypatch.setenv("PAYMENT_URL", "https://private.test:secret-value")
    monkeypatch.setenv("SUPPLIERS_DATABASE_URL", "postgresql+psycopg://db.test:secret-value/db")
    with pytest.raises(RuntimeError, match=r"^Invalid PAYMENT_URL$"):
        service_url("PAYMENT_URL")
    with pytest.raises(RuntimeError, match=r"^Invalid SUPPLIERS_DATABASE_URL$"):
        database_url()


def test_database_credentials_are_preserved_literally(private_file, monkeypatch):
    monkeypatch.setenv("OTHER_VALUE", "unrelated")
    value = "postgresql+psycopg://user:${OTHER_VALUE}@db.test/suppliers"
    private_file.write_text(f"SUPPLIERS_DATABASE_URL={value}\n", encoding="utf-8")
    assert database_url() == value
