# Technical memory

This document records public implementation constraints, technical decisions and known limitations.

## State management

SPC is authoritative for alarm and equipment states. Home Assistant and the bundled card must reflect those states rather than assume that a requested action succeeded.

Keep the following concepts independent:

- Physical detector state.
- Tamper and trouble conditions.
- Inhibition and isolation.
- Current alarm state.
- Historical event observations.

A normal detector state must not automatically clear an independent latched fault.

Historical event classifications must not be interpreted as persistent alarm states.

Missing optional information must not be interpreted as proof that hardware is absent or that a fault has cleared.

## Command safety

Preserve the existing capability checks, arming prechecks and resulting-state verification.

Global arming coordinates individual area operations and is not atomic.

A communication timeout does not establish whether a command was executed.

Never blindly replay a state-changing command.

Review the current implementation and regression tests before modifying command recovery behavior.

## Hardware compatibility

Panel models, firmware versions and installed peripherals differ.

Do not assign unsupported meanings to unknown hardware or undocumented fields.

Use generic device identification when reliable identification is unavailable.

Maintain a clear distinction between implemented support, automated regression coverage and real-panel validation.

## Frontend architecture

The bundled card is maintained in this repository.

- Canonical sources: `frontend/src/`.
- Build configuration: `frontend/scripts/`.
- Generated distribution: `custom_components/spc_flexc/www/ha-spc-flexc-card.js`.

The former standalone card repository is historical.

Preserve idempotent resource registration, migration compatibility and cache busting.

Avoid recreating stable DOM elements during routine Home Assistant state updates. Preserve navigation and horizontal scroll position.

Responsive layouts must use the available card width.

## Panel journals

Panel journal access is administrator-only.

Journal reads are explicit user operations, not automatic dashboard polling.

Preserve backend authorization, per-panel isolation and existing concurrency restrictions.

Journal results must not be persisted in browser storage or Home Assistant entities.

Panel-provided text may contain sensitive information even when structured fields have been sanitized.

## Diagnostics and privacy

The diagnostics export uses aggregate information rather than raw event payloads.

Preserve this privacy boundary when adding diagnostic fields.

Review diagnostic exports, screenshots, logs and test fixtures before publication.

Private technical research and non-public source material must remain outside the public repository.

## Ethernet traffic diagnostics

Four optional, disabled-by-default diagnostic entities share a read-only Ethernet counter snapshot. Polling is tied to enabled entities and the existing coordinator operation lock, with a nominal five-minute interval. A transport failure before the read invalidates the snapshot; unsupported replies are scoped to the session that answered. Counter resets after panel restart were observed on SPC4300 firmware 3.14.1; rollover width remains unconfirmed and statistics may miss increments at rollover. The card displays existing panel-scoped entity states only, using registry unique IDs rather than localized names. It does not activate entities or request extra panel reads.

## Validation

`make check` includes Python validation and bundled card regression tests.

`make coverage` is separate and must also pass.

The minimum coverage threshold is 80%.

Real-panel validation remains necessary for hardware-dependent behavior and security-sensitive changes.

## Documentation maintenance

The README and CONTRIBUTING documentation currently describe command retry constraints differently.

Reconcile these descriptions against the current implementation and regression tests before changing command recovery behavior.

The existing `docs/EVENT_TABLE.md` remains the reference for published event documentation.

Additional protocol documentation requires explicit maintainer approval.

## Release continuity

Preserve the existing signed release process and GPG signing.

The integration and bundled card are released together.

Wait for all applicable pull request checks before merging, including documentation-only changes.

## Home Assistant compatibility

Use the official `pytest-homeassistant` plugin with Python 3.14.
Voluptuous schemas remain in use; targeted typing exceptions accommodate HA 2026.12 schema annotations without changing validation behavior. External warnings from HA HTTP server and backoff remain visible.
Automated compatibility tests validate the selected Home Assistant environments; the supported minimum is an explicit maintainer policy. These tests do not replace real-hardware validation or prove that untested older versions are incompatible.

## Automated compatibility reporting

Daily compatibility discovery runs at 06:30 UTC for Stable, Previous, Beta, a fixed Minimum and conditional Baseline. The supported minimum is Home Assistant 2026.11.0, validated by the Minimum channel; this is a support policy, not proof that earlier versions are incompatible. Scheduled tests are conditional on available matching environments and previous successful tests for the current commit. Manual and applicable PR runs remain supported.

The automated [COMPATIBILITY.md](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md) history on the dedicated branch records tested commits, HA/plugin versions, statuses and available JUnit counts. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. Compatibility reports include non-blocking Python line coverage of the integration. Compare equivalent test suites on the same commit across HA versions. Normal CI coverage thresholds remain authoritative. Consult the corresponding CI runs for current results and coverage; do not duplicate changing figures here.

Maintain this file manually for technical decisions, implementation constraints and hardware validation. Monitoring remains read-only.
