# Strata for Home Assistant

A [HACS](https://hacs.xyz) custom integration for [Strata](https://github.com/Niko1221/Strata), the local LLM server that
runs a large model on your own gaming PC.

- **Assist conversation agent**: use Strata as the brain of your voice assistant, optionally with control of your devices.
- **AI Task entity**: have the model generate text or structured data in automations and scripts
  (`ai_task.generate_data`), with pictures as attachments when the loaded model can read them.
- **Status sensors**: state (idle / reading / writing / unloaded), answer and prompt speed, requests, queue, GPU load,
  temperature, power, VRAM and RAM use, uptime, context size.
- **Model loaded / busy** binary sensors.
- **Load / unload buttons**: free the GPU for a game with one press (for example from an automation).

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

## Make Strata reachable

By default Strata only answers on the PC itself (`127.0.0.1`), so Home Assistant cannot connect to it. On the PC that
runs Strata, start it so your network can reach it:

```
strata launch --access lan
```

(or choose **your network** under *Access* in the launch screens / the app). Strata then makes an API key. Show it
with:

```
strata launch --show-key
```

In Home Assistant enter:

| Field | Value |
| --- | --- |
| Host | the PC's LAN IP address, for example `192.168.1.20` (not `localhost`, not `127.0.0.1`, unless Home Assistant runs on that same PC) |
| Port | `8080`, or the port you chose |
| API key | the key from `--show-key` (leave empty only if you started Strata without one) |

Allow the port in the PC's firewall. Don't expose Strata to the internet. To change the address or key later, use
**Settings → Devices & services → Strata → ⋮ → Reconfigure**.

### If it will not connect

| Message | What it means |
| --- | --- |
| Cannot reach Strata | Nothing answers at that address and port: Strata is not running, it is still bound to `127.0.0.1` (start it with `--access lan`), the IP or port is wrong, or the firewall blocks the port. Test from another computer: `http://<ip>:8080/health` should answer `"service": "strata"`. |
| Refused the API key | The key is missing or wrong. Print it with `strata launch --show-key`. |
| Refuses this address | Strata has no API key, so it only answers to its own host names. Use an API key, or add the name to `allowed_hosts` in its config. |

### Using the Strata desktop app

In the app, turn on local network sharing. It shows **Address for other devices**, for example
`http://192.168.1.20:47832/v1`. Paste that whole address into **Host**, or enter its IP and port separately. Use this
one, not the `127.0.0.1` address, which only works on the PC itself. The app only shows the end of an existing API key;
if you did not save the key, use **Change key** and copy the new one.
The app shares only the chat APIs, so you get the conversation agent, the AI Task entity and the model name, but no
speed or hardware sensors and no load/unload buttons. For those, run Strata with `strata launch --access lan` instead.

## Use it as a voice assistant

**Settings → Voice assistants →** pick your assistant → set **Conversation agent** to **Strata**.
Open the integration's **Configure** to set the instructions, the answer length and whether the model may control
Home Assistant (**Control Home Assistant → Assist**). Tool calling needs a model that supports it; the first answer
after Strata was idle can take a while if the model has to be loaded.

## Notes

- Strata answers one request at a time; others wait their turn (see the *Queued requests* sensor).
- *Load model* / *Unload model* return an error while a request is running.
- Sensors use `/v1/status` and `/metrics`. GPU/RAM sensors are empty if Strata has no hardware telemetry.
