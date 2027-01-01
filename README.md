# Flux Battery Optimizer for Home Assistant

An explainable, advisory-first custom integration for day-ahead scheduling of a home battery on Octopus Flux. The defaults suit a 21 kWh Anker SOLIX system with an 8 kW inverter, a 5% reserve, approximately 90% round-trip efficiency, and a 02:00–05:00 cheap window, but every physical and tariff setting is configurable.

## Safety model

**The integration starts in advisory-only mode.** It never writes to an entity until the user explicitly disables advisory mode in integration options or calls:

```yaml
service: flux_battery_optimizer.set_advisory_mode
data:
  advisory: false
```

Execution is fail-safe:

- missing, unavailable, non-numeric, or stale required entities prevent all writes;
- a plan older than 90 minutes is not applied;
- a plan is only applied inside the configured cheap window;
- target SoC and power are clamped to configured limits;
- the effective reserve is the higher of the configured reserve and live hard-minimum SoC;
- the integration never writes the minimum-SoC entity and therefore never lowers the hard reserve;
- writes are limited to the configured maximum/target SoC, grid-charge, optional operating-mode, and optional charge-power entities;
- every control service and value field is configurable rather than tied to a vendor domain;
- each command is read back after a configurable delay; a mismatch, unavailable entity, or later device-side override trips a runtime execution interlock and returns the integration to advisory behavior;
- every optimization, refusal, mode change, application, and restoration is logged;
- previous control values are captured before cheap-window execution and restored at window end.

Treat execution as experimental until the advisory plan has been observed against your installation for several days.

## What it does

- Runs the main optimization daily at **16:00 in Home Assistant's local time**.
- Runs a final configurable replan before the cheap window (default **01:30**).
- Uses 30-minute simulation slots over the next 36 hours.
- Allows grid-supplied battery charging only during the configured cheap window; solar-surplus charging remains available outside it.
- Prevents deliberate battery export by default, while leaving natural PV-surplus export intact.
- Learns separate weekday and weekend gross-load profiles from Recorder history.
- Detects recurring monitored-device events using on/off power-threshold hysteresis and exposes probability of any event, expected daily event count, start-slot distribution, duration, and energy in diagnostics.
- Minimizes import cost minus export credit while enforcing capacity, reserve, charge/discharge power, and separate charge/discharge efficiency constraints.
- Produces recommendation sensors and an auditable JSON schedule.
- In execution mode, applies the target at cheap-window start and restores configured controls at cheap-window end.

The optimizer is deterministic dynamic programming over 0.25 kWh battery-energy states. Positive schedule `battery_ac_kwh` is discharge; negative is charge.

## Installation

### Manual

1. In this repository, locate `custom_components/flux_battery_optimizer`.
2. Copy that entire directory to `<home-assistant-config>/custom_components/flux_battery_optimizer`.
3. Verify this file exists:
   `<home-assistant-config>/custom_components/flux_battery_optimizer/manifest.json`.
4. Restart Home Assistant.
5. Open **Settings → Devices & services → Add integration**.
6. Search for **Flux Battery Optimizer** and complete the two-step form.
7. Leave **Enable control execution** off for initial commissioning.

### HACS custom repository

After publishing this project at a Git URL:

1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add the repository URL with category **Integration**.
3. Install **Flux Battery Optimizer**, restart Home Assistant, then add it from **Settings → Devices & services**.

No third-party Python runtime packages are required beyond Home Assistant.

### Updating

To update an existing installation to **0.2.5**:

- **HACS:** open the integration in HACS, install the 0.2.5 update, and restart
  Home Assistant when prompted.
- **Manual:** replace the complete
  `<home-assistant-config>/custom_components/flux_battery_optimizer` directory
  with the directory from this version, then restart Home Assistant.

Your existing config entry, entities, and planner options are preserved; do not
remove and re-add the integration. After Home Assistant restarts, verify that
the integration reports version 0.2.5, then open **Settings → Devices & services
→ Flux Battery Optimizer → Configure**. Review both steps and submit the second
step to save and reload the integration. If a browser still shows the old form,
refresh the Home Assistant frontend once after the restart.

## Anker SOLIX XE

For SOLIX XE and XE AC systems, use Anker's official Home Assistant integration: [`anker-charging/ha-anker-solix-official`](https://github.com/anker-charging/ha-anker-solix-official). It supports local Modbus TCP control, operating-mode switching, power setpoints, output control, and approximately five-second telemetry. **Third-Party Controlled** mode gives Home Assistant command priority; enter that mode through the official integration according to Anker's instructions before enabling this optimizer's execution mode.

