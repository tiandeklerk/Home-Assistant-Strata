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


async def _start(hass, data):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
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


async def test_cannot_connect_shows_detail(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/health", exc=aiohttp.ClientError("refused"))
    result = await _start(hass, {CONF_HOST: "10.0.0.5", CONF_PORT: 8080})
    assert result["errors"] == {"base": "cannot_connect"}
    assert "refused" in result["description_placeholders"]["detail"]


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
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.5", CONF_PORT: 8080, CONF_API_KEY: "new"}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_API_KEY] == "new"
    await hass.async_block_till_done()
