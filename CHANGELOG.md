# Changelog

## v0.2.4 — Confirm shutdown across cycle boundaries

- Prioritize timer expiry before HEAT commands and after long-running service calls.
- Persist OFF intent for timer expiry and explicit stop, even if the source already reports OFF. Require 60 seconds of observed OFF before releasing control; retry on reversal or source recovery at a bounded 45-second interval. Restore pending shutdown on reload.
- Add regression coverage for expiry just after a matched next heating window, simultaneous phase/timer boundaries, delayed HEAT, unconfirmed commands, restart and unavailable source. No entity ID or dashboard configuration changes. Real COMMAX valve behavior still requires field testing.

## v0.2.3 — Restore persistent dashboard card resources

- Register the card in the actual Lovelace storage resource collection instead of the global frontend extra-module list. Recreate a missing resource and update an existing relative module in place with the installed version.
- Keep the resource across helper reloads and only remove exact duplicate relative modules after the current resource is present. Do not edit YAML or dashboards; YAML resources remain manually managed.
- Add regression tests for missing resources, updates, repeated setup, failure recovery and preservation of unrelated resources. No heating control or entity ID changes. Live HA frontend validation is still required.

## v0.2.2 — Tolerate transient source mode conflicts

- Observe unexpected reversals of an already matched source mode for up to 60 seconds before releasing control. Preserve the active deadline and cycle anchor if the expected mode returns; do not send commands while checking.
- Prioritize explicit stop and shutdown expiry over the check. If a conflict persists or a cycle boundary is reached while it is unresolved, release control conservatively rather than automatically reheat. Persist an outstanding check across reloads.
- Expose a checking status, conflict reason and diagnostics; a source conflict is not proof of manual control. Add regression tests for a COMMAX-like OFF → HEAT → OFF state rollback, external OFF, restart, unavailable source and deadline/phase boundaries.
- No entity ID changes. The reported incident is reproduced with mocked state changes; live COMMAX validation is still required.

## v0.2.1 — Automatic dashboard module registration

- Register the bundled card through HA frontend APIs when the first virtual heating helper loads; remove the registration after the last helper unloads.
- Use the installed manifest version for cache refresh after upgrades.
- Migrate exact relative legacy UI module resources after registering the replacement; preserve other resources and dashboard configurations. Leave explicit YAML resources untouched.
- No changes to heating policies, timers, entity IDs, or card controls. Added mocked lifecycle and migration regression tests.

## v0.2.0 — Dashboard and optional voice controls

- Added an optional mobile-friendly Lovelace card with temperature, heating mode, cycle settings, phase, shutdown timer and scheduled deadline.
- Added opt-in select entities for Google Home and other supported voice assistants. Existing climate, number and switch entities remain authoritative.
- The card discovers sibling controls from the virtual climate registry mapping, including renamed entities. No automatic dashboard modifications.
- Added browser smoke tests for layout, state display and service requests; real HA frontend and Google Home verification remain pending.

## v0.1.5 — Timer reliability and usability

- Fixed a shutdown timer race: cancelling at or after its deadline now preserves the shutdown intent, even when the next reconciliation has not run yet.
- Added regression tests for deadline boundaries, cyclic restart prevention, and persistence while the source is unavailable.
- Translated entity names and enum states (English/Korean); preserved entity IDs and raw state codes.
- Added a scheduled shutdown timestamp and categorized controller status as diagnostic. Kept the stop button for offline shutdown requests.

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