Configure this optimizer against the entities and services actually exposed by the official integration. The default mappings use standard Home Assistant `number`, `switch`, and `select` services, but every `domain.service` name and payload field can be changed in integration options. Existing unofficial X1-specific workarounds are not required for XE.

Anker protective and maintenance features remain authoritative. Backup SOC, SOC Calibration, Fast Charging, and Storm Guard can override third-party commands. The optimizer detects a rejected, stale, or later-overridden command by reading the entity back after the configured telemetry delay and checking active controls every minute. It then interlocks further execution and reports `control_fault` on the output sensors. It does **not** repeatedly fight the device or automatically disable protective functions. Review the Anker state and logs, then explicitly enable execution again after the condition is understood.

## Entity requirements

| Input | Required | Expected form |
|---|---:|---|
| Gross house load | Yes | Power sensor in W or kW. Must represent gross consumption rather than net grid power. Recorder history must be enabled for learning. |
| Battery SoC | Yes | Numeric percentage sensor. |
| Octopus import price | Yes | Numeric current state plus optional interval-list attribute. |
| Octopus export price | Optional | Same unit and format as import price. If omitted or unavailable, export is valued at zero and export-price interval coverage is zero. This supports self-consumption and zero-export installations. |
| Solar forecast | Recommended | One or more entities with a list attribute named `forecast`, `forecasts`, `data`, `rates`, `all_rates`, or `prices`. Rows need a timestamp and energy or power estimate. |
| PV power | Optional | W or kW sensor; used as a current fallback when no interval forecast is available. |
| PV energy | Optional | Wh or kWh sensor, retained for diagnostics/configuration. |
| Grid power | Optional | W or kW sensor, retained for diagnostics/configuration. |
| Battery power | Optional | W or kW sensor, retained for diagnostics/configuration. |
| Hard minimum SoC | Required for safe execution | `number` entity. Read only; never written. |
| Maximum/target SoC | Required for execution | `number` entity written with the recommended 05:00 target. |
| Grid-charge enable | Required for execution | `switch` or `input_boolean`. |
| Operating mode | Optional | `select` or `input_select`; charge and normal option strings are configurable. |
| Charge-power setpoint | Optional | Numeric entity for systems such as SOLIX XE that expose a requested charge-power control. It is clamped to the configured inverter limit. |
| Monitored devices | Optional | Up to 30 power sensors in W or kW, such as an electric shower. |

The entity domains above describe the defaults, not a hard restriction. For vendor-specific controls, set the matching service and payload-field options. For example, a target entity may use `number.set_value` with field `value`, while an official integration may expose a vendor service with a different field name.

### Supported interval-row fields

- Timestamp: `start`, `from`, `valid_from`, `period_start`, `datetime`, or `time`.
- Price: `value`, `price`, `rate`, `unit_rate`, or `cost`.
- Solar energy: `energy`, `energy_kwh`, or `wh_period`.
- Solar power: `pv_estimate`, `power`, `power_kw`, or `estimate`.

If a configured price entity has no recognized interval rows, its current numeric state is repeated across the horizon and confidence is reduced. The import-price entity is required. An absent or unavailable optional export-price entity uses a zero export value and zero export interval coverage rather than blocking optimization. Prices are intentionally not converted: when both are configured, import and export values must use the same unit (for example GBP/kWh or p/kWh). Cost sensors therefore report **tariff units**.

## Configuration defaults

| Setting | Default |
|---|---:|
| Capacity | 21 kWh |
| Planner reserve | 5% |
| Maximum charge/discharge power | 8 kW / 8 kW |
| Charge/discharge efficiency | 0.948683 / 0.948683 (90% round trip) |
| Cheap window | 02:00–05:00 |
| Final replan | 01:30 |
| Recorder history | 28 days |
| Maximum entity age for execution | 360 minutes |
| Command verification delay | 15 seconds |
| Numeric command tolerance | 0.2 |
| Device event thresholds | 2.0 kW on / 1.0 kW off |
| Execution | Disabled |
| Advisory battery-export planning | Disabled |

Entities and planner options can be changed from **Settings → Devices & services → Flux Battery Optimizer → Configure**. The two-step form pre-populates the complete saved configuration and does not persist the first step by itself. A valid final submission saves both steps, updates the config-entry title when the name changes, and uses the existing update listener to reload the integration and reschedule its local-time callbacks. A separate **Reconfigure** flow is intentionally not exposed because it would duplicate the same settings beside **Configure**.

## Output entities

- Recommended 05:00 target SoC
- Required cheap-window import (kWh)
- Average cheap-window charge power (kW)
- Required/peak charge power (kW)
- Forecast minimum SoC
- Expected import cost
- Expected export credit
- Expected net cost
- Plan confidence
- Schedule JSON

