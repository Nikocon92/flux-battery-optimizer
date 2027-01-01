# Contributing

Thank you for improving Flux Battery Optimizer.

## Safety first

Battery controls affect mains-connected equipment. Changes that write to an inverter
must remain fail-safe, advisory-first, bounded by configured hardware limits, and must
never bypass BMS, inverter, installer, DNO, or manufacturer protections.

Do not include credentials, API tokens, addresses, serial numbers, account numbers, or
unredacted Home Assistant diagnostics in issues, tests, or commits.

## Development

The optimisation and learning core has no third-party runtime dependencies:

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q custom_components tests
```

Before submitting a change:

1. Add a regression test for every behavioural change.
2. Run the complete test suite and compile check.
3. Validate every JSON file.
4. Update `README.md` and `CHANGELOG.md` when behaviour or configuration changes.
5. Keep new execution features disabled by default until commissioned safely.

## Pull requests

Describe:

- the energy-management problem;
- the expected schedule or control behaviour;
- relevant entity units and interval formats;
- safety implications and failure behaviour;
- tests performed in advisory mode and, if applicable, on real hardware.

Do not claim compatibility with an inverter or tariff without reproducible evidence.
