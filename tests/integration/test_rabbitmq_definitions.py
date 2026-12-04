"""Structure and credential checks for infra/rabbitmq/definitions.json."""

import base64
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFINITIONS = ROOT / "infra" / "rabbitmq" / "definitions.json"
ENV_EXAMPLE = ROOT / ".env.example"


def _definitions() -> dict:
    return json.loads(DEFINITIONS.read_text(encoding="utf-8"))


def _env_value(name: str) -> str:
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip()
    raise AssertionError(f"{name} missing from .env.example")


def test_definitions_is_valid_json():
    assert isinstance(_definitions(), dict)


def test_explicit_vhost_user_and_permissions():
    data = _definitions()
    assert {"name": "/"} in data["vhosts"]

    users = {user["name"]: user for user in data["users"]}
    user = users["tuition_app"]
    assert user["hashing_algorithm"] == "rabbit_password_hashing_sha256"
    assert "password" not in user  # never plaintext

    assert any(
        permission["user"] == "tuition_app" and permission["vhost"] == "/"
        for permission in data["permissions"]
    )


def test_password_hash_matches_documented_demo_password():
    data = _definitions()
    user = {u["name"]: u for u in data["users"]}["tuition_app"]
    password = _env_value("RABBITMQ_DEFAULT_PASS").encode("utf-8")
    decoded = base64.b64decode(user["password_hash"])
    salt, digest = decoded[:4], decoded[4:]
    assert hashlib.sha256(salt + password).digest() == digest


def test_topology_exchanges_queues_bindings():
    data = _definitions()
    assert {exchange["name"] for exchange in data["exchanges"]} == {
        "tuition.exchange",
        "tuition.dlx",
    }

    queues = {queue["name"]: queue for queue in data["queues"]}
    assert set(queues) == {"tuition.queue", "tuition.retry", "tuition.dlq"}
    assert queues["tuition.queue"]["arguments"]["x-dead-letter-exchange"] == "tuition.dlx"
    retry_args = queues["tuition.retry"]["arguments"]
    assert retry_args["x-message-ttl"] == 3000
    assert retry_args["x-dead-letter-exchange"] == "tuition.exchange"
    # x-death expiry count is the bounded retry counter implemented by the consumer.
    assert retry_args["x-dead-letter-routing-key"] == "tuition.created"

    bindings = {
        (binding["source"], binding["destination"], binding["routing_key"])
        for binding in data["bindings"]
    }
    assert bindings == {
        ("tuition.exchange", "tuition.queue", "tuition.created"),
        ("tuition.exchange", "tuition.retry", "tuition.retry"),
        ("tuition.dlx", "tuition.dlq", "tuition.dead"),
    }
