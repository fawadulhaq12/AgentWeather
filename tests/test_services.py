"""Mocked external service contracts. Tests never make provider requests."""
import sys
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from groq import APIStatusError, APITimeoutError

from config.settings import ConfigurationError, get_settings, groq_model, hopsworks_endpoint
from src.ingestion import diagnostics
from src.ingestion.http import IngestionError
from src.storage.hopsworks_connection import connect_hopsworks, sdk_call
from src.utils import llm_client
from src.utils.service_errors import ServiceError


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for key in diagnostics.CREDENTIAL_SETTINGS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("HOPSWORKS_PORT", raising=False)
    monkeypatch.delenv("HOPSWORKS_HOSTNAME_VERIFICATION", raising=False)
    return replace(get_settings(), artifact_dir=tmp_path)


def test_groq_model_default_and_explicit_override(settings, monkeypatch):
    assert groq_model() == "openai/gpt-oss-20b"
    monkeypatch.setenv("GROQ_MODEL", "test/model")
    assert groq_model() == "test/model"
    monkeypatch.setenv("GROQ_MODEL", "secret with whitespace")
    with pytest.raises(ConfigurationError, match="GROQ_MODEL") as error:
        groq_model()
    assert "secret" not in str(error.value)


def test_groq_uses_official_endpoint_timeout_and_retry_budget(settings, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_mock_secret")
    monkeypatch.setenv("GROQ_BASE_URL", "https://example.invalid")
    ctor = Mock()
    ctor.return_value.__enter__ = Mock(return_value=ctor.return_value)
    ctor.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(llm_client, "Groq", ctor)
    with llm_client.connect_groq(settings):
        pass
    kwargs = ctor.call_args.kwargs
    assert kwargs["base_url"] == "https://api.groq.com"
    assert kwargs["timeout"] == settings.timeout_seconds
    assert kwargs["max_retries"] == settings.attempts - 1


def test_model_list_and_complete_response():
    client = Mock()
    client.models.list.return_value = SimpleNamespace(data=[
        SimpleNamespace(id="disabled", active=False),
        SimpleNamespace(id="openai/gpt-oss-20b", active=True),
        SimpleNamespace(id="other-provider", active=None),
    ])
    client.chat.completions.create.return_value = SimpleNamespace(choices=[
        SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=" OK  ")),
    ])
    assert llm_client.list_models(client) == ["openai/gpt-oss-20b", "other-provider"]
    assert llm_client.complete_text(client, system="system", prompt="prompt", model="openai/gpt-oss-20b") == "OK"
    assert client.chat.completions.create.call_args.kwargs["reasoning_effort"] == "low"


@pytest.mark.parametrize("failure", ["429", "401", "timeout", "empty", "truncated"])
def test_fallback_does_not_expose_sdk_secrets(settings, monkeypatch, failure):
    client = Mock()
    request = httpx.Request("POST", "https://api.groq.com")
    create = client.chat.completions.create
    if failure.isdigit():
        create.side_effect = APIStatusError("gsk_mock_secret", response=httpx.Response(
            int(failure), request=request), body={"token": "gsk_mock_secret"})
    elif failure == "timeout":
        create.side_effect = APITimeoutError(request)
    else:
        create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(finish_reason="length" if failure == "truncated" else "stop",
                            message=SimpleNamespace(content="" if failure == "empty" else "incomplete")),
        ])

    @contextmanager
    def fake_connect(_):
        yield client

    monkeypatch.setattr(llm_client, "connect_groq", fake_connect)
    actual = llm_client.generate_with_fallback(settings, system="grounded", prompt="fixture",
                                               fallback=lambda: "Deterministic summary")
    assert actual.used_fallback and actual.text == "Deterministic summary"
    assert "gsk_mock_secret" not in actual.reason
    if failure.isdigit():
        assert failure in actual.reason


def test_hopsworks_validates_endpoint_and_tls(settings, monkeypatch):
    monkeypatch.setenv("HOPSWORKS_HOST", "https://other.example/pasted/path")
    with pytest.raises(ConfigurationError, match="HOPSWORKS_HOST"):
        hopsworks_endpoint()
    monkeypatch.setenv("HOPSWORKS_HOST", "eu-west.cloud.hopsworks.ai")
    monkeypatch.setenv("HOPSWORKS_HOSTNAME_VERIFICATION", "false")
    with pytest.raises(ConfigurationError, match="hostname verification"):
        hopsworks_endpoint()


