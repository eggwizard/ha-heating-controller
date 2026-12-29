# Heating Controller

[한국어](README.ko.md)

A Home Assistant virtual heating helper that adds cyclic heating and a shutdown timer to an existing heat-only climate entity. It is intended for systems such as hydronic underfloor heating where users want scheduled heating windows.

**Early preview (v0.2.4).** Helper setup, cyclic heating and a timer started during an active cycle were exercised with COMMAX IoT. The final shutdown and physical valve operation have not yet been independently verified. The current version has automated policy and mocked Home Assistant tests; full live operation, HACS installation, and compatibility with other climate integrations remain to be validated.

## Features

- Normal heating and cyclic heating presets.
- Configurable cycle period (default 60 min) and heating window (default 10 min).
- Independent shutdown timer, 0.5–24 hours in 0.5-hour increments (default 2 hours).
- Remaining phase/timer time, scheduled shutdown timestamp, translated controller status and stop button.
- Persisted program and deadline, state reconciliation, limited command retries.
- Four state-aware entity pictures for off, normal heat, cyclic heat and cyclic rest.
- Optional integrated dashboard card and opt-in voice-assistant select entities.
- No MQTT, separate daemon, device-specific protocol, or extra Python packages.

| Off | Normal heat | Cyclic heat | Cyclic rest |
|:--:|:--:|:--:|:--:|
| ![Off](custom_components/heating_controller/state_icons/off.png) | ![Heat](custom_components/heating_controller/state_icons/heat.png) | ![Cyclic heat](custom_components/heating_controller/state_icons/cycle_heat.png) | ![Cyclic rest](custom_components/heating_controller/state_icons/cycle_rest.png) |

The orange floor and circular arrow indicate an active cyclic program during its resting phase. Heat-wave color reflects the source entity's reported HVAC mode, not measured floor temperature or valve position.

## Requirements

- Home Assistant Core 2026.12.0 or later (initial compatibility target; not a broad tested version matrix).
- An available heat-only climate entity supporting `off` and `heat` and target temperature. The underlying integration must support `climate.set_temperature` with `hvac_mode: heat`.
- Keep the source integration enabled. No vendor credentials are required by this helper.

## Installation

Back up Home Assistant first. Stop any existing virtual heating program and verify the physical heater is off before replacing or removing the integration.

### HACS custom repository

1. Open HACS → menu → Custom repositories.
2. Add `https://github.com/eggwizard/ha-heating-controller`, category **Integration**.
3. Download Heating Controller. Select a pre-release if testing a preview.
4. Restart Home Assistant.
5. Open Settings → Devices & services → Helpers → Create helper → **Heating Controller**.
6. Choose a name, an existing heat-only climate entity (for example, `climate.bedroom`), and a target temperature.

This repository is not listed in the default HACS catalog. HACS installation remains a field-validation task. Existing manually installed helpers should not be deleted when updating.

### Manual installation

Copy the repository's `custom_components/heating_controller/` directory into your Home Assistant configuration directory under `custom_components/`. Restart Home Assistant and create a helper as above. No Docker changes are required.

## Operation

| Control | Purpose |
|---|---|
| Virtual climate | Select Heat or Off, target temperature, normal or cyclic preset |
| Cycle period | Total cycle length, 10–1440 min |
| Heating time | Heating window, 1 min up to cycle length |
| Timer duration | Next shutdown timer, in hours |
| Shutdown timer | Start heating (or keep its current program) and schedule shutdown; switching it off cancels only the timer |
| Stop heating | Cancel the timer/program and request Off |
| Status and remaining time | Observe reconciliation, phase and time remaining |
| Scheduled shutdown | Absolute timer deadline in the local time zone; unknown when no timer is active |

A 60-minute cycle with a 10-minute heating window allows the underlying thermostat to heat for 10 minutes, then requests Off for 50 minutes. The thermostat continues to regulate its own temperature; a heating window is not proof of active heat delivery. Changing the timer duration does not change an already active deadline.

For state-specific icons on a standard Tile card:

```yaml
type: tile
entity: climate.bedroom_virtual_heating
show_entity_picture: true
```

Replace the example with the actual virtual climate ID.

## Optional dashboard card

After installing or updating and restarting HA, make sure at least one Heating Controller helper is configured and loaded. Refresh the browser or reopen the HA app. Starting with v0.2.3, the integration automatically creates or updates its bundled JavaScript module in the Lovelace resource collection (storage mode), using the installed version in the URL. **There is no manual resource registration or version editing** for a normal storage-mode installation.

Add the **Heating Controller** card using the card picker, or use YAML:

```yaml
type: custom:heating-controller-card
entity: climate.bedroom_virtual_heating
```

Choose the virtual climate, not the original thermostat. The card finds related controls automatically, including renamed entities. The standard entities and dashboard remain usable without this card.

