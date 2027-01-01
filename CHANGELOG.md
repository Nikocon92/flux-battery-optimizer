# Changelog

All notable changes are documented here. Versions follow semantic versioning.

## [0.2.5] - 2027-01-01

### Fixed

- Restored **Configure** on current Home Assistant releases by using the
  Home Assistant-injected options-flow config entry instead of assigning the
  now read-only `OptionsFlow.config_entry` property.
- Entity and planner forms now pre-populate the complete saved configuration,
  retain submitted values when validation fails, and save entity data, options,
  and a changed entry title together only after the final valid submission.
- Options-flow validation messages now have native English translations.

### Tests

- Added deterministic Home Assistant API stubs covering options-flow creation,
  pre-population, validation, deferred persistence, optional values, title
  updates, and the single-listener reload path without adding Home Assistant as
  a CI dependency.

## [0.2.4] - 2027-01-01

### Added

- Day-ahead optimisation at 16:00 in Home Assistant local time.
- Final pre-window replan at 01:30 by default.
- Half-hour dynamic-programming battery schedule using load, solar, import price,
  export price, SoC, battery power limits, efficiency, and reserve constraints.
- Recorder-based weekday and weekend load learning.
- Recurring-device event learning for up to 30 power sensors, including expected
  uses per day, start-time distribution, duration, and energy per event.
- Advisory-first Home Assistant sensors, services, diagnostics, and dashboard example.
- Generic service mappings for target SoC, grid charge, operating mode, and charge power.
- Command readback, runtime override detection, and execution interlock.

### Safety

- Execution is disabled by default.
- Grid-supplied battery charging is restricted to the configured cheap window.
- Hard reserve is never reduced.
- Deliberate battery export is advisory-only and disabled by default.
- Missing, stale, rejected, or overridden critical controls prevent further writes.
- Anker protections remain authoritative; the integration does not fight device overrides.

### Fixed

- Multiple same-day events, such as three electric showers, now contribute their
  full expected daily event count.
- Zero-event days dilute expected event counts correctly.
- Under-threshold monitored devices remain represented by aggregate household load.
- Export-price input is optional; absent export pricing is treated as zero.
- The reported cheap-window summary uses the next charging window only.

## [0.1.0] - 2027-01-01

- Initial advisory optimiser prototype.

[0.2.5]: https://github.com/Nikocon92/flux-battery-optimizer/compare/v0.2.4...main
[0.2.4]: https://github.com/Nikocon92/flux-battery-optimizer/releases/tag/v0.2.4
[0.1.0]: https://github.com/Nikocon92/flux-battery-optimizer/releases/tag/v0.1.0