def test_hopsworks_connection_passes_explicit_key_and_cleans_up(settings, monkeypatch):
    for name, value in {"HOPSWORKS_HOST": "eu-west.cloud.hopsworks.ai",
                        "HOPSWORKS_PROJECT": "test-project", "HOPSWORKS_API_KEY": "mock-key"}.items():
        monkeypatch.setenv(name, value)
    sdk = SimpleNamespace(login=Mock(), logout=Mock())
    monkeypatch.setitem(sys.modules, "hopsworks", sdk)
    with connect_hopsworks(settings) as project:
        assert project is sdk.login.return_value
    assert sdk.login.call_args.kwargs["hostname_verification"] is True
    assert sdk.login.call_args.kwargs["engine"] == "python"
    assert sdk.login.call_args.kwargs["api_key_value"] == "mock-key"
    sdk.logout.assert_called_once()


def test_hopsworks_error_redacts_server_body():
    error = RuntimeError("contains mock-key")
    error.response = SimpleNamespace(status_code=403)
    with pytest.raises(ServiceError, match="HTTP 403") as actual:
        sdk_call("login", Mock(side_effect=error))
    assert actual.value.status == 403
    assert "mock-key" not in str(actual.value)


def test_diagnostics_missing_and_auth_errors_are_distinct(settings, monkeypatch):
    no_network = Mock()
    outcome = diagnostics._inspect("openweather", "test", no_network)
    assert outcome.credentials == "missing" and outcome.connection == "not tested"
    no_network.assert_not_called()
    monkeypatch.setenv("OPENWEATHER_API_KEY", "mock-key")
    outcome = diagnostics._inspect("openweather", "test", Mock(side_effect=IngestionError(
        "OpenWeather HTTP 401", status=401,
    )))
    assert outcome.authentication == "rejected" and outcome.connection == "reachable"
    assert "activation" in outcome.action


def test_hopsworks_success_distinguishes_reads_and_write_permissions(settings, monkeypatch, capsys):
    for name in diagnostics.SETUP["hopsworks"]:
        monkeypatch.setenv(name, "mock-secret")
    project = Mock()
    project.get_feature_store.return_value.get_feature_groups.return_value = []

    @contextmanager
    def fake_connect(_):
        print("noisy mock-secret")
        yield project

    monkeypatch.setattr(diagnostics, "connect_hopsworks", fake_connect)
    outcomes = diagnostics.run("hopsworks", settings)
    assert len(outcomes) == 3 and all(item.authentication == "passed" for item in outcomes)
    assert all("permission unverified" in item.availability for item in outcomes[1:])
    assert "mock-secret" not in capsys.readouterr().out


def test_groq_live_probe_simulation_catalogue_and_acknowledgement(settings, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "mock-secret")

    @contextmanager
    def fake_connect(_):
        yield object()

    monkeypatch.setattr(diagnostics, "connect_groq", fake_connect)
    monkeypatch.setattr(diagnostics, "list_models", lambda _: ["openai/gpt-oss-20b"])
    complete = Mock(return_value="OK")
    monkeypatch.setattr(diagnostics, "complete_text", complete)
    catalogue = diagnostics.run("groq", settings, show_models=True, catalogue_only=True)
    assert len(catalogue) == 1 and catalogue[0].authentication == "passed"
    complete.assert_not_called()
    outcomes = diagnostics.run("groq", settings, show_models=True)
    assert len(outcomes) == 2 and all(item.connection == "passed" for item in outcomes)
    assert "openai/gpt-oss-20b" in outcomes[0].availability
    assert "acknowledgement" in outcomes[1].availability


@pytest.mark.parametrize(("reply", "style", "fallback"), [
    ("air", "air", False),
    ("fabricated temperature 999", "weather", True),
])
def test_report_groq_whitelist_accepts_only_grounded_order(settings, monkeypatch, reply, style, fallback):
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        usage=SimpleNamespace(total_tokens=20),
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=reply))],
    )

    @contextmanager
    def connected(_):
        yield client

    monkeypatch.setattr(llm_client, "connect_groq", connected)
    result, log = llm_client.grounded_style(settings, "Temperature ranges from 10 to 20.")
    assert result == style and log["fallback"] is fallback
    assert log["tokens"] == 20 and log["latency_ms"] >= 0
    assert "999" not in str(log)
