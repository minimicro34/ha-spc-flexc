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

- Respect third-party intellectual property rights and applicable legal and licensing requirements.
- Do not publish proprietary source material, confidential technical information or unauthorized third-party materials.
- Limit technical investigations to legitimate interoperability and compatibility purposes.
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

The minimum Python coverage threshold is 90%.

For frontend changes, also follow the build and validation procedure in `CONTRIBUTING.md`.

Distinguish automated tests from real-panel validation. Never claim hardware validation that has not occurred.

## Home Assistant compatibility policy

- The maintainer defines the supported minimum, currently Home Assistant 2026.11.0. Keep the fixed Minimum channel, `hacs.json` and user-facing documentation aligned; changing the support policy requires maintainer approval. Older versions outside the policy are not thereby proven incompatible.
- Stable tracks the latest stable release; Previous tracks the latest stable release of the preceding monthly series; Beta tracks the next published prerelease of a later monthly series. Baseline is the newest discovered matching stable pair, added conditionally when it is not already a target.
- Use matching Home Assistant and official `pytest-homeassistant` versions on Python 3.14. Normal CI uses Python 3.14 and Node.js 24.
- Compatibility discovery runs daily according to the schedule defined in `.github/workflows/compatibility.yml`. The workflow also supports manual dispatch and runs on pull requests that change the compatibility workflow. Manual and applicable PR runs execute the available matrix. Scheduled runs may skip tests when all available channel/HA targets have previously passed actual Python compatibility tests on the same commit. This does not verify the identity of every installed dependency.
- Consult the generated report and corresponding Actions jobs before claiming compatibility; verify the tested commit, versions and actual test execution. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. A skipped run is not a new successful validation.
- Matrix Python line coverage is informative, not a blocking threshold. Compare equivalent test suites and coverage scopes on the same commit; normal CI coverage gates remain authoritative.
- Preserve meaningful tests and keep warnings visible. Known external dependency warnings do not by themselves invalidate passing tests; investigate new or materially worsening warnings. Do not weaken tests or suppress warnings merely to obtain a passing CI.
- Automated compatibility, maintainer support policy and real-hardware validation are distinct. Never infer hardware validation from automated tests.

## GitHub and releases

- Use dedicated branches and focused pull requests targeting `main`. Keep unrelated changes separate.
- Make changes and merge only within the explicitly approved scope; obtain maintainer approval before expanding it. Verify the diff and exact latest PR head; wait for every applicable CI, Compatibility, Hassfest and HACS check to complete successfully, including documentation-only PRs. Do not treat unavailable matrix targets as tested.
- Use squash merges and preserve automatic branch deletion. Verify the resulting default-branch CI and branch deletion after merging.
- Preserve the existing Signed release workflow, GPG signing, permitted release branches, version/tag formats and release-note conventions. Follow the repository-specific release procedure; verify manifest, tag, changelog and validation requirements.
- A dry-run is mandatory when changing the signing or publication process. It is not mandatory for each release when the signed workflow is unchanged and already performs all necessary validation.
- Internal CI or documentation changes do not automatically require a new version. Do not publish releases or modify repository settings without maintainer approval.

## Knowledge maintenance

- `AGENTS.md`: persistent agent instructions and project rules.
- `MEMORY.md`: manually maintained technical decisions, verified observations, constraints and open investigations. Update it when significant publishable technical knowledge changes; record evidence and uncertainty. Preserve project-specific knowledge without duplicating the README, changelog, source code or contribution procedures.
- `CONTRIBUTING.md`: operational development, validation and release procedures.
- [`COMPATIBILITY.md`](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md): automatically generated compatibility history on the dedicated `compatibility-report` branch, including tested commits, environment versions, statuses, available JUnit counts and measured coverage.

Do not copy changing CI results, test counts or measured coverage into AGENTS.md or MEMORY.md. Preserve historical technical evidence and required thresholds. Do not manually edit the generated compatibility report. Monitoring remains read-only.

Keep private research separate from public repository documentation.