The schedule sensor state is a compact JSON status (`slots` and `advisory`) that stays within Home Assistant's state-size limit. Its `schedule_json` attribute contains the complete JSON document, including summary and explanations; its `schedule` attribute contains directly usable rows.

## Services

### Recalculate immediately

```yaml
service: flux_battery_optimizer.optimize_now
```

With multiple entries, include `config_entry_id`.

### Enable or disable advisory mode

```yaml
service: flux_battery_optimizer.set_advisory_mode
data:
  advisory: true
```

Set `advisory: false` only after commissioning. This persists the execution option.

### Apply the current plan

```yaml
service: flux_battery_optimizer.apply_plan
```

This service still performs every safety check and refuses to write outside the cheap window. The normal scheduler invokes the same method at cheap-window start when execution is enabled.

After applying a plan, each commanded entity must report the requested value within the verification delay. Active controls are checked every minute. A mismatch sets the integration's runtime interlock; calling `set_advisory_mode` with `advisory: false` is the explicit acknowledgement that clears the interlock after the underlying condition has been reviewed.

Execution applies one overnight target and optional charge-power setpoint for the cheap window. At the configured window end it disables grid charging, restores the prior target/power values, and selects the configured normal self-consumption mode. It does not issue per-slot daytime dispatch commands.

`Allow advisory battery-export planning` permits the optimizer to show profitable battery-export actions and their expected credits. Those actions are **schedule analysis only**: this integration has no per-slot forced-export control. Enabling that option therefore keeps the plan advisory-only and blocks `apply_plan`. Natural PV-surplus export does not require this option.

## Dashboard

Copy `examples/dashboard.yaml` into a dashboard raw configuration or adapt the cards. Home Assistant may generate different entity IDs, so replace every example ID with the actual entity shown in **Developer Tools → States**.

## Recorder learning details

For each local half-hour, the integration averages valid gross-load power samples and converts them to kWh. Weekday and weekend profiles are learned separately. Confidence combines history-day coverage, slot coverage, variability, solar-forecast coverage, and tariff-interval coverage.

Each monitored device is processed independently with hysteresis:

1. event starts at or above the on threshold;
2. it stays active until power falls to or below the off threshold;
3. gaps over 10 minutes split events;
4. trapezoidal integration estimates event energy;
5. events produce weekday/weekend probability of any event, expected event count per observed day (including zero-event days), start-slot distributions, mean duration, and mean energy.

Power from monitored devices with detected events is subtracted slot-by-slot from gross history to form the base profile. Forecast event energy is `expected daily event count × mean event energy`, distributed by learned start slots and duration. This handles devices used several times per day—for example, three shower events contribute roughly three mean-event energies on a day type where the learned count is three. Zero-event observed days reduce the expected count. This adds expected energy back without double counting it in the gross baseline.

The global event thresholds are intended for event-like, typically high-power devices such as electric showers. A monitored device is subtracted from the aggregate baseline only when at least one event is detected and can be added back statistically. Lower-power or steady devices below the on threshold remain embedded in the aggregate gross-load profile, so monitoring them does not reduce the forecast. Lower the configured thresholds if such a device should instead be modeled as discrete events.

## Development and verification

The optimization and learning core is pure Python and deliberately isolated under `core/`.

```bash
cd ha-flux-battery-optimizer
python3 -m unittest discover -s tests -v
python3 -m compileall -q custom_components tests
```

The tests include the remembered representative 48-slot load shape: 21.0705 kWh/day total, 1.8777 kWh in the six cheap slots, and 19.1928 kWh outside them. Those values are test fixtures only, not runtime defaults.

## Known limitations

- The integration does not call an Octopus API directly; it consumes Home Assistant price entities.
- Export pricing is optional. Without it, the optimizer assumes exported energy has zero financial value, which is suitable for self-consumption or zero-export planning but will not estimate export revenue.
- Forecast formats vary by integration. Unrecognized fields fall back conservatively and reduce confidence.
- The planner uses expected load/solar values rather than probabilistic scenarios.
- Grid-supplied battery charging is intentionally constrained to the configured cheap window so the mathematical plan matches the available execution path.
- Execution controls the overnight target and then returns the system to normal self-consumption; it does not automatically execute per-slot battery-export actions.
- Application-time freshness checks cover only critical live telemetry and controls (battery SoC, hard min/max SoC, grid-charge control, and optional mode/power controls). Price, solar, load-history, and monitored-device freshness are represented by the freshly generated plan and its confidence rather than blocking an otherwise safe application.
- Home Assistant integration loading itself requires a real Home Assistant environment; only the isolated core is tested without Home Assistant.

## License

MIT
