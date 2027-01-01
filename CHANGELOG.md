# Changelog

All notable changes are documented here. Versions follow semantic versioning.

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

[0.2.4]: https://github.com/OWNER/flux-battery-optimizer/releases/tag/v0.2.4
[0.1.0]: https://github.com/OWNER/flux-battery-optimizer/releases/tag/v0.1.0
