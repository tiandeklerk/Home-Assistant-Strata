"""Config flow: what people type, and what the server answers."""

import aiohttp
import pytest
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.strata.config_flow import normalize_connection
from custom_components.strata.const import CONF_API_KEY, DOMAIN

from .test_integration import BASE, METRICS, STATUS


@pytest.mark.parametrize(
    ("typed", "host", "port", "ssl"),
    [
        ("10.0.0.5", "10.0.0.5", 8080, False),
        ("  10.0.0.5  ", "10.0.0.5", 8080, False),
        ("http://10.0.0.5:9000/", "10.0.0.5", 9000, False),
        ("https://pc.local", "pc.local", 8080, True),
        ("pc.local:8081", "pc.local", 8081, False),
    ],
)
def test_normalize(typed, host, port, ssl) -> None:
    out = normalize_connection({CONF_HOST: typed, CONF_PORT: 8080, CONF_SSL: False})
    assert (out[CONF_HOST], out[CONF_PORT], out[CONF_SSL]) == (host, port, ssl)


async def _start(hass, data, step="cli"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )
    assert result["step_id"] == step
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def test_url_typed_as_host(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/health", json={"service": "strata", "model": "qwen"})
    aioclient_mock.get(f"{BASE}/v1/status", json=STATUS)
    aioclient_mock.get(f"{BASE}/metrics", json=METRICS)
    result = await _start(hass, {CONF_HOST: "http://10.0.0.5:8080/", CONF_PORT: 8080})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "10.0.0.5"


async def test_wrong_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/health", json={"service": "strata"})
    aioclient_mock.get(
        f"{BASE}/v1/status", status=401, json={"error": {"message": "missing or wrong API key"}}
    )
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_host_not_allowed(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{BASE}/health",
        status=403,
        json={"error": {"message": "Host 'x' is not allowed (DNS rebinding protection)."}},
    )
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "host_not_allowed"}


async def test_cannot_connect_logs_detail(
    hass: HomeAssistant, aioclient_mock, caplog
) -> None:
    aioclient_mock.get(f"{BASE}/health", exc=aiohttp.ClientError("refused"))
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "cannot_connect"}
    assert "refused" in caplog.text


async def test_reconfigure_changes_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/health", json={"service": "strata", "model": "qwen"})
    aioclient_mock.get(f"{BASE}/v1/status", json=STATUS)
    aioclient_mock.get(f"{BASE}/metrics", json=METRICS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "10.0.0.5", CONF_PORT: 8080, CONF_API_KEY: "old"},
        title="Strata (10.0.0.5)",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] == FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "reconfigure_cli"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.5", CONF_PORT: 8080, CONF_API_KEY: "new"}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_API_KEY] == "new"
    await hass.async_block_till_done()


def _mock_app(aioclient_mock, rows) -> None:
    """The desktop app's sharing listener: models and chat, everything else is 404."""
    for path in ("/health", "/v1/status"):
        aioclient_mock.get(f"{BASE}{path}", status=404, text="Not found")
    aioclient_mock.get(f"{BASE}/v1/models", json={"object": "list", "data": rows})


async def test_desktop_app(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_app(aioclient_mock, [{"id": "qwen", "owned_by": "strata"}])
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    ids = hass.states.async_entity_ids()
    assert "conversation.strata_10_0_0_5" in ids
    assert hass.states.get("sensor.strata_10_0_0_5_model").state == "qwen"
    assert not [i for i in ids if i.startswith("button.strata")]
    assert not [i for i in ids if "gpu" in i]


async def test_desktop_app_without_model(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_app(aioclient_mock, [])
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "no_model"}


async def test_other_openai_server(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_app(aioclient_mock, [{"id": "x", "owned_by": "someone"}])
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "not_strata"}



@pytest.mark.parametrize(
    "address",
    ["http://10.0.0.5:8080/v1", "10.0.0.5:8080/v1", "10.0.0.5:8080"],
)
async def test_app_step(hass: HomeAssistant, aioclient_mock, address) -> None:
    """The app shows its address with a port and /v1: pasting it must work."""
    _mock_app(aioclient_mock, [{"id": "qwen", "owned_by": "strata"}])
    result = await _start(hass, {"address": address, CONF_API_KEY: " k "}, "app")
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: "10.0.0.5",
        CONF_PORT: 8080,
        CONF_API_KEY: "k",
        CONF_SSL: False,
    }


async def test_app_step_default_port(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get("http://10.0.0.5:47832/health", status=404, text="Not found")
    aioclient_mock.get(
        "http://10.0.0.5:47832/v1/models", status=401, json={"error": "no"}
    )
    result = await _start(hass, {"address": "10.0.0.5"}, "app")
    assert result["step_id"] == "app"
    assert result["errors"] == {"base": "invalid_auth"}