**Upgrading or recovering a missing card:** An existing relative module resource is updated in place and a missing one is restored. The resource should now be visible under Settings → Dashboards → Resources as `/heating_controller/frontend/heating-controller-card.js?v=0.2.4` (JavaScript module). It persists across helper reloads. Other resources and existing dashboard cards are not modified. Refresh the browser or reopen the app after the update; if necessary, manually add this one resource. For an absolute-URL duplicate, remove it manually only after checking the replacement. If you manage resources in YAML, add or update the same URL under `lovelace.resources` with `type: module`; the integration never edits YAML. If uninstalling the integration, remove its card and resource manually; on rollback to v0.2.0, adjust the URL version to 0.2.0.

The optional card is translated in English and Korean and uses the HA theme. It displays source-reported state, not measured heat delivery. Its controls use standard HA services; timer duration changes affect the next timer, not an active deadline.

## Optional Google Home controls

The existing Home Assistant Google Assistant / Home Assistant Cloud integration supports climate, switch and select entities. Native number controls and arbitrary climate presets are not reliably exposed as thermostat functions. Enable the disabled-by-default **Heating mode options**, **Cycle period options**, **Heating time options**, and **Timer duration options** select entities from the virtual device only if you need them. In HA's voice assistant exposure settings, expose the virtual climate, shutdown timer switch, and desired selects. Keep the original climate enabled but avoid exposing duplicate controls. Sync devices after adding controls; choices are discrete, and may require resync after changes to the available options.

These selects use the same scheduler and validation as the number/preset controls. Setting duration only changes the next timer. Turning the shutdown timer on starts or preserves heating and sets a deadline; turning it off cancels only the timer before expiry. The virtual climate Off stops both. Google Home app controls, voice phrases, and device sync still need real-world validation; availability depends on your existing Google Home connection. No new Google credentials or cloud integration are included.

## Limits and safety

- Adding the helper does not send a heating command. It acts on explicit user requests and managed programs.
- This is a scheduling layer, not a hardware thermostat, safety cutoff, or overheat protection.
- When HA, a cloud integration, or the device is unavailable, even a shutdown command may not reach the heater. Keep the source thermostat and safety limits enabled, and verify physical operation.
- On restart the program reconciles against the current time, prioritizing an expired shutdown deadline; it does not replay all missed transitions.
- Since v0.2.4, timer expiry and explicit stop persist an OFF intent and issue an explicit OFF command even during a resting phase. The controller waits for 60 seconds of observed OFF state before releasing control. If HEAT reappears or the source becomes unavailable, confirmation restarts and OFF retries are limited to one per 45 seconds. A restart during confirmation reasserts OFF. An explicit heating request through the virtual controller can supersede the stop. The observed HA state is not proof of physical valve operation.
- An unexpected mode reversal after a matched state initiates a passive check for up to 60 seconds. The original deadline and cycle anchor are preserved if the source recovers in the same phase (including the expected setpoint in a HEAT window); no commands are sent during the check. The status is `checking_override`.
- Persistent or unresolved conflicts at a phase boundary release control rather than automatically turn heating back on. Even a cached mismatch that cannot be confirmed with another report is treated conservatively. A source conflict is not proof of manual control; `override_reason` and HA logs describe why control was released. An outstanding check is persisted across reloads (the observation interval restarts). Explicit heating requests can take over; explicit stop and timer expiry take precedence.
- A source temperature-only edit still follows the existing setpoint-adoption rule. Changes during command delays or transition boundaries may not be distinguishable. To reliably stop a managed program, use its virtual climate Off or Stop heating; an already-off source during a rest period may not change state.
- An acknowledged HA state may be optimistic. Verify actual operation during initial tests.
- Test one room while present before wider use. Stop heating and verify the source is off before unloading or removing this integration.

See the [Korean guide](README.ko.md) for detailed migration, recovery and field validation steps.

## Development

```sh
python -m unittest discover -s tests -v
python -m compileall -q custom_components
# Optional browser tests
python -m pip install playwright==1.62.0
python -m playwright install chromium
python tests/frontend_browser.py
```

- `scheduler.py`: pure timing and policy logic.
- `controller.py`: state reconciliation, serialized commands, persistence and retries.
- `climate.py`, `number.py`, `select.py`, `switch.py`, `sensor.py`, `button.py`: Home Assistant entities.
- `config_flow.py`: configuration and source validation.
- `presentation.py`: state pictures only.
- `frontend/heating-controller-card.js`: optional UI only, no scheduling policy.
- `tests/`: scheduler and mocked HA controller tests.

See [CHANGELOG](CHANGELOG.md). Please report issues with redacted logs and the HA and integration versions, without private entity IDs, credentials or installation details.

License: [MIT](LICENSE).
