# Changelog

## Unreleased

- Fixed a shutdown timer race: cancelling at or after its deadline now preserves the shutdown intent, even when the next reconciliation has not run yet.
- Added regression tests for deadline boundaries, cyclic restart prevention, and persistence while the source is unavailable.

## v0.1.4 — Initial public preview

- Public repository documentation and HACS metadata.
- Added MIT license, English/Korean documentation and CI validation.
- No heating policy or entity ID changes from v0.1.3.
- Unit tests and mocked HA tests; real HA upgrade, HACS install and end-to-end heating tests pending.

## v0.1.3

- Added state-aware virtual climate pictures for off, heat, cyclic heat and cyclic rest.
- No change to heating policy or stored entity configuration.

## v0.1.2

- Added local integration brand assets.

## v0.1.1

- Default cycle: 60 min total, 10 min heating window.
- Shutdown timer duration expressed in hours, with half-hour increments.
- Preserved existing entity IDs and active deadlines.

## v0.1.0

- Initial virtual heating helper with normal/cyclic presets, shutdown timer,
  persistence, state reconciliation, stop button and status sensors.
