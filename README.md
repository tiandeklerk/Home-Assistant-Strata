# Strata for Home Assistant

A [HACS](https://hacs.xyz) custom integration for [Strata](https://github.com/Niko1221/Strata), the local LLM server that
runs a large model on your own gaming PC.

- **Assist conversation agent**: use Strata as the brain of your voice assistant, optionally with control of your devices.
- **AI Task entity**: have the model generate text or structured data in automations and scripts
  (`ai_task.generate_data`), with pictures as attachments when the loaded model can read them.
- **Status sensors** (command line only, the desktop app reports just the model): state (idle / reading / writing / unloaded), answer and prompt speed, requests, queue, GPU load,
  temperature, power, VRAM and RAM use, uptime, context size.
- **Model loaded / busy** binary sensors.
- **Load / unload buttons** (command line only): free the GPU for a game with one press (for example from an automation).

Everything stays on your network.

## Install

**Step 1.** Open the repository in HACS (or: HACS → ⋮ → **Custom repositories** → add
`https://github.com/tiandeklerk/Home-Assistant-Strata`, type **Integration**):

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=tiandeklerk&repository=Home-Assistant-Strata&category=integration)

**Step 2.** Press **Install** (or **Download**) on that page, then **restart Home Assistant**.

**Step 3.** Only after the restart, set up Strata (or: **Settings → Devices & services → Add integration → Strata**):

[![Open your Home Assistant instance and start setting up Strata.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=strata)

If you use the step 3 button before installing and restarting, Home Assistant says *"This integration does not support
configuration via the UI"*.

The buttons use [My Home Assistant](https://my.home-assistant.io); the first time, it asks for the address of your
Home Assistant.

## Connect to Strata

The setup form first asks how you run Strata. Follow the matching section below. Home Assistant must be able to reach
the PC over your network: allow the port in the PC's firewall, and don't expose Strata to the internet.

### Desktop app

1. In the Strata app, load a model and turn on local network sharing.
2. In Home Assistant choose **Desktop app** and fill in:

| Field | What to enter |
| --- | --- |
| Address for other devices | The address the app shows under that name, for example `http://192.168.1.20:47832/v1`. Not the `127.0.0.1` one. |
| API key | The full key. The app only shows the end of an existing one: if you did not save it, use **Change key** and copy the new one. |

The app shares only the chat APIs, so you get the conversation agent, the AI Task entity and the model name, but no
speed or hardware sensors and no load/unload buttons.

### Command line

1. On the PC, start Strata so your network can reach it, then show the API key:

```
strata launch --access lan
strata launch --show-key
```

2. In Home Assistant choose **Command line** and fill in:

| Field | What to enter |
| --- | --- |
| IP address of the Strata PC | For example `192.168.1.20` (not `localhost` or `127.0.0.1`, unless Home Assistant runs on that PC). |
| Port | `8080`, or the port you chose. |
| API key | The key from `--show-key` (empty only if you started Strata without one). |

To change the connection later: **Settings → Devices & services → Strata → ⋮ → Reconfigure**.

### If it will not connect

| Message | What to do |
| --- | --- |
| Cannot reach Strata | Check that Strata is running and shared on your network (app: local network sharing; command line: `--access lan`), that the IP and port are right, and that the firewall allows the port. |
| Refused the API key | App: use **Change key** and copy the new key. Command line: `strata launch --show-key`. |
| No model loaded | Load a model in the Strata app, then try again. |
| Refuses this address | Strata has no API key, so it only answers to its own host names. Set a key, or add the name to `allowed_hosts` in its config. |

The Home Assistant log has the details: search for `Cannot connect to Strata`.

## Use it as a voice assistant

**Settings → Voice assistants →** pick your assistant → set **Conversation agent** to **Strata**.
Open the integration's **Configure** to set the instructions, the answer length and whether the model may control
Home Assistant (**Control Home Assistant → Assist**). Tool calling needs a model that supports it; the first answer
after Strata was idle can take a while if the model has to be loaded.

## Notes

- Strata answers one request at a time; others wait their turn (see the *Queued requests* sensor).
- *Load model* / *Unload model* return an error while a request is running.
- Sensors use `/v1/status` and `/metrics`. GPU/RAM sensors are empty if Strata has no hardware telemetry.
