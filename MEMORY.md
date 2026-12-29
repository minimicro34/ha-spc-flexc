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

Periodic panel reads and real-time FlexC publishing are independent. Home Assistant's standard `async_set_updated_data` resets its refresh deadline; publishing an in-place change to a healthy coordinator must notify listeners without resetting that deadline. Retain the standard lifecycle for initial data, recovery, and replacement data. The card overview prefers known live binary states for 13 panel system conditions, with fallback for missing or unknown/unavailable entities. The detailed snapshot remains an independent timestamped observation. Keep controller RF jamming separate from the existing event-driven X-BUS RF entity. Four system conditions (failed communication, code tamper, Ethernet link and network fault) remain snapshot-only: the first three lack established matching active/restore transitions, and network loss may interrupt event delivery. Do not equate transport connectivity, ATP/ATS status or latched alerts with these active conditions; network event support requires reconnect reconciliation. Modem 1 and 2 fault/line states remain separate from SYSALERT. Keep existing modem 1 IDs and empty-alert fallback; modem 2 is unknown until its individual state is observed. An empty alert reply must not overwrite a newer modem event received during the read, and a clear fault does not establish hardware presence. New fault mappings are based on the existing public event table and are not individually hardware-validated.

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

An optional, locally configured custom IV may extend the existing automatic AES-CBC IV candidate list. Keep the two existing variants first, validate the full existing SHA-1 check before selecting a candidate, and repeat selection on each TCP session. Never infer a new universal variant from an individual panel, log its value or publish it in diagnostics. Compatibility beyond the previously validated variants remains dependent on real-panel tests. Fixed AES-256 encryption is the supported configuration; automatic key negotiation is not implemented. In [#62](https://github.com/minimicro34/ha-spc-flexc/issues/62), an SPC42 running firmware 4.0.1 returned to the built-in IV after a complete restart. Beta.14 connected with no custom IV; the transient variant could not be reproduced and its origin remains unknown. Full Set, Part Set B and disarming agreed between the global and area entities; Part Set A was disabled on that panel. The custom IV field remains covered by synthetic tests, not by a physical panel requiring it.

## Frontend architecture

The bundled card is maintained in this repository.

- Canonical sources: `frontend/src/`.
- Build configuration: `frontend/scripts/`.
- Generated distribution: `custom_components/spc_flexc/www/ha-spc-flexc-card.js`.

The former standalone card repository is historical.

Preserve idempotent resource registration, migration compatibility and cache busting. The registered resource URL includes a content revision so a beta rebuild can refresh the card without changing its semantic version.

Avoid recreating stable DOM elements during routine Home Assistant state updates. Preserve navigation and horizontal scroll position.

Responsive layouts must use the available card width.

## Localization

In [#15](https://github.com/minimicro34/ha-spc-flexc/issues/15), indigo2gm reported successful AIC1200 use with integration and card 1.2.0 and suggested Italian log terminology improvements. The Italian limit label is now Eventi in both surfaces; the panel sends complete history, while the service limits returned entries and the card limits displayed entries. The API field remains `limit`. The updated wording awaits native-speaker validation.

The integration and bundled card each maintain separate translation dictionaries for English (en), French (fr), Italian (it), Swedish (sv) and German (de). Keep translation keys and substitution placeholders synchronized across all supported languages within each dictionary. The card selects the Home Assistant locale, supports regional variants and falls back to English for unsupported languages.

The initial German terminology review by [Ruffy121](https://github.com/minimicro34/ha-spc-flexc/pull/43#issuecomment-7532386076) distinguishes an isolated status (Abgeschaltet) from the action to isolate (Abschalten). Preserve the distinction between isolation and inhibition, and keep terminology consistent between the bundled card and native Home Assistant translations where contexts match. The existing German labels `state.not_isolated` (Nicht isoliert) and `panel_status.ethernet_link` (Ethernet-Verbindungsalarm) are provisional and intentionally retained pending contextual review in a live Home Assistant dashboard. German real-browser validation is still pending; automated translation parity and formatting checks do not replace native-speaker review. Native panel-provided event texts are not translated by these changes. Keep the English source strings and all five integration translation dictionaries in exact key and placeholder parity; the frontend localization check also enforces parity for all five card dictionaries. Previously missing X-BUS diagnostics, tamper inhibition and zone isolation labels were completed during preparation of 1.2.1-beta.2.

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

Information shared privately by contributors must not be copied, summarized or indirectly disclosed in public repository files, commits, issues, pull requests, discussions or release notes without their explicit consent and maintainer approval. Apply this boundary when transferring context between conversations or updating technical memory; retain only publishable knowledge and general confidentiality rules.

## Ethernet traffic diagnostics

Four raw diagnostic entities share a read-only Ethernet counter snapshot. From beta.3, the four raw, four cumulative and two boot diagnostics default to enabled for new registry entries; existing entity registry choices are not migrated. The existing five-minute conditional poll therefore starts by default on new installations. Polling is tied to enabled entities and the existing coordinator operation lock, with a nominal five-minute interval. A transport failure before the read invalidates the snapshot; unsupported replies are scoped to the session that answered. Counter resets after panel restart were observed on SPC4300 firmware 3.14.1; a 32-bit rollover of transmitted bytes was publicly reported in Discussion #41; the other widths remain unconfirmed and raw statistics may miss increments at rollover. The maintainer confirmed all four counter values and the missing/unavailable/available card states on SPC4300 firmware 3.16.1 using the beta.9 card on iPhone; the beta.10 formatter was subsequently confirmed in French on iPhone, with all four counters increasing between observations. Other languages and automatic unit transitions remain to be checked in a real browser. The card displays existing panel-scoped entity states only, using registry unique IDs rather than localized names. It does not activate entities or request extra panel reads. Format Ethernet counters only in the card: preserve exact packet integers, localize labels and numeric separators, use decimal byte multiples for B/SI states and retain the IEC family for explicitly binary states. Do not assume that Home Assistant always exposes raw bytes or change entity units and Recorder statistics.

Cumulative sensors must remain separate from the original four raw entities. Use a complete baseline, persist counters and timestamps only, and avoid guessing increments over ambiguous gaps or unknown counter widths. A plausible isolated TX bytes rollover can be reconstructed during continuous observation; a simultaneous decrease is a reset heuristic, not proof. Boot diagnostics report the last dated observed event 7000 and time since that event, not guaranteed panel uptime. Do not automatically poll private native journals or assume a connection restart is a panel restart. In beta.4, the ten-minute gap limit discarded even positive counter differences, causing cumulative totals to undercount when successful reads were delayed. Retain all non-negative differences as observed lower bounds, regardless of delay or reconnection; keep the ten-minute and continuous-session restrictions for inferred TX bytes rollovers, and preserve the dated boot and simultaneous-decrease heuristic. Previously discarded increments cannot be recovered automatically from the persisted baseline. Real-panel confirmation of a naturally delayed read remains pending; the beta.6 repair and subsequent beta.7 persistence are independently validated below. On 2026-12-22 at 23:19 CET, the maintainer confirmed that all four cumulative sensors in beta.2 increased after their initial zero baseline on SPC4300 firmware 3.16.1. On 2026-12-22, a deliberate panel reboot on the same firmware with beta.3 confirmed a dated observed boot and elapsed time on the card. The maintainer confirmed that all four cumulative totals survived a Home Assistant restart to install beta.3, and that all four raw counters reset after the subsequent deliberate panel reboot while cumulative totals continued correctly, as evidenced by the before/after observations on 2026-12-22 and 2026-12-23. Physical rollover handling remains to be verified on a real panel. Keep distinct availability indicators for raw and cumulative counters and show observed boot diagnostics next to the clock rather than as network measurements. Format elapsed boot age only in the card, respecting HA duration units; use up to two adjacent localized units without rounding up. Preserve the native seconds sensor and its identity.

## Validation knowledge

Real-panel validation remains necessary for hardware-dependent behavior and security-sensitive changes. Follow the repository-specific validation commands and coverage gate in AGENTS.md and CONTRIBUTING.md.

## Access control validation

Real-panel validation of door position, exit button, commands and last-access persistence has been obtained on SPC5300. A standalone FlexC reconnection and genuine exit-granted/denied events remain to be tested where supported. Automated regression tests do not establish physical hardware behavior. The two provisional German labels and the separate event-localization project are not release blockers.

On 2026-12-20, [@choupfamily](https://github.com/choupfamily) reported real-panel validation on SPC5300 with beta.8 and card 1.1.6: all four controls and DPS/DRS indicators visible, 16 door openings correctly reported, three DRS presses with a release timing consistent with the panel configuration, normal/free mode working, state recovery after HA restart and no Nuki latency regression. Only a genuine keyboard entry updated last access; DRS presses did not produce an exit-granted event. Beta.14 started cleanly; manual clock synchronization corrected +17 s to −1 s. Last access was lost on HA restart. The restart-persistence gap was subsequently fixed in beta.15.

The door implementation originated in [PR #35](https://github.com/minimicro34/ha-spc-flexc/pull/35) by @ToFinToFun. Preserve the separation between door access events, contact state and exit button state. Persist only the latest observed access event ID, receipt timestamp and optional numeric user ID per entry and discovered door. Resolve aliases from current HA options; never retain raw names, credentials or card data in this history. Do not infer access events from DRS or backfill missed events. On 2026-12-20, @choupfamily validated beta.15 on SPC5300: normal, momentary, forced lock and permanent opening all worked from the card; entry granted (3000) and entry denied (3001) displayed configured aliases; last access, alias and timestamp survived a Home Assistant restart. No Nuki responsiveness regression was observed. Do not infer 3002/3003 from DRS; these were not physically observed in this test. Reconnection independently of a Home Assistant restart remains to be verified.

## Panel clock validation

The clock offset is the panel's local wall-clock time minus Home Assistant's local time; it is diagnostic and not a security fault. Automatic correction is explicitly opt-in. The manual clock action is administrator-only, sends one command and reports real read-back or uncertainty; the card must use the selected configuration entry, always confirm, prevent duplicate in-flight requests and never retry or assume success. The card must not enable automatic correction or generate additional polling. The contributor reported real-panel validation on SPC4300 firmware 3.14.1 in [PR #57](https://github.com/minimicro34/ha-spc-flexc/pull/57). On 2026-12-12 the maintainer verified manual synchronization on SPC4300 firmware 3.16.1 with integration 1.1.11-beta.12 and card 1.1.10 in the French iPhone app: −53 s before the command, accepted command with 0 s read-back and sensor display of 0 s. The maintainer also received a time-change SMS and Acre notification. Automatic correction may generate panel-configured notifications and remains opt-in. The clock section should be collapsible with the signed offset in its summary, preserve its expanded state during routine renders and use a distinct orange diagnostic indication rather than alarm red. On 2026-12-20, the maintainer observed automatic correction after enabling the option on SPC4300 firmware 3.16.1 with beta.15: +17 s corrected to 0 s, confirmed by the next diagnostic update. @choupfamily confirmed manual synchronization on SPC5300 with beta.14 (+17 s to −1 s). Further routine periodic automatic correction, panel-local DST behavior and NTP support on other firmware remain under observation. Keep issue #52 open pending further feedback; the maintainer approved stable 1.2.0 preparation without requiring indefinite additional feedback.

## Dedicated hardware test environment

A dedicated SPC hardware test environment is planned, separate from the maintainer's production security installation. Configuration-write experiments, failure recovery scenarios and hardware-dependent regression testing should be performed on this dedicated environment. Its availability and supported hardware must be verified before claiming any test results.

## Future development roadmap

The agreed development sequence is recorded in [Discussion #41](https://github.com/minimicro34/ha-spc-flexc/discussions/41):

1. Complete v1.2.0 release preparation and validation; the maintainer approved proceeding on 2026-12-20.
2. Target v1.3.0 for read-only discovery of users, profiles and calendars, including native Home Assistant calendar entities. Compare record compatibility across firmware versions and exclude sensitive personal information from logs, diagnostics and unnecessary Recorder history.
3. Build a shared configuration-write path with explicit opt-in, administrator-only authorization, exclusive operation locking, full read-modify-write, immediate persistence and read-back verification. Never blindly repeat an ambiguous edit. Design and test save failures and recovery on dedicated test hardware before production use.
4. Introduce PIN management in a separate pull request, followed by other user, profile and calendar edits. Treat all authentication material as sensitive.
5. Keep zone configuration and engineer-mode operations in a separate development phase.

These are planned milestones, not implemented capabilities or guaranteed release dates. ToFinToFun has offered to open the read-only discovery issue after v1.2.0. Clock synchronization is tracked separately in [issue #52](https://github.com/minimicro34/ha-spc-flexc/issues/52).

[Discussion #44](https://github.com/minimicro34/ha-spc-flexc/discussions/44) tracks a separate future localization project for the 608 FlexC event descriptions. English and French reference catalogues were obtained from SPC4300 firmware 3.16.1 and Swedish from SPC4300 firmware 3.14.1; German and Italian catalogues were requested. Preserve validated descriptions, event IDs and protocol metadata, retain native panel messages where appropriate, and use English as a fallback. This work is independent of integration/card localization and is not required for v1.2.0.

## Documentation maintenance

Read the current integration version from `custom_components/spc_flexc/manifest.json` and the bundled card version from `frontend/package.json`; consult `CHANGELOG.md` and release tags for published version pairs. Do not duplicate changing current versions in this file. Historical versions may be recorded when they identify the conditions of verified technical observations.

The README and CONTRIBUTING documentation currently describe command retry constraints differently.

Reconcile these descriptions against the current implementation and regression tests before changing command recovery behavior.

The existing `docs/EVENT_TABLE.md` remains the reference for published event documentation.

Additional protocol documentation requires explicit maintainer approval.

## Home Assistant compatibility

Voluptuous schemas remain in use; targeted typing exceptions accommodate HA 2026.12 schema annotations without changing validation behavior. External warnings from the HA HTTP server and backoff have been observed; consult current logs rather than assuming they persist.
Automated compatibility tests validate the selected Home Assistant environments; the supported minimum is an explicit maintainer policy. These tests do not replace real-hardware validation or prove that untested older versions are incompatible.

For permanent validation, support and release rules, see AGENTS.md and CONTRIBUTING.md. Consult the generated [COMPATIBILITY.md](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md) for automated results rather than recording changing CI metrics here.

### Home Assistant Bluetooth test dependencies

On 2026-12-21, the unchanged v1.2.0 commit failed during the Home Assistant test fixture setup after `habluetooth` 10.0.0 replaced `habluetooth.util.recover_adapter` ([upstream PR #644](https://github.com/Bluetooth-Devices/habluetooth/pull/644)). The older official pytest environments patch this symbol even for non-Bluetooth integrations. Use the official `pytest-homeassistant[bluetooth]` extra so each matching plugin version selects its own Bluetooth dependencies rather than maintaining a project-wide `habluetooth` pin. Home Assistant corrected the fixture in [core #199287](https://github.com/home-assistant/core/pull/199287) and moved the session-wide Bluetooth requirements into the plugin's base dependencies in [core #199302](https://github.com/home-assistant/core/pull/199302). Both were merged upstream on 2026-12-21; new matching published environments can adopt those changes automatically. Do not patch external fixtures locally or change runtime requirements. Changes to the compatibility workflow, development requirements, any Python file within the integration (including nested modules), or the integration manifest trigger the compatibility matrix on pull requests. Release preparation therefore exercises the available matrix even if only the manifest changes; documentation-only and JavaScript-only changes do not trigger it by themselves.

### Transport data minimization

Keep the outbound command context limited to integer session metadata required for the next DATA frame. Incoming frame contents are used transiently for validation, acknowledgements, event handling and reply assembly, not cached as the next command context or as an unused last-message snapshot. Preserve the existing ACK timing, cumulative multipart acknowledgements, duplicate handling, command lock and session invalidation. The command's reply buffers remain necessary until command cleanup; this is data minimization, not guaranteed memory erasure. Test changes with synthetic frames and the compatibility matrix; real-panel validation remains separate.

### Ethernet diagnostic maintenance

A one-time administrator-only repair may add independently verified missing Ethernet increments to the persisted local history. Preview and confirmation bind the exact current snapshot; a saved receipt prevents duplicate addition and allows retry after an uncertain save. No panel writes, raw counter changes or automatic Recorder history adjustments. Historical Recorder sums must be reconciled separately against the actual recorded correction event, without inventing traffic or duplicating the jump. Use synthetic values in tests and public documentation. On 2026-12-25, after the beta.6 repair, the maintainer observed all four repaired cumulative totals restored on SPC4300 firmware 3.16.1 after restarting Home Assistant into beta.7. The four offsets remained consistent with the earlier correction; historical Recorder sums were reconciled separately. Ordinary upgrades do not require a maintenance action. Physical rollover validation remains outstanding.
