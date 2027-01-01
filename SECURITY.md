# Security and safety policy

## Reporting

While this repository is private, report security or unsafe-control findings directly
to the repository owner through GitHub. Do not publish exploitable details in a general
issue. A private vulnerability-reporting route can be enabled before public release.

Never submit credentials, Home Assistant tokens, Octopus account details, precise home
location, inverter serial numbers, or unredacted diagnostics.

## Supported version

Only the latest tagged version receives fixes during private commissioning.

## Immediate response to unsafe behaviour

1. Disable Flux Battery Optimizer execution or remove the integration.
2. Return the inverter to its manufacturer-supported normal mode.
3. Preserve logs and redacted diagnostics.
4. Confirm BMS, backup reserve, calibration, and installer protections remain active.
5. Report the issue before re-enabling automated control.

This software must not be used to bypass manufacturer, installer, electrical, DNO, or
tariff restrictions.
