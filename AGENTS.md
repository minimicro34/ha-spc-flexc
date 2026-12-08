# Agent instructions

## Project context

SPC FlexC is a Home Assistant integration for SPC alarm panels, including a bundled Lovelace card.

Before making changes, read:

- `MEMORY.md`
- `README.md`
- `CONTRIBUTING.md`
- `CHANGELOG.md`
- `SECURITY.md`

Treat the current implementation and tests as the source of truth for implemented behavior.

## Safety and development

- Treat the SPC panel as a real security system.
- Prefer read-only investigation before changing behavior.
- Never send commands to real hardware without explicit authorization.
- Never blindly replay state-changing commands after an uncertain outcome.
- Preserve capability checks, arming prechecks and resulting-state verification.
- Do not invent meanings for undocumented fields or unknown hardware.
- Keep physical detector states, faults and historical events distinct.
- Preserve entity identities, user configuration and backward compatibility.
- Keep asynchronous operations non-blocking.
- Keep translations synchronized.

## Confidentiality

- Do not publish proprietary source material, non-public technical research or reverse-engineering artifacts.
- Do not copy private research notes into public documentation, tests, commits, issues or pull requests.
- Use synthetic or appropriately sanitized test data.
- Never expose credentials, encryption keys, PINs, personal information or private installation details.
- Obtain maintainer approval before publishing additional protocol documentation.

## Frontend

The canonical card sources are maintained under `frontend/src/`.

Never edit the generated JavaScript distribution directly.

Rebuild and validate the distribution after source changes. Commit source and generated changes together.

Preserve resource registration, cache busting, translations and migration from the former standalone card.

The integration and its bundled card share one release process.

## Validation

Run both:

```sh
make check
make coverage
```

The minimum Python coverage threshold is 80%.

For frontend changes, also follow the build and validation procedure in `CONTRIBUTING.md`.

Distinguish automated tests from real-panel validation. Never claim hardware validation that has not occurred.

## GitHub and releases

- Use dedicated branches and pull requests.
- Keep unrelated functional and documentation changes separate.
- Wait for all applicable CI, Hassfest and HACS checks before merging.
- Use squash merges and automatic branch deletion.
- Preserve the existing Signed release workflow, GPG signing and release-note conventions.
- Do not publish releases or modify repository settings without maintainer approval.

## Knowledge maintenance

Record significant, publishable technical decisions and verified observations in `MEMORY.md`.

Keep private research separate from public repository documentation.

Avoid duplicating existing documentation.

Keep the documentation roles distinct:

- `AGENTS.md`: persistent instructions for agents.
- `MEMORY.md`: manually maintained technical decisions, verified observations, constraints and open investigations.
- [`COMPATIBILITY.md`](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md): automatically generated compatibility history on the dedicated `compatibility-report` branch.

Before claiming automated compatibility with a Home Assistant version, consult the report and corresponding GitHub Actions results, including the tested commit and actual test execution. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. A skipped run is not a new validation; automated tests do not establish hardware validation. Compatibility reports include non-blocking Python line coverage of the integration. Compare equivalent test suites on the same commit across HA versions. Normal CI coverage thresholds remain authoritative.

Do not duplicate changing compatibility results, test counts or measured coverage in `MEMORY.md` or `AGENTS.md`. Preserve lasting technical findings and required coverage thresholds. Do not manually edit the generated compatibility report. Monitoring remains read-only.
