# Changelog

All notable changes to SPC FlexC are documented in this file.

The format is inspired by [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.2.2] - 2026-12-29

### Version

- Integration (`manifest.json`): `1.2.2`
- SPC FlexC Card: `1.2.4`

### Added

- Ten diagnostic binary sensors for controller power supply, external/internal/auxiliary fuses, bell and auxiliary tampers, antenna tamper, controller RF jamming and X-BUS cable fault. The controller RF entity is independent of the existing X-BUS RF entity.
- Extend immediate fault/restore precedence in the overview to 13 system conditions, while preserving the timestamped diagnostic snapshot and fallback.
- Add independent modem 2 fault and line-fault diagnostics, protect both modems against stale empty-alert responses, and group the four localized states in a collapsible Modems section beside panel status.

### Fixed

- Preserve periodic panel and Ethernet reads during frequent live events.
- Avoid displaying restored faults from an older active snapshot when their exact live panel entity is known.

### Known limitations

- The maintainer verified periodic refresh during detector activity and immediate mains fault restoration on SPC4300 firmware 3.16.1 with beta.1. The ten new system mappings and modem 2 mappings use the existing event table; individual hardware validation is pending.
- Failed communication, code tamper, Ethernet link and network fault remain snapshot-only. Physical Ethernet rollover validation remains pending.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1...v1.2.2

---

## [1.2.2-beta.1] - 2026-12-29

### Version

- Integration (`manifest.json`): `1.2.2-beta.1`
- SPC FlexC Card: `1.2.3`

### Fixed

- Preserve the periodic panel refresh deadline during real-time FlexC updates, preventing frequent events or zone changes from postponing panel diagnostics and conditional Ethernet reads indefinitely.
- Prefer known live panel mains, battery and cabinet-tamper fault states in the card overview; keep snapshot-only alerts and fallback when paired entities are missing or unavailable.

### Tests

- Cover immediate live notifications without refresh timer resets, restored fault display with a stale snapshot, unavailable entity fallback and exact panel fault identity.

### Known limitations

- Real-panel validation of periodic refresh during live events and fault/restore display is pending. Physical Ethernet rollover validation remains pending.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1...v1.2.2-beta.1

---

## [1.2.1] - 2026-12-26

### Version

- Integration (`manifest.json`): `1.2.1`
- SPC FlexC Card: `1.2.2`

### Added

- Four estimated cumulative Ethernet traffic sensors alongside the original four raw counters, with persistent totals, conservative TX byte rollover inference and panel reset handling.
- Two diagnostics for the last observed panel boot and elapsed time since that event, using received dated events without automatic journal reads.
- Administrator-only `spc_flexc.repair_ethernet_totals` action for one-time recovery of independently verified missing increments, with preview, snapshot-bound confirmation and a persistent receipt preventing duplicate application.

### Changed

- Enable the eight Ethernet counters and two boot diagnostics by default for new registry entries; preserve existing enabled/disabled preferences and the existing conditional five-minute polling interval.
- Present raw and cumulative counters separately in the System tab, with independent availability indicators and localized quantities. Display boot diagnostics alongside the panel clock, with localized elapsed time in up to two adjacent units.
- Minimize unnecessary retention of decoded FlexC frame contents while preserving the existing command, acknowledgement and session behavior ([#70](https://github.com/minimicro34/ha-spc-flexc/pull/70)).
- Use the official Home Assistant pytest Bluetooth extra for matching development environments ([#69](https://github.com/minimicro34/ha-spc-flexc/pull/69)); manifest and Python changes trigger compatibility testing.

### Fixed

- Accumulate non-negative traffic differences even after delayed reads or reconnection; retain conservative limits on rollover inference.
- Refresh the bundled card resource URL when its content changes, including when the card version stays the same.
- Complete missing X-BUS diagnostics, tamper inhibition and zone isolation labels, and improve Italian event history wording in the integration and bundled card ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15)). The selected limit affects returned or displayed entries, not the history sent by the panel.

### Tests

- Regression coverage for counters, delayed polling, reconnects, rollover/reset inference, history restoration, repair authorization and idempotence, boot diagnostics, card formatting and availability, localization parity and transport data minimization.

### Real-world validation

- On SPC4300 firmware 3.16.1, the maintainer observed all four cumulative sensors increase, retain their totals across a Home Assistant restart and continue correctly after a deliberate panel reboot reset the raw counters. The observed boot date and elapsed-time diagnostics were displayed.
- With beta.7, the independently established repair offsets were retained after a Home Assistant restart for all four cumulative sensors.

### Known limitations

- Estimated totals represent observed traffic, not exact lifetime totals. Physical rollover handling remains to be verified; counter widths other than the reported 32-bit TX bytes counter remain unconfirmed.
- Boot diagnostics reflect the last dated boot event observed, not native uptime. Missed events may leave the date stale.
- Previously discarded increments are not automatically recovered; historical Recorder statistics require a separate reviewed correction only when applicable.
- Updated Italian event history wording awaits native-speaker confirmation. Read-only user, profile and calendar discovery remains a separate future development phase.

### Contributors

- Thanks to [@ToFinToFun](https://github.com/ToFinToFun) for the Ethernet diagnostics, rollover report and compatibility collaboration, and to [@indigo2gm](https://github.com/indigo2gm) for the Italian localization review.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.0...v1.2.1

---

## [1.2.1-beta.7] - 2026-12-25

### Version

- Integration (`manifest.json`): `1.2.1-beta.7`
- SPC FlexC Card: `1.2.2`

### Fixed

- Improve the Italian event history limit label and explanatory text in both the integration and bundled card ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15)). The panel still sends the complete history; the limit only reduces returned or displayed entries.

### Contributors

- Thanks to @indigo2gm for the Italian localization review.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.6...v1.2.1-beta.7

---

## [1.2.1-beta.6] - 2026-12-23

### Version

- Integration (`manifest.json`): `1.2.1-beta.6`
- SPC FlexC Card: `1.2.1` (unchanged)

### Added

- Administrator-only, one-time repair of locally estimated Ethernet totals, with preview, snapshot-bound confirmation and a persistent receipt preventing duplicate application. No panel command or automatic Recorder rewrite is involved.

### Tests

- Verify invalid and stale repairs, persistence, retry after an uncertain save, administrator authorization and the fixed-phase polling boundary with a simulated monotonic clock.

### Known limitations

- Historical corrections must come from verified readings. Recorder statistics require a separate reviewed correction to attribute recovered traffic to past intervals rather than the repair time.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.5...v1.2.1-beta.6

---

## [1.2.1-beta.5] - 2026-12-23

### Version

- Integration (`manifest.json`): `1.2.1-beta.5`
- SPC FlexC Card: `1.2.1` (unchanged)

### Fixed

- Preserve non-negative Ethernet counter differences after delayed polling or reconnection instead of discarding them when the interval exceeds ten minutes. Keep conservative rollover inference and panel reset handling unchanged.

### Tests

- Cover delayed polling, resumed polling, restored history after a long gap, unknown decreases, ambiguous rollovers and observed or inferred panel resets.

### Known limitations

- Traffic discarded by previous versions is not automatically restored; estimated totals can still undercount when a reset or rollover is missed. Real-panel validation of the fix remains pending.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.4...v1.2.1-beta.5

---

## [1.2.1-beta.4] - 2026-12-23

### Version

- Integration (`manifest.json`): `1.2.1-beta.4`
- SPC FlexC Card: `1.2.1`

### Changed

- Format the elapsed time since the last observed panel boot in seconds, minutes, hours or days using up to two adjacent localized units, in all five card languages. The Home Assistant sensor retains its native seconds unit and identity.

### Tests

- Verify duration boundaries, Home Assistant-converted units, malformed or unavailable values and all five card languages.
### Real-world validation

- The maintainer confirmed preservation of all four cumulative Ethernet totals across a Home Assistant restart to install beta.3 on SPC4300 firmware 3.16.1. A subsequent deliberate panel restart confirmed the dated observed boot, elapsed-time diagnostics, raw counter reset and correct continuation of all four cumulative totals.

### Known limitations

- The elapsed time refers to the last observed boot, not a native uptime counter; physical rollover handling remains to be verified. The new duration formatter has not yet been verified in a real browser.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.3...v1.2.1-beta.4

---

## [1.2.1-beta.3] - 2026-12-22

### Version

- Integration (`manifest.json`): `1.2.1-beta.3`
- SPC FlexC Card: `1.2.1`

### Changed

- Show separate availability counts for the four raw Ethernet counters and four estimated cumulative counters in the System tab.
- Show the last observed panel boot and elapsed time next to the panel clock, separate from Ethernet diagnostics.
- Enable the eight Ethernet counters and two boot diagnostics by default for new entity registry entries, preserving existing enable/disable preferences. The existing conditional five-minute Ethernet polling is unchanged and will be active by default on new installations.

### Fixed

- Refresh the bundled card resource URL when its content changes, even when the card version stays the same during beta releases.

### Tests

- Verify independent availability counts, zero values, missing or unavailable boot data, panel scoping, defaults and card resource cache busting.
- On 22 December 2026 at 23:19 CET, the maintainer confirmed all four estimated cumulative counters increased from their zero baseline on a real SPC4300 running firmware 3.16.1 with beta.2.

### Known limitations

- Physical rollover, persistence across a restart and boot detection remain to be verified. Estimated traffic and time since observed boot are not exact lifetime totals or native uptime.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.2...v1.2.1-beta.3

---

## [1.2.1-beta.2] - 2026-12-22

### Version

- Integration (`manifest.json`): `1.2.1-beta.2`
- SPC FlexC Card: `1.2.1`

### Added

- Four optional estimated cumulative Ethernet traffic sensors alongside the existing raw counters, including conservative handling of an observed 32-bit TX bytes rollover and inferred resets.
- Optional last observed boot and elapsed-since-boot diagnostics using the dated FlexC system boot event. No automatic native journal reads or additional polling.
- SPC FlexC Card 1.2.1 displays the new diagnostic entities separately from the original counters, with translations in English, French, Italian, Swedish and German.

### Fixed

- Complete previously missing native X-BUS diagnostics, tamper inhibition and zone isolation labels in the integration translations and English source strings.

### Tests

- Verify counter rollover and reset handling, incomplete samples, history restoration and shutdown persistence, storage failures, observed boot timestamps and non-negative elapsed time.
- Verify translation key and placeholder parity for all five integration and bundled card languages, including the English source strings.

### Known limitations

- Cumulative traffic is an estimate from the initial observation; missing samples and ambiguous resets or unknown counter widths may lose increments. The boot diagnostics do not provide native uptime and may be stale if a boot event was missed. Real-panel validation remains pending.

### Contributors

- Thanks to [@ToFinToFun](https://github.com/ToFinToFun) for the original Ethernet diagnostics and the observed TX bytes rollover reported in [Discussion #41](https://github.com/minimicro34/ha-spc-flexc/discussions/41), and to everyone who contributes to testing and improving SPC FlexC.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.1-beta.1...v1.2.1-beta.2

---

## [1.2.1-beta.1] - 2026-12-21

### Version

- Integration (`manifest.json`): `1.2.1-beta.1`
- SPC FlexC Card: `1.2.0` (unchanged)

### Changed

- Minimize unnecessary retention of decoded FlexC frame contents by retaining only the command context metadata needed for subsequent requests. Preserve acknowledgements, multipart replies, command serialization and session recovery ([#70](https://github.com/minimicro34/ha-spc-flexc/pull/70)).
- Use the official Home Assistant pytest Bluetooth extra to keep test dependencies compatible with the matching Home Assistant environment ([#69](https://github.com/minimicro34/ha-spc-flexc/pull/69)). This does not change runtime dependencies. Changes to the integration manifest or Python code now trigger the compatibility matrix.

### Tests

- Extend transport regression tests for command context cleanup, decoded frame lifetime, acknowledgements and subsequent commands after multipart replies.

### Known limitations

- This transport hardening reduces unnecessary data retention; it is not a guarantee of memory erasure. Real-panel validation of this beta remains pending.
- Read-only user, profile and calendar discovery remains a separate future development phase.

### Contributors

- Thanks to [@ToFinToFun](https://github.com/ToFinToFun) for identifying the test dependency incompatibility and for the configuration-discovery collaboration that prompted the transport review.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.2.0...v1.2.1-beta.1

---

## [1.2.0] - 2026-12-20

### Version

- Integration (`manifest.json`): `1.2.0`
- SPC FlexC Card: `1.2.0`

### Added

- Shared catalogue of 608 FlexC event descriptions with SIA/CID metadata and consistent event display labels (#26, #27).
- Administrator-only `spc_flexc.get_log` action and bundled Logs tab for eight read-only panel journals: access, system, zone, wireless, ATS, ATS network, ATP and ATP network. Explicit reads, equipment selection, journal shortcuts, progress, pagination and bounded in-memory results scoped to the panel and administrator (#25).
- Per-door contact position, exit button and last-access entities, with panel configuration-aware interpretation, user aliases and capability-aware controls in the card (#35).
- Four optional Ethernet traffic diagnostics (sent/received packets and bytes), with a shared read only while enabled, and a collapsible localized System view (#45, #50).
- Panel clock offset diagnostic; administrator-only manual synchronization with read-back and optional automatic correction above 3 seconds, at most once per hour in the running session. Collapsible card diagnostic with signed offset and explicit confirmation (#52, #57).
- Optional custom AES-CBC IV in advanced setup and reconfiguration, retaining automatic selection of existing variants and requiring frame validation (#62).
- Swedish and German integration translations; Italian, Swedish and German card translations. Both now support English, French, Italian, Swedish and German.

### Changed

- Improve journal selection, responsive layout, timestamps, status colors, read duration, shortcuts, cache isolation and persistence of the connected journal UI during routine refreshes. Extend the deadline for long read-only log replies without changing the normal command deadline.
- Format Ethernet traffic quantities and packet counts in the card using localized decimal/binary units; preserve underlying entity values and statistics.
- Refine Swedish, Italian and German terminology following community review.
- Raise the supported Home Assistant minimum to 2026.11.0; add daily compatibility testing and a generated compatibility report, and enforce the 90% Python coverage gate. Add the alarm-system integration category to the manifest.
- Clarify fixed AES-256 encryption requirements and the difference between automatic IV selection and unsupported automatic key negotiation. Align integration and card versions for this stable release.

### Fixed

- Correct event descriptions, including door opened (3010) versus door open too long (3004), and preserve existing labels for known events.
- Use ATS-local ATP sequence numbers for journal reads; fix iOS selector reopening, long-label overflow, contextual navigation and journal refresh flicker.
- Restore all four door controls in the card while retaining contact, exit-button and last-access information; honor action availability.
- Preserve the latest observed door access across Home Assistant restarts and integration reloads. Store only event ID, receipt timestamp and optional numeric user ID per panel and door; resolve aliases from current configuration (#65).
- Report homogeneous Part Set A and Part Set B states consistently in the global alarm entity; preserve mixed and unknown states (#62).

### Tests

- Extend automated coverage for event catalogue consistency, all journal types and privacy safeguards, door capability/state and history persistence, Ethernet diagnostics and formatting, clock correction permissions/read-back/cooldown, IV selection and global partial arming.
- Extend card regression checks for journal selection/cache/navigation, door rendering, clock controls, localization and translation parity. Preserve the existing quality and compatibility gates.

### Real-world validation

- SPC4300 firmware 3.16.1: journal reads and card navigation tested on iPhone and Mac; all four Ethernet counters and French formatting confirmed. Manual clock correction −53 s to 0 s and initial automatic correction +17 s to 0 s confirmed.
- SPC4300 firmware 3.14.1: contributor confirmed panel journals, access-control implementation, Ethernet counters and clock behavior.
- SPC5300: beta.15/card 1.1.11 validated all four door commands, position, exit button, entry-granted/denied aliases, last-access restoration after a Home Assistant restart and no Nuki responsiveness regression. Manual clock correction +17 s to −1 s verified on beta.14.
- SPC42 firmware 4.0.1: beta.14 connected with the built-in IV after a panel restart; Full Set, Part Set B and disarming worked consistently with global and area entities.

### Known limitations

- Fixed encryption only; automatic key negotiation is not supported. The transient third IV was not reproduced; custom IV support has automated tests but no physical validation on a panel requiring it. Part Set A was not enabled on the reported SPC42.
- Actual exit-granted/denied events (3002/3003), separate FlexC reconnection tests, populated wireless journal tests and additional firmware-specific behavior remain to be validated. No access event is inferred from DRS; missed events are not backfilled.
- Routine periodic automatic clock correction remains under observation (#52); clock changes can trigger panel-configured notifications. Automatic correction is off by default. Counter rollover width and some native-language wording remain unconfirmed.
- Event catalogue localization, read-only user/profile/calendar discovery and configuration writes remain future work.

### Contributors

- Special thanks to [@ToFinToFun](https://github.com/ToFinToFun) for the event catalogue, panel journals, access control, Ethernet and clock features, Swedish translations, tests and real-panel validation.
- Thanks to [@choupfamily](https://github.com/choupfamily) for production testing, door and Nuki feedback and clock validation; [@Ruffy121](https://github.com/Ruffy121) for German terminology review; [@indigo2gm](https://github.com/indigo2gm) for Italian translation feedback; [@sebastiannielsen](https://github.com/sebastiannielsen) for the clock request; and [@Tremora](https://github.com/Tremora) for SPC42 compatibility testing and the partial arming report.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.10...v1.2.0

---

## [1.1.11-beta.15] - 2026-12-20

### Version

- Integration (`manifest.json`): `1.1.11-beta.15`
- SPC FlexC Card: `1.1.11`

### Fixed

- Preserve the last observed door access across Home Assistant restarts and integration reloads. Store only the event ID, receipt timestamp and optional numeric user ID locally per panel entry and door; resolve aliases from current options. No change to DRS semantics, door commands or polling.

### Tests

- Cover storage and restoration, malformed records, event replacement, entry isolation and privacy of door access history.

### Real-world validation

- Beta.8/card 1.1.6: door controls visible, contact and DRS states validated, normal/free modes working and no Nuki latency regression. Beta.14: clean startup and manual clock synchronization confirmed. Momentary release, forced locking and the new history restoration still require real-panel validation.

### Contributors

- Thanks to [@choupfamily](https://github.com/choupfamily) for the detailed real-panel report and to [@ToFinToFun](https://github.com/ToFinToFun) for the original access-control contribution.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.14...v1.1.11-beta.15

## [1.1.11-beta.14] - 2026-12-19

### Version

- Integration (`manifest.json`): `1.1.11-beta.14`
- SPC FlexC Card: `1.1.11`

### Added

- Optional custom encryption IV in a collapsed advanced section during initial setup and reconfiguration. Existing automatic IV detection remains the default; the additional candidate is only selected after the existing SHA-1 validation succeeds.

### Fixed

- Report homogeneous Part Set A and Part Set B area states consistently in the global alarm entity, while preserving mixed and unknown states.

### Tests

- Cover optional IV configuration, validation, removal, candidate selection and rejection of invalid frames using synthetic values, plus global partial arming regression cases.

### Known limitations

- Custom IV compatibility with affected panels, including the reported SPC42 running firmware 4.0.1, still requires real-panel validation. No new universal IV variant is assumed.

### Contributors

- Thanks to [@Tremora](https://github.com/Tremora) for the detailed compatibility report and investigation ([#62](https://github.com/minimicro34/ha-spc-flexc/issues/62)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.13...v1.1.11-beta.14

## [1.1.11-beta.13] - 2026-12-12

### Version

- Integration (`manifest.json`): `1.1.11-beta.13`
- SPC FlexC Card: `1.1.11`

### Changed

- Make the Panel clock diagnostic collapsible, matching the other System diagnostics. Keep the signed offset visible in the summary while the explanation, manual action and response remain inside the expanded section. Preserve the expanded state across routine card updates.
- Use a clock-specific orange warning indication for offsets greater than 3 seconds in magnitude, rather than a theme warning color that may appear red. The offset is diagnostic, not an alarm. No backend, polling or automatic synchronization changes.

### Tests

- Extend clock renderer regression tests to check the collapsed summary, signed offset and threshold colors, action placement and preservation of the expanded state during rerenders.

### Real-world validation

- Maintainer tested the preceding beta.12 (card 1.1.10) on SPC4300 firmware 3.16.1 in the French Home Assistant iPhone app on 2026-12-12: initial offset −53 s; manual command accepted, returned offset 0 s, and the diagnostic sensor displayed 0 s. The maintainer also received a time-change SMS and Acre notification.

### Known limitations

- The new collapsible layout still needs real-browser validation. Automatic synchronization, SPC5330 feedback and physical door validation remain pending. Panel notification settings may cause a notification for each clock correction; automatic synchronization remains opt-in.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.12...v1.1.11-beta.13

---

## [1.1.11-beta.12] - 2026-12-12

### Version

- Integration (`manifest.json`): `1.1.11-beta.12`
- SPC FlexC Card: `1.1.10`

### Added

- **Clock offset** diagnostic sensor: the panel clock (`SPC_TIME`) minus Home Assistant's local time, in seconds, using existing panel updates ([#52](https://github.com/minimicro34/ha-spc-flexc/issues/52), [#57](https://github.com/minimicro34/ha-spc-flexc/pull/57)).
- `spc_flexc.set_clock` action (administrators only): sets the panel clock to Home Assistant's local time with `CMD_SET_CLOCK`, sends it once, reads the clock back and returns the measured offset. Unconfirmed outcomes are reported without repeating the command.
- **Keep the panel clock in sync with Home Assistant** option (off by default, including existing installations): correct offsets above 3 seconds in magnitude at most once per hour, including after a manual attempt. Refusals `17`, `65` and `103` suspend automatic correction until integration reload/restart or a successful manual clock setting. Explicit manual actions remain available without the automatic cooldown.
- Add a **Panel clock** section to the card's System tab: signed, panel-scoped clock offset, unavailable/missing states, a diagnostic indication above 3 seconds, and an administrator-only manual synchronization action with confirmation, in-flight protection and actual response/error feedback. No extra polling or optimistic sensor update.
- Localize the clock diagnostic, confirmation and feedback in English, French, Italian, Swedish and German.

### Tests

- Add backend regressions for opt-in defaults, command timing, local time and DST, permission enforcement, transport failures, read-back and automatic cooldown.
- Add JavaScript regression tests for signed offsets and boundaries, panel isolation, unavailable states, administrator controls, confirmation, duplicate prevention, exact service targeting, read-back, errors, stale feedback and all five languages.

### Real-world validation

- ToFinToFun reported clock synchronization testing on SPC4300 firmware 3.14.1 in [PR #57](https://github.com/minimicro34/ha-spc-flexc/pull/57); clock drift was about one second per day or less over ten days, with larger offsets following panel restarts.

### Known limitations

- Maintainer validation on SPC4300 firmware 3.16.1, SPC5330 drift testing, real-browser card validation and native Italian wording review remain pending. Panel-local daylight saving behavior and NTP availability on other models/firmware are not established.
- Physical door position, exit button, last access and reconnection validation remain pending before the planned stable release.

### Contributors

- Special thanks to [@ToFinToFun](https://github.com/ToFinToFun) for implementing clock synchronization, extensive backend regression tests and real-panel validation ([#57](https://github.com/minimicro34/ha-spc-flexc/pull/57)).
- Thanks to [@Ruffy121](https://github.com/Ruffy121) for the German clock terminology review and [@sebastiannielsen](https://github.com/sebastiannielsen) for requesting the feature and sharing the SPC5330 drift observations ([#52](https://github.com/minimicro34/ha-spc-flexc/issues/52)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.11...v1.1.11-beta.12

---

## [1.1.11-beta.11] - 2026-12-08

### Version

- Integration (`manifest.json`): `1.1.11-beta.11`
- SPC FlexC Card: `1.1.9`

### Added

- Add German translations for the integration (93 strings) and bundled card (289 strings), bringing both to five languages: English, French, Italian, Swedish and German ([#43](https://github.com/minimicro34/ha-spc-flexc/pull/43)).
- Support automatic German locale selection, including regional variants, with English fallback for unsupported card languages.
- Include German Ethernet diagnostic labels, packet singular/plural forms and localized decimal/binary data-size formatting.

### Changed

- Incorporate the initial native-speaker terminology review for system faults, tamper, isolation, partial arming and configuration mode. Keep native integration and card terminology aligned where contexts match.
- No changes to the FlexC protocol, backend behavior, polling, or panel-provided event texts.

### Tests

- Add regression checks for translation key and placeholder parity, German locale selection, terminology and localized Ethernet counter formatting.

### Real-world validation

- Maintainer confirmed the beta.10 Ethernet counter formatter in French on iPhone with SPC4300 firmware 3.16.1.

### Known limitations

- German real-browser validation and further terminology refinements remain pending; `state.not_isolated` and `panel_status.ethernet_link` deliberately retain their provisional German wording.

### Contributors

- Special thanks to [@Ruffy121](https://github.com/Ruffy121) for the native-speaker review, the 14 requested German terminology corrections and the willingness to continue refining the translations in real-world Home Assistant use ([#43](https://github.com/minimicro34/ha-spc-flexc/pull/43#issuecomment-7532386076)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.10...v1.1.11-beta.11

---

## [1.1.11-beta.10] - 2026-12-08

### Version

- Integration (`manifest.json`): `1.1.11-beta.10`
- SPC FlexC Card: `1.1.8`

### Changed

- Localize Ethernet packet counts with singular/plural labels and grouped integers in French, English, Italian and Swedish ([#50](https://github.com/minimicro34/ha-spc-flexc/pull/50)).
- Automatically format data sizes with appropriate decimal (SI) or binary (IEC) units, respecting the unit already exposed by Home Assistant and avoiding double conversion.
- Preserve zero, missing and unavailable states, panel scoping, underlying entity values, Recorder statistics and the existing polling behavior.

### Real-world validation

- Maintainer confirmed the four Ethernet counter states and the missing/unavailable/available transitions on SPC4300 firmware 3.16.1 with the beta.9 card on iPhone.

### Known limitations

- Real-browser validation of the new localized formatter remains pending. Physical door and Nuki latency validation also remains pending.
- Counter width remains unconfirmed; Ethernet error and drop counters are not reported by the panel through this command.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.9...v1.1.11-beta.10

---

## [1.1.11-beta.9] - 2026-12-08

### Version

- Integration (`manifest.json`): `1.1.11-beta.9`
- SPC FlexC Card: `1.1.7`

### Added

- Four optional Ethernet diagnostic sensors for packets and bytes sent and received (`GET_ETHERNET_STATUS`, [#45](https://github.com/minimicro34/ha-spc-flexc/pull/45)). No additional polling when all four are disabled; a shared read approximately every five minutes when enabled.
- Add a collapsible Ethernet network section to the card's System tab, showing the four panel-scoped counter states and localized activation guidance in English, French, Italian and Swedish. Distinguish missing and unavailable entities; the card does not initiate panel reads.

### Changed

- Raise the supported Home Assistant minimum to `2026.11.0` and align HACS installation requirements. The fixed Minimum compatibility channel validates this version alongside Stable and Previous; older Home Assistant versions are outside the current support policy, not necessarily incompatible. See the [compatibility report](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md).

### Real-world validation

- Real-panel counter reads and reset on restart confirmed by ToFinToFun on SPC4300 firmware 3.14.1.

### Known limitations

- Maintainer validation on SPC4300 firmware 3.16.1 and browser rendering remains pending. Physical door and Nuki latency validation also remains pending.
- Counter width is not yet confirmed. Home Assistant treats a rollover as a reset; increments between the last read and rollover may be omitted from long-term statistics.
- The panel does not report Ethernet error or drop counters through this command.

### Contributors

- Special thanks to [@ToFinToFun](https://github.com/ToFinToFun) for implementing the Ethernet diagnostics, testing on real hardware, documenting counter behavior, and addressing all review feedback with additional regression tests ([#45](https://github.com/minimicro34/ha-spc-flexc/pull/45)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.8...v1.1.11-beta.9

---

## [1.1.11-beta.8] - 2026-12-06

### Version

- Integration (`manifest.json`): `1.1.11-beta.8`
- SPC FlexC Card: `1.1.6`

### Fixed

- Remove the obsolete door renderer override that hid the new door controls and states in beta.7. Preserve DPS/DRS, translated door modes and access journal shortcuts.

### Tests

- Add a bundled-card door rendering regression check.

### Known limitations

- Physical door and Nuki latency validation remains pending.

### Contributors

- Thanks to [@choupfamily](https://github.com/choupfamily) (Ludovic, choupfamily63 on HACF) for real-world testing, production validation, detailed feedback and identifying the obsolete frontend override.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.7...v1.1.11-beta.8

---

## [1.1.11-beta.7] - 2026-12-05

### Version

- Integration (`manifest.json`): `1.1.11-beta.7`
- SPC FlexC Card: `1.1.5`

### Added

- Door position, exit button and last access for each access-control door, additive to the existing door entities. The contact and exit-button types (normally open/closed, ignored exit button) are read once per door in the background with `CMD_GET_DOOR_CONFIG`; while they are unknown the position comes only from events `3010`/`3011`. The last access (`3000`–`3003`) is session-only, keeps the SPC user number and shows the configured user alias. Door buttons follow the panel's `*_ALLOWED` flags.

- Display door position, exit button and last access in the Lovelace card, including the configured alias or user number and reception timestamp. Disable unavailable door commands while retaining confirmation and panel scoping.
- Add door information translations in French, English, Italian and Swedish.

### Changed

- Refine Swedish card translations following native-speaker review (#34).
- Clarify the Italian log limit description in the service and card following Luca's feedback (#15).
- Add Home Assistant compatibility testing workflow and update development configuration (#38).

### Tests

- Door backend regression tests (#35).

### Real-world validation

- Real-panel validation on SPC4300 firmware 3.14.1 by ToFinToFun (#35).

### Known limitations

- Further physical door and card validation is pending.

### Validation

- CI, HACS and Hassfest passed for the Lovelace changes (#39).

### Contributors

- Special thanks to [@ToFinToFun](https://github.com/ToFinToFun) for the door contact, exit button and last access implementation, extensive regression tests, real-world SPC panel validation and Swedish translation improvements ([#34](https://github.com/minimicro34/ha-spc-flexc/pull/34), [#35](https://github.com/minimicro34/ha-spc-flexc/pull/35)).
- Thanks to [@indigo2gm](https://github.com/indigo2gm) for his continued review and improvement of the Italian translations ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.6...v1.1.11-beta.7

---

## [1.1.11-beta.6] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.6`
- SPC FlexC Card: `1.1.4`

### Added

- Italian and Swedish card translations, including the Logs tab, alarm controls, diagnostics, confirmations and editor. Select the language from Home Assistant's locale, or the browser language when unavailable, with English fallback.
- Localize the existing known X-BUS model labels through the shared card dictionary. Preserve unknown model names and native panel journal text.

### Tests

- Added tests for translation key and placeholder parity across all four card languages, locale selection, browser fallback and known/unknown X-BUS labels.

### Real-world validation

- Beta 5 hardware/UI validation on SPC4300 firmware 3.16.1, iPhone and Mac: all 13 targeted corrections confirmed, including ATS-local ATP selection, journal colors, singular counts, sub-second durations, empty access equipment handling, contextual shortcut navigation and retained results across Home Assistant navigation.

### Known limitations

- A long-read anti-flicker regression test was not specifically repeated, and no physical access door was available.
- Italian and Swedish wording is provisional pending native-speaker review.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.5...v1.1.11-beta.6

---

## [1.1.11-beta.5] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.5`
- SPC FlexC Card: `1.1.3`

### Changed

- Group zone options by discovered area; compact zone shortcuts with accessible journal icons, including physical tamper zones with valid IDs.
- Remove redundant leading timestamps from ATP and network log display text when a valid record timestamp exists, preserving the original response; color confirmed ATP success and failure messages by protocol ID, leaving normal closes and unknown messages neutral.
- Use singular entry counts and milliseconds for sub-second reads. Disable unavailable equipment selectors and suppress the redundant read instruction when no equipment is available.

### Fixed

- Stop forcibly refocusing replaced native journal selectors, which can reopen the iOS picker after a selection. Retain the existing connected journal DOM, cache, loading animation and ordinary scroll protections.
- Bound journal controls to the card width, including long ATS, ATP and zone names; keep full option labels.
- Use the ATS-local ATP sequence for both ATP journals and their shortcuts instead of the global ATP ID. Expose sequence metadata from the existing complete ATS status response on ATP diagnostics, without extra panel requests or entity ID changes.
- Reveal the active Logs tab and scroll to the card header when a contextual shortcut opens a journal; prevent stale deferred scroll restoration from overriding explicit navigation.

### Tests

- Added regression coverage for ATP sequence metadata and selection, grouped zones and tamper shortcuts, unavailable equipment, message colors and formatting, and explicit navigation versus routine scroll restoration.

### Real-world validation

- Beta 4 hardware/UI testing on SPC4300 firmware 3.16.1 and iPhone: seven journal types were read, access without configured doors was handled safely, cache survived tab/app switches and distinct journal/limit selections, pagination and contextual zone/ATS/ATP shortcuts worked. System read returned 50 of 1,000 records in 8.7 seconds; zone read returned 10 of 250 in 0.6 seconds. Identified native selector reopening, long-label overflow, ATP sequence mismatch and shortcut scroll positioning for this beta.

### Known limitations

- Beta 5 still requires browser and hardware retesting, particularly the ATS 2 / ATP 1 mapping. No physical access reader was available for an access-log read.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.4...v1.1.11-beta.5

---

## [1.1.11-beta.4] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.4`
- SPC FlexC Card: `1.1.2`

### Changed

- Display the completed read duration, remove redundant raw timestamps and chevrons without additional details, and use the Home Assistant primary color for the read/refresh button.

### Fixed

- Preserve the connected journal DOM during routine Home Assistant updates, so native selectors and loading animations are not reset. Keep the existing tab, scroll and layout protections for other views and continue updating the intrusion banner.
- Keep the elapsed timer tied to the original request start, and retain scoped journal results and in-flight reads across card recreation in the same loaded page. Clear caches on user or permission changes; no persistent journal storage.

### Tests

- Added regression tests for journal DOM identity, continued banner updates, unchanged rendering of other tabs, timer stability, cache survival and isolation, and non-redundant record details.

### Real-world validation

- Beta 3 hardware test: system journal returned 100 of 1,000 records in approximately 30 seconds, with native French text and localized timestamps. The selector and cache regressions motivated this beta.

### Known limitations

- Browser and hardware retesting remain necessary.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.3...v1.1.11-beta.4

---

## [1.1.11-beta.3] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.3`
- SPC FlexC Card: `1.1.1`

### Added

- Administrator-only French/English Logs tab for all eight read-only panel journals, with explicit reads and refresh, per-equipment selection, shortcuts from zone, door, ATS and ATP views, progress indicator, local pagination and bounded in-memory results scoped to the selected panel and user.
- Preserve the panel's original event text; display localized timestamps with seconds, available equipment and user details, and expandable raw record fields. Zone resistance is displayed as an estimate using raw value × 100 Ω, based on SPC4300 3.16.1 web diagnostics; the original value remains accessible.

### Tests

- Added card tests for administrator access, explicit reads, panel selection, single-flight requests, cache isolation, timestamp and resistance formatting, escaping, and discarding responses after a user change.

### Real-world validation

- Previous beta hardware validation on SPC4300 firmware 3.16.1: 13 reads across seven journal types, 2,159 panel records and 89 returned entries; no new FlexC errors observed. Wireless returned an empty journal.

### Known limitations

- Access logs were not tested because no physical doors are configured. This validates the backend, not the new card UI.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.2...v1.1.11-beta.3

---

## [1.1.11-beta.2] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.2`
- SPC FlexC Card: `1.1.0`

### Fixed

- Extend the reply deadline for all eight read-only panel log commands from 15 to 120 seconds, while preserving the normal command and context deadlines. On SPC4300 firmware 3.16.1, a 125,968-byte system log reply was still arriving when the previous 15-second deadline expired.

### Tests

- Added parameterized regression tests for the reply deadlines of all eight log commands and a normal panel status command.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.11-beta.1...v1.1.11-beta.2

---

## [1.1.11-beta.1] - 2026-11-30

### Version

- Integration (`manifest.json`): `1.1.11-beta.1`
- SPC FlexC Card: `1.1.0`

### Added

- Event descriptions for all 608 events in the panel's own complete event table (SPC4300, firmware 3.14.1), with SIA/CID codes, in `flexc/event_table.py` and `docs/EVENT_TABLE.md`. Existing descriptions are kept; events without one get the panel's English name ([#9](https://github.com/minimicro34/ha-spc-flexc/issues/9), [#26](https://github.com/minimicro34/ha-spc-flexc/pull/26)).
- `spc_flexc.get_log` action: reads the panel's own logs (access per door, system, zone, wireless, FlexC ATS event and network logs, ATP logs) and returns the entries newest first. Read-only and for administrators only; card data and the panel's undecoded fields are not returned. One log read at a time per panel. Long logs need the long-reply acknowledgement fix ([#20](https://github.com/minimicro34/ha-spc-flexc/pull/20), [#25](https://github.com/minimicro34/ha-spc-flexc/pull/25)).
- Swedish integration translations by a native speaker, following the Swedish terms of the SPC panel's own interface; the card remains French/English ([#28](https://github.com/minimicro34/ha-spc-flexc/pull/28)).

### Changed

- Centralized event description resolution in `flexc/event_table.py`, providing a single source of truth for event metadata and display descriptions ([#27](https://github.com/minimicro34/ha-spc-flexc/pull/27)).
- Removed 25 redundant description overrides: 489 original panel descriptions and 119 customized English descriptions remain, preserving existing display labels.
- Preserved compatibility with existing event description lookups while removing duplicated catalogue logic from `sensor.py`.
- Improved Italian translations following a native speaker review ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15)).
- Clarified in all four integration languages that the log limit reduces only the number of returned entries, not the amount of data sent by the panel.

### Fixed

- Event `3010` is described as **Door opened**, as the panel names it ("Door Open"), not "Door open too long" (that is `3004`).
- Zone tamper and trouble events for zone types without a label show the panel's zone type name (for example *Line Zone*) instead of "Zone type N".

### Tests

- Every event in the table has a description, existing labels are unchanged, `3010`/`3004` are distinct, and no "Zone type N" placeholder remains for an event in the table.
- Added regression tests for the shared event catalogue, description fallback and non-redundant overrides.
- Updated door event regression tests to validate the actual catalogue lookup rather than the internal source code structure.
- Added coverage for the log commands, record parsing per log type (including wireless and ATP network), card data and undecoded fields not being returned, empty replies, invalid time stamps, a refused command (`65`), one read at a time, panel selection with several entries, administrator-only access, and the action's errors and limits ([#25](https://github.com/minimicro34/ha-spc-flexc/pull/25)).

### Contributors

- Thanks to [@ToFinToFun](https://github.com/ToFinToFun) for contributing the complete panel event catalogue, validating door event descriptions on real hardware, implementing read-only panel log retrieval with privacy safeguards, hardware validation and regression tests, and contributing the Swedish translations ([#26](https://github.com/minimicro34/ha-spc-flexc/pull/26), [#25](https://github.com/minimicro34/ha-spc-flexc/pull/25), [#28](https://github.com/minimicro34/ha-spc-flexc/pull/28)).
- Thanks to [@indigo2gm](https://github.com/indigo2gm) for reviewing and improving the Italian translations ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15)).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.10...v1.1.11-beta.1

---

## [1.1.10] - 2026-11-26

### Version

- Integration (`manifest.json`): `1.1.10`
- SPC FlexC Card: `1.1.0`

### Added

- Best-effort read-only CMD_STATUS_PANEL polling initializes and reconciles existing mains, battery and cabinet tamper fault entities while preserving real-time event priority ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15), [#21](https://github.com/minimicro34/ha-spc-flexc/pull/21)).
- Timestamped diagnostic snapshot with 17 SYSALERT flags and reported Ethernet settings, without extra commands or configuration writes.
- Collapsible French/English card diagnostics with independent flag colors: red for active faults, amber for latched, inhibited or isolated flags, grey for no fault reported.
- Active SYSALERT faults in the main system health summary, deduplicating existing mains, battery and cabinet tamper faults and keeping RF sources distinct.
- Italian integration translations for community review.

### Fixed

- Cumulative acknowledgements and reassembly of fragmented FlexC replies exceeding 10,240 bytes ([#20](https://github.com/minimicro34/ha-spc-flexc/pull/20)), including repeated fragments and session boundaries.
- Validate 32-bit masks, preserve event-driven states on failed reads and clear failed diagnostic snapshots. Unsupported status reads are disabled only for explicit result codes 17, 65 and 103 for the current session.
- Align diagnostic labels and values with responsive wrapping and separate Ethernet information.

### Real-world validation

- Independent SPC4300 beta.4 startup, handshake, discovery, all 17 SYSALERT entries, Ethernet data, periodic refresh and normal-state card layout validated without integration errors.
- Contributor SPC4300 firmware 3.14.1 validation confirmed fragmented reply handling and cabinet tamper INPUT behavior.

### Known limitations

- AIC1200 CMD_STATUS_PANEL support remains unconfirmed. AC frequency and zone tamper semantics are unchanged.
- Clear masks do not prove hardware presence. Physical fault transitions and active-state card colors have not been independently validated on the beta.4 installation; long fragmented replies were validated by the contributor, not independently reproduced.
- Italian translations await native-speaker review; the card remains French/English.

### Validation

- Beta.4 CI, HACS and Hassfest passed; reported total coverage 92.15%.

### Contributors

Special thanks to **[@ToFinToFun](https://github.com/ToFinToFun)** for the fragmented reply acknowledgement fix ([#20](https://github.com/minimicro34/ha-spc-flexc/pull/20)), system alert polling ([#21](https://github.com/minimicro34/ha-spc-flexc/pull/21)), regression tests, hardware validation and constructive review follow-up. Thanks also to **[@indigo2gm](https://github.com/indigo2gm)** for reporting the AIC1200 diagnostic behavior in [#15](https://github.com/minimicro34/ha-spc-flexc/issues/15).

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.9...v1.1.10

---

## [1.1.10-beta.4]

### Version

- Integration (`manifest.json`): `1.1.10-beta.4`
- SPC FlexC Card: `1.1.0`

### Added

- Italian integration translations for community review.

### Fixed

- Align panel system alert labels and Ethernet values in two columns, with spacing and wrapping for narrow cards.
- Display each active, latched, inhibited or isolated flag using the existing palette: red for active faults, amber for latched, inhibited or isolated flags, and grey for clear masks.
- Show active SYSALERT faults in system health without duplicating existing mains, battery or cabinet tamper faults; keep RF sources distinct.
- Preserve all existing diagnostic semantics and zone tamper states.

### Real-world validation

- Beta.3 SPC4300 startup, discovery, all 17 SYSALERT entries, Ethernet data and periodic snapshot refresh confirmed.

### Known limitations

- Card layout correction pending visual validation.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.10-beta.3...v1.1.10-beta.4

---

## [1.1.10-beta.3]

### Version

- Integration (`manifest.json`): `1.1.10-beta.3`
- SPC FlexC Card: `1.0.30`

### Added

- Read-only panel status diagnostic sensor with the latest SYSALERT snapshot and reported Ethernet settings.
- Collapsible System card section displaying the 17 mapped alert flags separately from existing real-time fault entities, with French and English labels.
- Display reported IP address, netmask, gateway and DHCP configuration without additional FlexC commands.

### Fixed

- Reject out-of-range SYSALERT masks and treat unrecognized permission flags as unknown.
- Clear diagnostic snapshots on failed reads without clearing existing event-driven fault states.

### Tests

- Added Python regression tests for snapshot handling and mask bounds, and frontend tests for flag rendering, unknown states and HTML escaping.

### Known limitations

- Hardware validation pending.
- System alert flags are a polled snapshot, not live event states or proof of hardware presence. RF jamming is not merged with the existing event-driven entity.
- No inhibition, isolation or network configuration commands are exposed.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.10-beta.2...v1.1.10-beta.3

---

## [1.1.10-beta.2]

### Version

- Integration (`manifest.json`): `1.1.10-beta.2`
- SPC FlexC Card: `1.0.29` (unchanged)

### Added

- Initialize and reconcile existing mains fault, panel battery fault and panel tamper entities using `CMD_STATUS_PANEL` once per panel poll, while preserving real-time FlexC event updates ([#15](https://github.com/minimicro34/ha-spc-flexc/issues/15), [#21](https://github.com/minimicro34/ha-spc-flexc/pull/21)).
- Use the SYSALERT INPUT mask for current fault conditions rather than latched ALERT states.
- Preserve known and unknown states when masks are missing or malformed, and prioritize fault or restore events received during a status read.

### Changed

- Keep the optional status read best effort and last in the poll; transient failures do not invalidate otherwise successful updates.
- Disable the optional read only for explicit unsupported or permission result codes 17, 65 and 103, scoped to the current FlexC session.
- Preserve FlexML reply result codes for error handling.

### Tests

- Added regression coverage for masks, event reconciliation, session changes, unsupported replies, transient failures, command ordering and tamper persistence.

### Real-world validation

- Beta.1: independent SPC4300 startup, handshake, discovery and state reconciliation succeeded without integration warnings or errors; long fragmented replies remain unverified on that installation.
- Contributor validation on SPC4300 firmware 3.14.1 confirmed cabinet tamper INPUT behavior and approximately 50 ms additional polling time per 60-second panel poll.

### Known limitations

- Independent beta.2 hardware validation pending.
- AIC1200 support for CMD_STATUS_PANEL remains unconfirmed.
- Mains and battery fault mask behavior has not been independently confirmed by physical fault testing.
- RF jamming equivalence with existing FlexC events is unconfirmed and is not included in polling. AC frequency remains outside this change.

### Contributors

- Special thanks to **[@ToFinToFun](https://github.com/ToFinToFun)** for system alert polling, regression tests, hardware measurements and careful review follow-up.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.10-beta.1...v1.1.10-beta.2

---

## [1.1.10-beta.1]

### Version

- Integration (`manifest.json`): `1.1.10-beta.1`
- SPC FlexC Card: `1.0.29` (unchanged)

### Fixed

- Correct cumulative DATA acknowledgements for fragmented FlexC replies exceeding 10,240 bytes, preventing repeated first fragments and command timeouts ([#20](https://github.com/minimicro34/ha-spc-flexc/pull/20)).
- Reset reply buffers and acknowledgement tracking at command boundaries and on session replacement.
- Acknowledge repeated continuation fragments with identical SPT sequence and payload without counting or appending them twice.

### Tests

- Added regression coverage for cumulative acknowledgements, reply reassembly, interrupted replies, session replacement and repeated fragments.

### Real-world validation

- Contributor validation on SPC4300 firmware 3.14.1: a 21,811-byte reply received in three fragments without retransmission.

### Known limitations

- Independent SPC4300 validation pending. This prerelease isolates the transport changes before subsequent beta releases.
- Retransmissions using a different SPT sequence have not been observed or independently characterized.

### Validation

- PR [#20](https://github.com/minimicro34/ha-spc-flexc/pull/20) CI passed with 92.02% coverage.

### Contributors

- Special thanks to **[@ToFinToFun](https://github.com/ToFinToFun)** for the transport fix, regression tests, hardware validation and responsive review follow-up.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.9...v1.1.10-beta.1

---

## [1.1.9] - 2026-11-26

### Fixed

- Resolve the Home Assistant 2026.12 `DeviceInfo` deprecation by assigning `via_device_id` as a dataclass attribute, while retaining compatibility with older dictionary-based versions.
- Preserve parent-device relationships for SPC areas, doors and X-BUS peripherals.

### Documentation

- Clarify firmware-specific FlexC authentication troubleshooting for error `54` and remove unverified credential length and character restrictions from the README.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.8...v1.1.9

---

## [1.1.8] - 2026-11-18

### Added

- **SPC FlexC Card v1.0.29:** Display the effective logging level alongside each PIR slow-read diagnostic entry.
- Record four PIR diagnostic logging states: DEBUG, DEBUG (startup grace), INFO and WARNING, reflecting the level actually used after the 30-second startup grace is applied.
- Expose the effective log level in the optional PIR slow-read sensor history attributes, while keeping existing timing details and one-hour history.

### Tests

- Added parameterized coverage for all four PIR log-level states and assertions that the polling loop passes the effective level and startup-grace flag to diagnostic history.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.7...v1.1.8

---

## [1.1.7] - 2026-11-18

### Fixed

- Apply the existing 30-second PIR slow-poll startup grace period to actual zone polling logs, preventing isolated startup reads above 2 seconds from raising misleading warnings.
- Preserve PIR slow-read diagnostic history and normal warning thresholds after the grace period; polling behavior is unchanged.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.6...v1.1.7

---

## [1.1.6] - 2026-11-14

### Fixed

- Added automatic AES-CBC IV compatibility detection for SPC panels using a key-derived IV, including SPC4300 firmware 3.12.0.
- Preserved compatibility with the historical FlexC IV; the alternative is selected only after successful SHA-1 validation of an incoming frame.
- Reuse the detected IV for outgoing frames during the TCP session and reset detection on each new connection.

### Real-world validation

- **SPC4300 firmware 3.12.0:** Automatic IV switching confirmed with Fixed Encryption enabled; handshake and discovery completed successfully.
- **Reconnection:** Integration reload and panel reconnection validated in under 3 seconds.
- **Historical-IV compatibility:** Connection, discovery and state reconciliation validated on another SPC4300.
- No invalid SHA-1 warnings or other SPC FlexC errors reported during hardware testing.

### Contributors

Special thanks to **[@psyclan](https://github.com/psyclan)** for his valuable technical feedback, investigation of the SPC4300 firmware-specific AES IV behavior, and real-world validation of the compatibility improvements.

Thanks to everyone who continues to help improve SPC FlexC!

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.5...v1.1.6

---

## [1.1.6-beta.1]

### Fixed

- Added automatic AES-CBC IV compatibility detection for SPC panels that derive the FlexC IV from the configured encryption key (reported on SPC4300 firmware 3.12.0; see issue [#17](https://github.com/minimicro34/ha-spc-flexc/issues/17)).
- Preserve the historical FlexC IV for existing installations and select the alternative only after a valid SHA-1 check on an incoming frame. Use the selected IV for outgoing frames during that TCP session; reset detection on reconnect.

### Tests

- Added regression tests for key-derived IV selection, invalid SHA-1 rejection and historical IV compatibility.

### Known limitations

- Real SPC4300 and historical-IV panel validation pending; this is a test prerelease.
- For compatibility testing, enable INFO logging for `custom_components.spc_flexc` and check for the IV-switch message on panels requiring the alternative IV.

### Validation

- Automated CI checks passed on PR [#18](https://github.com/minimicro34/ha-spc-flexc/pull/18).

### Contributors

- Thanks to [@psyclan](https://github.com/psyclan) for reporting issue [#17](https://github.com/minimicro34/ha-spc-flexc/issues/17) and providing the key-derived IV workaround.

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.5...v1.1.6-beta.1

---

## [1.1.5] - 2026-11-14

### Added

- **SPC FlexC Card v1.0.28:** Bundled updated card with expanded System diagnostics, enhanced event history, and a collapsible PIR slow-read diagnostics section.
- **Zone Tamper & Trouble sensors:** Added two diagnostic binary sensors per SPC zone to independently monitor tamper and trouble conditions, with event-driven updates and restore handling.
- **PIR Slow-Read sensor:** Added an optional, disabled-by-default diagnostic sensor tracking slow PIR reads over a rolling one-hour window, including occurrence count, maximum read duration, and timestamps.
- **Last FlexC Event ID sensor:** Added an optional, disabled-by-default diagnostic sensor exposing the latest FlexC event ID and a history of the 20 most recent events, with decoded event descriptions and zone/area identifiers for troubleshooting without enabling DEBUG logging.
- **Enhanced FlexC event metadata:** Added event reception timestamps and resolved area/zone names to improve event history readability and diagnostics.
- **Automatic ATP account assignment:** Added support for FlexC CONNECT requests with ATP client account `0` by generating a nonzero account identifier in the encrypted acknowledgement, while preserving explicitly configured nonzero accounts. Hardware compatibility remains subject to the limitation noted below.

### Changed

- Faster command handling after unsolicited FlexC EVENT acknowledgements, avoiding unnecessary waits for the next supervision POLL when no command is in flight.
- More responsive access-control door status updates after DRS event #3012.
- Zone polling, event reconciliation, and PIR timing diagnostics; read durations are distinguished from lock and synchronization waits.
- Automatic cleanup of orphaned area, zone, and empty area-device registry entries after complete discovery.

### Fixed

- Schedule PIR diagnostic sensor state updates on the Home Assistant event loop, preventing executor-thread state-write errors.
- Corrected FlexC command-context synchronization and preserved the authoritative DATA reply context for commands already in flight.
- Addressed card display and event-history presentation issues identified during the beta cycle.

### Real-world validation

- FlexC command-context synchronization and door-status updates validated on a production SPC installation.

### Known limitations

- Additional validation across SPC panel models and firmware versions remains ongoing.
- Occasional PIR slow reads may still occur, especially when multiple FlexC ATS connections share a panel; the precise cause is not yet confirmed.
- Automatic ATP account assignment when the panel sends account `0` has not been independently confirmed across all supported SPC firmware versions. An explicit nonzero account remains a workaround if the connection closes before the first POLL.

### Validation

- **Signed release:** Signing and release workflow validated through successful dry-run testing.

### Contributors

Special thanks to the community members who helped improve and validate this release:

- **[@henrikekblad](https://github.com/henrikekblad) (Henrik)** — for technical discussions and valuable feedback.
- **[@Ruffy121](https://github.com/Ruffy121)** — for feedback and contributions throughout the beta cycle.
- **[@choupfamily](https://github.com/choupfamily) (Ludovic, choupfamily63 on HACF)** — for real-world testing, production validation, and detailed feedback.

Thanks to everyone who helped make SPC FlexC v1.1.5 possible!

**Full Changelog:** https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.4...v1.1.5

---

## [1.1.5-beta.17]

### Version

- Integration (`manifest.json`): `1.1.5-beta.17`
- SPC FlexC Card: `1.0.28` (unchanged)

### Fixed

- Run the rolling PIR slow-read history refresh callback on the Home Assistant event loop, avoiding unsafe `async_write_ha_state()` calls from an executor thread and the resulting `RuntimeError` log flood.

### Tests

- CI: 465 Python tests passed; 91.76% coverage (80% minimum).
- No dedicated regression test for the callback execution context added yet.

### Validation

- Signed-release dry run passed; live Home Assistant validation pending.

---

## [1.1.5-beta.16]

### Version

- Integration (`manifest.json`): `1.1.5-beta.16`
- SPC FlexC Card: `1.0.28`

### Added

- Optional, disabled-by-default PIR slow-read diagnostic sensor with a rolling one-hour count, maximum read duration and timestamped readings.
- Collapsible PIR diagnostic section in the System tab of the bundled card, below FlexC event history and above RF.

### Improved

- Classify actual PIR zone read latency using DEBUG (1,000–1,499 ms), INFO (1,500–1,999 ms), and WARNING (2,000 ms and above).
- Detect three slow reads within a rolling 60-second window and rate-limit repeated-slow-read warnings to once per ten minutes.
- Keep resynchronization waits and lock delays separate from actual read duration.

### Fixed

- Refresh the optional diagnostic sensor periodically to expire measurements older than one hour.

### Tests

- Added unit tests for read thresholds, repeated warning cooldown and history expiry.
- GitHub Actions CI: 465 Python tests passed (91.76% coverage) and 20 JavaScript tests passed.

### Validation

- Beta15 production confirmation (Ludovic, Cat 5): PIR detections on garage zones 45/46 at 18:33:03 and 18:33:11; automation sent `Door 1 Mode normal` at 18:33:13.666; Door 1 returned to normal at 18:33:13.695 (29 ms). DRS response was immediate; the remaining 5–6 seconds were attributed to Nuki mechanical operation. This validates the beta15 command/polling correction in the reported production scenario, not the new beta16 diagnostics.
- GitHub Actions CI validated: 465 Python tests passed, 91.76% coverage, and 20 JavaScript tests passed.
- Signed release dry run passed; beta.16 PIR diagnostics hardware validation pending.

---

## [1.1.5-beta.15]

### Version

- Integration (`manifest.json`): `1.1.5-beta.15`
- SPC FlexC Card: `1.0.27`

### Improved

- Refresh the idle FlexC command context immediately after acknowledging an unsolicited EVENT, instead of waiting for the next ATP supervision POLL (8–10 seconds depending on path category).
- Preserve the authoritative DATA reply context while a command is in flight; subsequent EVENTs update the idle context using their latest validated transport sequence.

### Fixed

- Avoid unnecessary pre-command EVENT-to-POLL synchronization delays for alarm arm/disarm and read-only status requests.
- Align EVENT/POLL regression tests with the acknowledged-EVENT context behavior, including consecutive events, pending commands, handshake reset, and reported timeout patterns.

### Tests

- 461 Python tests passed in GitHub Actions; coverage 91.86% (80% minimum).
- CI quality checks and coverage completed successfully on commit `1ec8a1c`.

### Validation

- GitHub Actions CI: https://github.com/minimicro34/ha-spc-flexc/actions/runs/42368264306
- Real SPC panel validation remains pending, especially unsolicited PIR EVENT → immediate arm/disarm commands, consecutive EVENTs and reconnects. Keep production on beta.14 until confirmed.

---

## [1.1.5-beta.14]

### Version

- Integration (`manifest.json`): `1.1.5-beta.14`
- SPC FlexC Card: `1.0.27`

### Changed
- Improved the integrated Lovelace card event history layout with more compact rows.
- Updated FlexC event timestamps to include seconds for more precise event tracking.

### Fixed
- Improved DRS door-release responsiveness by triggering an immediate door status refresh when FlexC event `#3012` is received, without waiting for the regular polling cycle.
- Preserved periodic polling as a fallback for door status synchronization.


### Validation
- 458 Python tests passed.
- 20 Lovelace card tests passed.
- Local test coverage: **91.91%**.
- Full local `make check` passed.
- Real hardware validation of DRS event `#3012` and Nuki automation responsiveness is pending.

---

## [1.1.5-beta.13]

## Important — FlexC ATP automatic account assignment

This beta introduces automatic ATP client account assignment for SPC panels configured with account `0`.

Based on the behavior identified in the official SPCLink receiver implementation, the integration now generates a nonzero account identifier and returns it in the encrypted FlexC CONNECT acknowledgement.

This addresses a potential cause of the repeated CONNECT/disconnect cycle observed on an SPC4300 when using ATP account `0`.

**This change requires validation on a real SPC4300.** If the connection still drops before the first POLL, configuring an explicit nonzero ATP account remains the recommended workaround.

### Version

- Integration (`manifest.json`): `1.1.5-beta.13`
- SPC FlexC Card: `1.0.26`

### Added
- Automatic ATP client account assignment for FlexC CONNECT requests using account `0`, supporting legacy and modern connection acknowledgements.
- Additional regression tests covering automatic account assignment, explicit accounts, subsequent acknowledgements and new assignments.

### Fixed
- Removed temporary beta.12 ATP account `0` disconnect warnings and redundant session identity sampling logs.
- Fixed the duplicated event history heading in the bundled Lovelace card. The expandable panel now displays a localized event count (for example, `11 événements`).

### Changed
- Preserved explicitly configured nonzero ATP accounts and existing session identity-change diagnostics.


### Validation
- **451 Python tests passed**
- **92.08% Python coverage** (minimum required: 80%)
- Real SPC4300 validation with ATP account `0` pending.

---

## [1.1.5-beta.12]

### Version

- Integration (`manifest.json`): `1.1.5-beta.12`
- SPC FlexC Card: `1.0.25`

### Added

- Record a UTC reception timestamp (`received_at`) for each recent FlexC event.
- Include discovered area and zone names (`area_name`, `zone_name`) alongside their original numeric identifiers.
- Display event reception times, area names and zone names in the **System** tab of the bundled SPC FlexC Card.
- Show a localized activation hint when the optional **Last FlexC event ID** diagnostic sensor is disabled or unavailable.
- Add regression tests for event metadata and the diagnostic sensor activation hint.

### Improved

- Centralize the card version in `frontend/package.json` as the single source of truth.
- Automatically synchronize the frontend lockfile and generated JavaScript bundle during the build.
- Read the bundled card version dynamically for Lovelace resource cache-busting.
- Preserve numeric event identifiers and existing wireless/X-BUS diagnostics.

### FlexC ATP account `0` diagnostics

- Log incoming `CONNECT` messages using account `0` at DEBUG level.
- Warn when the TCP session closes before receiving its first `POLL`.
- Allow an initial transition from account `0` to a nonzero account on the first `POLL` without a misleading identity-change warning.
- Add regression tests for these scenarios.

**Known limitation:** Automatic ATP client account assignment is not yet validated on the SPC4300. A successful `CONNECT → ACK` exchange does not guarantee a usable FlexC session.

Continue using a manually configured, nonzero ATP client account until this behavior has been validated.


### Validation

- **448 Python tests passed**
- **20 JavaScript card tests passed**
- **92.00% Python coverage** on GitHub Actions (92.05% locally)
- Required coverage threshold: 80%
- Frontend bundle consistency checks included in CI

### Compatibility and limitations

- FlexC encryption and outbound command behavior remain unchanged.
- AES key rotation remains unsupported.
- Recent event history is stored in memory and resets when the integration reloads.
- This is a pre-release intended for testing and feedback.

---

## [1.1.5-beta.11]

### Version

- Integration (`manifest.json`): `1.1.5-beta.11`
- SPC FlexC Card: `1.0.24`

### Fixed

- Automatically remove orphaned SPC area devices from the Home Assistant device registry after complete discovery.
- Preserve devices that still contain registered entities, have child devices, or belong to another configuration entry.
- Automatically remove orphaned area alarm-control entities when the corresponding SPC area no longer exists.
- Automatically clean up orphaned zone entities when their zone is no longer discovered.
- Prevent cleanup when discovery results are incomplete or when entities remain active.

### Validation

- **446 Python tests passed** locally and in GitHub Actions.
- **Python coverage:** 92.07% locally / 92.01% in GitHub Actions.
- **SPC4300 hardware:** confirmed automatic removal of one orphan area entity and six orphan zone entities with beta.10.
- **Pending hardware validation:** automatic removal of the empty orphan area device with beta.11.

### Testing

After installing beta.11, reload the SPC FlexC integration and verify that the orphan `TEST FLEXC` device disappears from Home Assistant without manual deletion.

---

## [1.1.5-beta.10]

### Version

- Integration (`manifest.json`): `1.1.5-beta.10`
- SPC FlexC Card: `1.0.24`

### Fixed

- Automatically remove orphaned SPC area (`alarm_control_panel`) entities after complete discovery when their area no longer exists.
- Preserve active area entities and skip cleanup when no areas are discovered.
- Retain the orphaned zone entity cleanup introduced in beta.9.

### Validation

- **444 Python tests passed** locally and in GitHub Actions.
- **Python coverage:** 92.05% CI / 92.10% locally.
- Automated regression tests added for orphaned area cleanup and empty discovery protection.

### Testing

- Verify that deleting a temporary SPC area removes its unavailable Home Assistant alarm-control entity after integration reload and complete discovery.
- Confirm that existing areas and their alarm-control entities remain unaffected.

---

## [1.1.5-beta.9]

### Version

- Integration (`manifest.json`): `1.1.5-beta.9`
- SPC FlexC Card: `1.0.24`

### Fixed
- Automatically clean up orphaned SPC zone entities after successful background discovery.
- Remove stale zone entities left **unavailable** in Home Assistant when their zone is no longer discovered by the SPC panel.
- Preserve entities belonging to discovered zones and protect entities with active Home Assistant states.
- Skip orphan cleanup when zone discovery returns no zones.

### Diagnostics
- Preserve `FlexC PIR poll slow` warnings after the startup grace period to help investigate occasional slow zone polling and resynchronization delays.

### Validation
- **442 Python tests passed.**
- **18 JavaScript tests passed locally.**
- **92.03% Python coverage** in GitHub Actions (minimum required: 80%).

### Testing notes
- Orphan cleanup runs only after background discovery completes, not immediately when the integration reloads.
- No Home Assistant Core restart is required.
- Existing automations, helpers and dashboards are not automatically modified when orphan entities are removed.
- Testing on a non-production Home Assistant instance is recommended before deployment to a live alarm system.

---

## [1.1.5-beta.8]

### Version

- Integration (`manifest.json`): `1.1.5-beta.8`
- SPC FlexC Card: `1.0.24`

### Added

- Display recent FlexC events in a collapsible System panel.
- Group wireless events in an expandable section, including RF Jamming diagnostics.
- Add per-zone tamper and trouble diagnostic sensors.
- Show detector anomaly indicators and counters in the Lovelace card.

### Changed

- Preserve expanded diagnostic panels across card updates.
- Improve FlexC session identity diagnostics and connection handling.

### Fixed

- Fix an undefined-variable error in detector icon rendering.
- Display a shield-alert icon and explicit Sabotage state for tampered detectors.
- Include ordinary detector tamper events in area sabotage indicators.
- Retry transient Home Assistant entity-registry discovery failures.
- Preserve the Outputs tab while entity discovery is in progress.
- Distinguish loading states from genuinely empty detector lists.
- Preserve latched tamper and trouble observations during ordinary PIR polling.
- Clear pending commands when a TCP session is replaced.
- Correct legacy FlexC CONNECT acknowledgement handling.
- Synchronize bundled card version metadata and Lovelace resource cache version.


### Validation

- Includes Lovelace card regression tests and frontend distribution consistency checks.
- Release candidate intended for validation on Home Assistant.

---

## [1.1.5-beta.7]

### Version

- Integration (`manifest.json`): `1.1.5-beta.7`
- SPC FlexC Card: `1.0.22`

### Fixed

- Fixed the **Wireless (RF)** section in the System tab, which was still displayed as a regular diagnostics list instead of a collapsible panel.
- RF Jamming now appears inside the expandable Wireless (RF) panel, including when its state is `off`.

### Changed

- Aligned the Wireless (RF) panel with the rounded, expandable layout used for FlexC event history.
- Added a count of available RF diagnostics and wireless events to the collapsed panel header.
- Preserved the expanded/collapsed state during Home Assistant card updates.
- Updated the bundled Lovelace card JavaScript.

### Validation

- Frontend distribution bundle synchronized with its source files.
- GitHub Actions CI verification pending.
- Live Home Assistant UI verification pending.

---

## [1.1.5-beta.6]

### Version

- Integration (`manifest.json`): `1.1.5-beta.6`
- SPC FlexC Card: `1.0.22`

### Added

- Added a collapsible **FlexC event history** panel in the **System** tab, displaying the number of recent events.
- Added a dedicated **Wireless (RF)** diagnostics section, including RF Jamming even when its state is `off`.
- Added expandable wireless event details when wireless events are available.

### Changed

- Updated the System tab layout with rounded, expandable diagnostic panels.
- Moved **RF Jamming** into the Wireless (RF) section, removing its duplicate display from the previous location.
- Improved RF Jamming status presentation to distinguish normal, active and unknown states.
- Preserved the expanded/collapsed state of diagnostic panels during Home Assistant updates.
- Updated the bundled Lovelace card JavaScript.

### Validation

- Frontend distribution bundle synchronized with its source files.
- Frontend CI checks passed.
- Live Home Assistant UI validation pending.

---

## [1.1.5-beta.5]

### Version

- Integration (`manifest.json`): `1.1.5-beta.5`
- SPC FlexC Card: `1.0.21`

### Fixed

- Fixed legacy FlexC `CONNECT (0x01)` acknowledgements to echo the SPC account code supplied by the panel instead of using a hardcoded value.
- Clear pending commands when a new TCP session replaces an existing one, preventing stale commands and buffered frames from interfering with the new session.
- Added a 60-second idle read timeout to close stalled or inactive FlexC TCP sessions.
- Improved handling of SPC authentication error `54`.
- Preserve zone tamper and trouble event states across normal PIR polling and physical input changes.
- Avoid unnecessary **PIR poll slow** warnings during the first 30 seconds after zone polling starts. Slow readings remain available at DEBUG level during startup; WARNING-level reporting resumes afterwards.

### Added

**Zone tamper and trouble diagnostics**

- Added two diagnostic binary sensors per discovered SPC zone: **Tamper** and **Trouble**.
- Handle zone-type event families:
  - `1200–1223`: zone tamper.
  - `1300–1323`: zone tamper restored.
  - `1800–1823`: zone trouble.
  - `1900–1923`: zone trouble restored.
- Support corresponding events for different zone types, including `1201/1301`, `1801/1901` and unused-zone variants.
- Prevent events referencing unknown zones from creating phantom entities.
- Preserve the original PIR or door-contact state and icon independently of these diagnostics.

**Enhanced FlexC event diagnostics**

- Extended the optional, disabled-by-default **Last FlexC event ID** sensor with descriptions and classifications for supported events.
- Added decoding for zone input events `2100`, `2101`, `2103` and `2107`, zone tamper/trouble transitions, and validated panic, medical, fire and hold-up events.
- Improved the 20-event diagnostic history with event descriptions, origins and available area/zone identifiers.
- Retained numeric event IDs for events without a known description.
- Added diagnostic support for events originating from wireless devices and X-BUS keypads.

**FlexC session diagnostics**

- Added non-blocking monitoring of SPC account code, connection ID and receiver identifier changes.
- Added sanitized identity diagnostics for incoming CONNECT, POLL, EVENT and DATA messages.
- Added detection of `KEY_UPDATE (0x40)` and `KEY_ACK (0x41)` messages for diagnostic purposes only.

**SPC FlexC Card v1.0.21**

- Added separate tamper and trouble indicators to detector rows.
- Added anomaly counters to detector groups and the general overview.
- Improved the **System** tab with recent FlexC event IDs and descriptions.
- Preserved existing detector icons, physical input states and Wireless/X-BUS diagnostics.
- Added automated JavaScript regression tests for the bundled card.

### Changed

- Learn the active FlexC connection ID from the first POLL instead of assuming a fixed receiver connection ID.
- Avoid misleading session identity warnings during the initial CONNECT-to-POLL transition.
- Keep identity diagnostics non-blocking without changing valid incoming frame processing.
- Improved documentation for event classifications, diagnostic entities and the bundled card.

### Safety and limitations

- Transient alarm events do not automatically latch Home Assistant alarm state without an authoritative SPC state transition.
- Zone tamper/trouble diagnostics reflect observed events and should not be confused with physical PIR motion or door-contact states.
- AES key rotation is **not implemented**. `KEY_UPDATE` and `KEY_ACK` remain diagnostic-only.
- The recent event history is held in memory and resets when the integration reloads.
- Hardware validation of the new zone diagnostics remains ongoing.

### Validation

- **Python:** 432 tests passed.
- **JavaScript:** 18 card tests passed.
- **GitHub Actions CI:** Passed.
- **Python coverage:** 91.96% on GitHub Actions.
- Ruff formatting/lint and automated checks passed.

- **SPC FlexC integration:** `1.1.5-beta.5`
- **Bundled SPC FlexC Card:** `1.0.21`

---

## [1.1.5-beta.4]

### Version

- Integration (`manifest.json`): `1.1.5-beta.4`
- SPC FlexC Card: `1.0.20`

### Added

- Extended the optional, disabled-by-default **Last FlexC event ID** diagnostic sensor with decoded alarm types and transitions for validated panic, medical, fire and hold-up events.
- Added event origin classification for user commands, wireless keypads and X-BUS keypads.
- Extended the recent event history with event descriptions, origins, alarm types and transitions, including events without area or zone identifiers.
- Added automated Node.js regression tests for the bundled Lovelace card, integrated into `make check` through `make card-test`.

### Improved

- Expanded card regression coverage for panel selection, diagnostic isolation, missing entities, HTML escaping and alarm-state presentation.
- Improved documentation for the card testing workflow and diagnostic event classifications.
- Consolidated the upcoming stable release changes in `CHANGELOG.md`, keeping individual beta changes in their GitHub Releases.

### Safety

- Transient panic, medical, fire and hold-up events remain **diagnostic observations**, not persistent Home Assistant alarm states.
- Alarm state changes continue to require authoritative SPC state information.
- Events without area or zone identifiers remain available for diagnostics.

### Validation

- **406 Python tests passed.**
- **18 Node.js card tests passed**, locally and on GitHub Actions.
- **92.11% Python coverage on GitHub Actions.**
- **92.17% Python coverage locally.**
- Local `make check` and `make coverage` passed.
- Hardware validation remains recommended before production use.

### Notes

- No changes to FlexC command handling or AES encryption.
- `KEY_UPDATE (0x40)` and `KEY_ACK (0x41)` remain diagnostic-only; automatic AES key rotation is not implemented.
- The stable release remains `v1.1.4`.

---

## [1.1.5-beta.3]

### Version

- Integration (`manifest.json`): `1.1.5-beta.3`
- SPC FlexC Card: `1.0.19`

### Changed

- Improved FlexC session identity diagnostics to support different connection ID behaviors across SPC panels and firmware versions.
- Learn the active connection ID from the first `POLL (0x20)` instead of assuming a fixed receiver connection ID.
- Avoid misleading identity-change warnings during the initial CONNECT-to-POLL transition.
- Continue reporting unexpected identity changes after the session baseline is established, without rejecting valid frames.
- Preserve per-message-type identity samples introduced in beta.2.

### Tests

- Added regression tests covering legacy `CONNECT (0x00)` and `CONNECT (0x02)`, different connection IDs, and unexpected changes during an established session.
- 364 tests passed.
- CI coverage: 92.08%.
- Local coverage: 92.13%.

### Notes

- No changes to FlexC command handling, outbound frames, or AES encryption.
- `KEY_UPDATE (0x40)` and `KEY_ACK (0x41)` remain diagnostic-only and unsupported.
- The stable release remains `v1.1.4`.

---

## [1.1.5-beta.2]

### Version

- Integration (`manifest.json`): `1.1.5-beta.2`
- SPC FlexC Card: `1.0.19`

### Changed

- Record a sanitized identity sample once per incoming message type and TCP session, including CONNECT, POLL, EVENT and DATA.
- Treat the known receiver connection ID (`0x77359401`) as an informational difference rather than an unexpected identity warning.
- Continue reporting other unexpected changes to `spt_account`, `connection_id` and `rct_identifier`.
- Keep all identity diagnostics non-blocking: incoming frames are still accepted.

### Added

- Explicit detection and logging of `KEY_UPDATE` (`0x40`) and `KEY_ACK` (`0x41`) messages.
- Dedicated regression tests for identity sampling, receiver connection ID handling and key-management messages.

### Important limitations

- AES key rotation is **not implemented**. The integration does not send a `KEY_ACK` or change encryption keys.
- Message-type diagnostics require successful frame decoding.
- Some identity-field semantics remain under investigation and require further hardware validation.

### Validation

- **362 tests passed**
- **92.07% coverage (CI)**
- **92.13% coverage (local)**
- GitHub Actions quality checks passed.

---

## [1.1.5-beta.1]

### Version

- Integration (`manifest.json`): `1.1.5-beta.1`
- SPC FlexC Card: `1.0.19`

### Fixed

- Fixed the legacy FlexC connection acknowledgement (`0x01`) to echo the SPC account code supplied by the panel instead of using a hardcoded value.
- Prevented pending commands from remaining active when a new TCP session replaces the previous connection.
- Prevented stale command timeouts and buffered frames from an old session from interfering with a newer connection.
- Added a 60-second idle read timeout to close inactive or stalled FlexC TCP sessions.
- Improved SPC error handling by distinguishing authentication error `54` from other panel error codes.

### Added

- Non-blocking session identity diagnostics for changes in SPC account code, connection ID and receiver identifier.
- Diagnostic warnings are deduplicated per field and TCP session, without rejecting incoming frames.
- Additional regression tests covering connection acknowledgements, session replacement, timeouts, authentication errors and identity diagnostics.

### Changed

- Extended GitHub Actions validation to the development branch.


### Validation

- **358 automated tests passed.**
- **92.15% GitHub Actions coverage** / **92.21% local coverage** (macOS, Python 3.14).
- Minimum required coverage: **80%**.
- CI checks passed, including Ruff, mypy and pytest.

### Notes

- This is a beta release focused on FlexC connection reliability and protocol diagnostics.
- Session identity changes are logged for investigation but do not cause frame rejection.
- Fixed AES-256 encryption remains the supported configuration. Automatic encryption and key rotation are not yet validated; `KEY_UPDATE` (`0x40`) and `KEY_ACK` (`0x41`) support has not been implemented.
- No changes to alarm arming logic or existing entity behavior are intended.
- Hardware validation is recommended before production use.

---

## [1.1.4] - 2026-10-21

### Fixed

- Apply validated FlexC zone input events `2100` (active) and `2101` (restore) immediately to PIR, `entry_exit` and `entry_exit_2` zones, with protection against older in-flight polls.
- Prevent duplicate synthetic motion pulses when a live FlexC event already reported the same activation.
- Convert global panel arm/disarm connection and FLEXML failures to Home Assistant errors, including prechecks, as requested during HACS review.
- Preserve previously known area history attributes when a reconnect response omits them, without masking explicitly returned values.

### Changed

- Separate event-triggered POLL context resynchronization waits from actual zone read and lock timing.
- Move high-volume PIR, zone EVENT and FlexC context diagnostic messages from INFO to DEBUG.

### Added

- Optional, disabled-by-default **Last FlexC event ID** diagnostic sensor with the 20 most recent numeric event, zone and area IDs for investigating additional SPC devices without enabling global DEBUG logs.
- Regression tests for global alarm connection failures, precheck errors and the diagnostic sensor.

### Validation

- SPC4300 live testing: PIR event and restoration updates without duplicate activations.
- Independent tester: 28/28 PIR detections and restorations, no merged detections, no timeout or reconnect during the test; median detection 0.63 s ahead of Acre/MQTT.
- 349 automated Python tests passed locally; **92.00% GitHub CI coverage** and **92.06% local coverage** (Python 3.14). Ruff formatting/lint and mypy checks passed locally; HACS and Hassfest checks passed.

**Full Changelog**: https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.3...v1.1.4

---

## [1.1.3] - 2026-10-19

### Fixed

- Avoided blocking timezone loading in Home Assistant's async execution path.
- Ensured FlexC event listeners are cleaned up when the initial coordinator refresh fails.
- Improved handling of failures raised by Home Assistant entity actions.
- Removed potentially sensitive raw `faults.last_event` data from downloadable diagnostics while retaining other fault indicators.
- Fixed the bundled card's detector **Restore** button layout so its label fits without overflowing.

### Changed

- Updated the bundled **SPC FlexC Card to v1.0.19**.

### Validation

- Home Assistant SPC4300 live testing validated reload/restart, connection, zone inhibition/isolation, garage arming, timezone and last-disarm state during the 1.1.3 beta cycle.
- Beta2 diagnostics confirmed `faults.last_event` is absent and no integration issues were reported.
- 319 automated Python tests passed with **91.71% CI coverage** during beta validation.
- Bundled card v1.0.19 passed frontend build and distribution consistency checks. Visual verification of the Restore button remains pending.

**Full Changelog**: https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.2...v1.1.3

---

## [1.1.2] - 2026-10-19

### Added

- Bundled **SPC FlexC Card v1.0.18** in the integration repository, including canonical JavaScript sources, Node.js build scripts and the generated Lovelace module.
- Automatic registration of the bundled card as a Lovelace resource in storage mode, with migration of a single legacy standalone HACS card resource; YAML-managed resource instructions are documented.
- Latched intrusion **triggered** state on area and aggregate alarm entities for validated SPC intrusion events `1000` and `1001`, with triggering zone identifiers and names.
- Per-zone `intrusion_active` and `intrusion_triggered` attributes to distinguish current activity from a confirmed, latched alarm.
- Zone restoration button when SPC explicitly reports `RESTORE_ALLOWED=1`.
- Access-control door actions for temporary open, permanent open/free access, normal mode and forced lock, with door-mode verification.
- Area arm/disarm history and user display aliases, with Home Assistant options to customize user names.
- FlexC command trace diagnostics and regression tests covering command timeouts, session recovery, EVENT/POLL resynchronization and polling shutdown.

### Changed

- Improved command-timeout recovery by invalidating uncertain communication sessions and reconnecting with a fresh SPC handshake and POLL synchronization before further commands.
- Improved event-driven state handling and reconciliation with authoritative SPC status, including multi-panel and background-discovery behaviour.
- Improved door-mode verification and bounded recovery after uncertain communication outcomes.
- Updated integration and card documentation for the consolidated HACS distribution model.

### Fixed

- Corrected handling of intrusion states so entry-delay input activity alone does not mark an intrusion, while successive confirmed triggering zones are retained until confirmed disarming.
- Addressed event/poll synchronization and connection-lifecycle edge cases covered by the 1.1.2 regression suite.
- Incorporated the validated card v1.0.18 editor selection and horizontal-tab scrollbar fixes into the bundled frontend.

### Safety

- State-changing commands remain non-retriable after an uncertain timeout or connection failure.
- Zone restoration is exposed only when SPC reports the required capability.
- SPC panel state remains authoritative for alarm, zone and door status.

### Validation

- Extended beta-cycle testing on real SPC hardware and external tester installations.
- Added targeted tests for alarm history, user aliases, command tracing, EVENT/POLL reconciliation, door timeout recovery and zone restoration.
- Bundled frontend v1.0.18 was validated in Firefox, Chrome and Edge during its standalone development cycle.
- Home Assistant upgrade from the standalone HACS card was validated on a real installation: the Lovelace resource migrated automatically, the dashboard rendered correctly, several commands were tested successfully, and the standalone card was removed.
- Arm/disarm was not retested as part of the bundled-card migration; fresh installs and YAML-managed resource migration remain unverified.
- HACS, Hassfest and GitHub CI passed for beta25, with **309 automated tests** and **91.35% CI coverage**.

**Full Changelog**: https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.1...v1.1.2

---

## [1.1.1] - 2026-09-19

### Fixed

- Fixed X-BUS tamper fault, inhibition and isolation state reconciliation for X-BUS devices reported by `CMD_STATUS_XBUS`.
- Renamed the X-BUS diagnostic entities to clearly separate `Tamper fault`, `Inhibition` and `Isolation`.

### Validated

Real SPC4300 hardware testing with a TYPE1 keypad validated:

- `INPUT=0002` / `0000` as the X-BUS keypad physical tamper fault state;
- `INHIBIT=0002` / `0000` as the X-BUS keypad tamper inhibition state;
- `ISOLATE=0002` / `0000` as the X-BUS keypad tamper isolation state;
- event `5314` / `5315` as immediate tamper inhibition / de-inhibition;
- event `5316` / `5317` as immediate tamper isolation / de-isolation;
- event-driven state changes are immediate, while periodic X-BUS polling reconciles the state if needed.

### Development

- Added regression coverage for X-BUS tamper status masks and event-driven inhibition/isolation state changes.
- Release validation passes 181 tests with 90.08% total coverage.

**Full Changelog**:
https://github.com/minimicro34/ha-spc-flexc/compare/v1.1.0...v1.1.1

---

## [1.1.0] - 2026-09-17

### Added

- Added dynamic discovery and Home Assistant representation of SPC X-BUS peripherals.
- Added validated X-BUS family mapping for SPC keypads, comfort keypads, SPCE650 I/O expanders, SPCE450 output expanders and SPCA210 door controllers.
- Added X-BUS auxiliary voltage/current and tamper diagnostics where reported by SPC.
- Added SPC zone inhibition and isolation controls with dedicated Home Assistant switches.
- Added Mapping Gate discovery, state monitoring and Home Assistant output switches.
- Added door status support and additional SPC device metadata.
- Added dynamic entity discovery when zones, X-BUS devices or Mapping Gates appear after initial setup.
- Added read retry handling for read-only FLEXML status requests.
- Added additional FlexC, ATS/ATP, panel and hardware diagnostics.

### Changed

- Reworked coordinator state discovery and refresh handling for areas, zones, doors, X-BUS devices and Mapping Gates.
- Improved FLEXML parsing and FlexC connection/message handling.
- Zone inhibition and isolation commands verify SPC capability fields before changing state and refresh the resulting SPC state after the command.
- Mapping Gate commands refresh and confirm the reported output state after a change.
- X-BUS entity presentation now exposes useful operational information while retaining lower-level fields in diagnostics.
- Expanded English and French translations for the new entities and controls.

### Safety

- State-changing FlexC commands remain deliberately non-retriable after an uncertain communication failure.
- Zone inhibition is only sent when SPC explicitly reports the corresponding inhibit/de-inhibit capability.
- Zone isolation is only sent when SPC explicitly reports the corresponding isolate/de-isolate capability.
- Mapping Gate state changes require a known discovered output and verify the resulting reported state.
- Read-only requests may use bounded retry/recovery handling without changing panel state.

### Validated

Real SPC hardware testing validated:

- zone `ACTION=0` — inhibit;
- zone `ACTION=1` — de-inhibit;
- zone `ACTION=2` — isolate;
- zone `ACTION=3` — de-isolate;
- `ISOLATED=1` as the canonical zone isolation state;
- `ISOLATE_ALLOWED=1` and `DEISOLATE_ALLOWED=1` as isolation capability fields;
- X-BUS TYPE1 keypad physical tamper, tamper inhibition and tamper isolation states;
- X-BUS peripheral identification for tested SPC keypad, comfort keypad, SPCE650, SPCE450 and SPCA210 hardware;
- Mapping Gate discovery, state monitoring and output control.

Some X-BUS fields remain hardware-dependent. Unknown or unvalidated protocol values are kept as diagnostics rather than assigned guessed semantics.

### Development

- Expanded automated coverage across integration setup/unload, FlexC connection and message handling, FLEXML parsing, coordinator updates, discovery, diagnostics, sensors, binary sensors, switches, Mapping Gates, X-BUS and zone controls.
- CI now runs coverage separately from the standard `make check` quality suite.
- Coverage threshold is enforced at 80% by `make coverage`.
- Release validation reached 90.03% total coverage.
- Updated contributor guidance to distinguish formatting, standard quality checks and coverage validation.

**Full Changelog**:
https://github.com/minimicro34/ha-spc-flexc/compare/v1.0.3...v1.1.0

---

## [1.0.3] - 2026-08-19

### Added

- Added real-time SPC area mode updates from unsolicited FlexC events.
- Added handling of validated SPC Full Set (`3504`) and Unset (`3501`) area events.

### Changed

- Area alarm entities now update immediately when the SPC reports a Set or Unset event.
- Global alarm state now follows real-time area state changes instead of waiting for the next coordinator refresh.
- Area updates continue to use SPC-reported events as the source of truth; no optimistic alarm state is introduced.

### Validated

Real SPC hardware testing validated:

- Full Set area event: `3504`;
- Unset area event: `3501`;
- area identification through `AREA_ID`;
- immediate individual area state updates;
- immediate global alarm state recalculation from updated area states.

### Development

- Added automated tests for SPC area Set / Unset FlexC events.

**Full Changelog**:
https://github.com/minimicro34/ha-spc-flexc/compare/v1.0.2...v1.0.3

---

## [1.0.2] - 2026-08-19

### Added

- Added real-time FlexC event handling for SPC panel 230 V mains faults.
- Added real-time FlexC event handling for SPC panel battery faults.
- Added real-time FlexC event handling for SPC panel enclosure tamper faults.
- Added real-time Engineer / Installer mode updates from unsolicited FlexC events.
- Added zone tamper fault and restoration handling from FlexC events.
- Added dynamic X-BUS device tamper diagnostics.
- Added X-BUS tamper isolation state tracking.
- Added active fault information when SPC refuses an arming operation with
  reason `2007`.
- Added automated tests for panel, zone and X-BUS FlexC event handling.

### Changed

- Panel fault entities now update from unsolicited FlexC events without waiting
  for the next coordinator refresh.
- Zone tamper state can now be updated directly from SPC FlexC events.
- SPC reason `2007` error reporting now includes known active panel faults when
  available.

### Diagnostics

- Added `230 V mains fault` diagnostic binary sensor.
- Added `Panel battery fault` diagnostic binary sensor.
- Added `Panel tamper` diagnostic binary sensor.
- Added dynamically discovered X-BUS tamper and tamper-isolation diagnostic
  entities.

### Validated

Real SPC hardware testing validated the following FlexC event pairs:

- Panel 230 V mains fault / restoration: `5000` / `5001`.
- Panel battery fault / restoration: `5006` / `5007`.
- Panel enclosure tamper fault / restoration: `5206` / `5207`.
- Zone tamper fault / restoration: `1008` / `1108`.
- X-BUS tamper fault event: `5312`.
- X-BUS tamper isolation / isolation restoration: `5316` / `5317`.
- X-BUS event `5317` is deliberately treated as restoration of the isolation
  state and does not clear the physical X-BUS tamper fault.

### Development

- Extended automated event handling and alarm-control tests.
- Test suite now contains 39 passing tests.

**Full Changelog**:
https://github.com/minimicro34/ha-spc-flexc/compare/v1.0.1...v1.0.2

---

## [1.0.1] - 2026-08-18

### Added

- Added a Home Assistant reconfiguration flow.
- SPC FlexC connection settings can now be changed directly from the Home
  Assistant UI without removing and recreating the integration.
- Existing configuration values are automatically pre-filled when opening the
  reconfiguration form.
- Added English and French translations for the reconfiguration flow.
- Added automated config flow tests.
- Added documentation for the separate SPC FlexC Lovelace dashboard card.
- Added native SPC FlexC branding for Home Assistant.

### Changed

- SPC address can now be changed from Home Assistant.
- FlexC TCP port can now be changed from Home Assistant.
- AES-256 encryption key can now be changed from Home Assistant.
- Command Profile username and password can now be changed from Home Assistant.
- Config entries now use the SPC panel serial number as their stable unique
  identifier instead of the panel IP address.
- Existing config entries using the SPC IP address as their unique identifier
  are automatically updated to the panel serial number after a successful
  panel refresh.

### Fixed

- Changing the SPC panel IP address no longer changes the logical identity of
  the SPC installation in Home Assistant.
- Duplicate SPC hosts are rejected during initial configuration and
  reconfiguration.

### Documentation

- Added Home Assistant reconfiguration instructions.
- Added a link to the separate `ha-spc-flexc-card` project.
- Documented the SPC FlexC Card as a HACS Dashboard repository.

### Alarm control

No changes were made to the validated alarm-control behaviour introduced in
v1.0.0.

Individual and global Full Set / Unset, arming prechecks, SPC reason decoding
and the no-automatic-retry safety behaviour remain unchanged.

**Full Changelog**:
https://github.com/minimicro34/ha-spc-flexc/compare/v1.0.0...v1.0.1

---

## [1.0.0] - 2026-08-18

🎉 **First stable release of SPC FlexC for Home Assistant.**

SPC FlexC provides native communication between compatible SPC alarm panels
and Home Assistant using the FlexC protocol, without requiring an additional
SPC gateway.

### Added

#### FlexC protocol

- Native FlexC receiver implemented directly in Home Assistant.
- AES-256 encrypted FlexC communication.
- FlexC connection handshake.
- Connection acknowledgement handling.
- FlexC polling and acknowledgement handling.
- Encrypted message processing.
- FLEXML command/reply transport.
- FlexC connection lifecycle management.
- Processing of unsolicited FlexC events.

#### Home Assistant integration

- Home Assistant UI configuration flow.
- Configuration of:
  - SPC address;
  - FlexC TCP port;
  - AES-256 encryption key;
  - Command Profile username;
  - Command Profile password.
- Coordinator-based SPC state management.
- Dynamic discovery of SPC areas.
- Dynamic discovery and monitoring of SPC zones.
- Home Assistant device grouping.
- English translations.
- French translations.
- HACS-compatible repository structure.

#### Alarm control

- Native Home Assistant `alarm_control_panel` entities for SPC areas.
- Global SPC alarm control panel.
- Individual area Unset / Disarm.
- Individual area Full Set / Arm Away.
- Part Set A / Arm Home when enabled by the SPC area.
- Part Set B / Arm Night when enabled by the SPC area.
- Global Full Set across discovered SPC areas.
- Global Unset across discovered SPC areas.
- SPC area mode mapping:
  - `MODE=0` — Unset / Disarmed;
  - `MODE=1` — Part Set A / Armed Home;
  - `MODE=2` — Part Set B / Armed Night;
  - `MODE=3` — Full Set / Armed Away.
- Area change-mode capability precheck before arming.
- Global precheck of all areas before the first global Full Set command is sent.
- Refresh of SPC state following mode-changing operations.

#### Arming error handling

- Human-readable Home Assistant errors when SPC refuses an arming operation.
- Automatic decoding of validated SPC not-ready reasons in the form `1000 + zone_id`.
- Automatic lookup of the blocking zone in coordinator zone data.
- Zone name and zone ID included in Home Assistant error messages.
- Safe fallback to `Zone <id>` when a zone name is unavailable.
- Dedicated handling of SPC reason `10006` for Engineer / Installer mode.
- Generic fallback for unknown SPC reason codes.
- English translated alarm-control exceptions.
- French translated alarm-control exceptions.

#### Global alarm safety

- All discovered areas are prechecked before global Full Set begins.
- Global Full Set is aborted before the first Set command if any area is known
  to be unable to arm.
- State-changing FlexC commands are deliberately never automatically retried.
- Global operation errors preserve visibility of incomplete operations.
- Individual area states remain available for verification after a global
  operation.

#### Area information

- Area ID.
- SPC operating mode.
- Human-readable mode name.
- Part Set A capability.
- Part Set B capability.
- Last Set timestamp where reported by SPC.
- Last Set user ID where reported by SPC.
- Last Set user name where reported by SPC.
- Last Unset timestamp where reported by SPC.
- Last Unset user ID where reported by SPC.
- Last Unset user name where reported by SPC.
- Last alarm information where reported by SPC.
- Internal bell state where reported by SPC.
- External bell state where reported by SPC.

#### Zones

- SPC zone discovery.
- Zone state monitoring.
- Zone metadata used for area arming error resolution.
- Live zone updates from supported FlexC events.

#### Diagnostics

- SPC panel diagnostic information.
- Panel summary processing.
- SPC alert status processing.
- FlexC ATS communication diagnostics.
- Support for diagnostic information reported by the panel.
- Graceful handling of optional diagnostic fields that are not available on
  every SPC installation.

#### Development

- Automated Python compilation checks.
- Ruff formatting checks.
- Ruff linting.
- Type checking.
- Automated tests.
- Hassfest validation.
- Repository-wide `make check` validation workflow.
- Contribution guidelines.
- Security guidance for real SPC panel testing.

### Safety

SPC FlexC v1.0 deliberately applies additional safeguards to alarm
state-changing commands.

#### No automatic command retry

A timeout does not guarantee that an SPC state-changing command was not
executed.

For this reason, commands such as Full Set and Unset are not automatically
resent after an uncertain communication failure.

This prevents a command from being executed twice because a reply was lost.

#### Individual arming precheck

Before sending an arming command, the integration asks the SPC panel whether
the requested mode change is currently allowed.

If SPC reports that the area is not ready, the state-changing command is not
sent.

#### Global arming precheck

Before global Full Set:

1. every discovered area is checked;
2. all prechecks must succeed;
3. only then are individual Full Set commands sent.

If any precheck fails, global arming stops before the first Set command.

### Validated

The v1.0 FlexC implementation has been validated against a real SPC
installation for:

- FlexC TCP connection;
- encrypted FlexC communication;
- connection handshake;
- polling;
- FLEXML request/reply handling;
- panel summary retrieval;
- alert status retrieval;
- area status retrieval;
- zone status retrieval;
- FlexC ATS status retrieval;
- individual area Full Set;
- individual area Unset;
- global Full Set;
- global Unset;
- resulting area state verification;
- refusal of arming when a zone is not ready;
- identification of the blocking zone from the SPC reason code;
- refusal of arming while Engineer / Installer mode is active;
- Home Assistant translated error reporting.

A complete real-panel Full Set / Unset cycle was validated using
`MODE 0 → MODE 3 → MODE 0`.

### Authentication

The validated v1.0 configuration uses an SPC FlexC Command Profile with
**Authentication mode: Command User Only**.

French SPC interfaces may display this as
**Utilisateur Commandes seulement**.

The Command Profile username and password are configured in Home Assistant and
used for FLEXML command authentication.

### Known limitations

#### Global Full Set is not atomic

The validated FlexC interface changes individual SPC areas.

Global Full Set is therefore implemented as coordinated individual area
operations rather than a single atomic all-areas SPC command.

All areas are prechecked first, but a communication failure or panel state
change after the prechecks can theoretically result in a partially completed
global operation.

State-changing commands are not automatically retried.

#### Command Profile user attribution

SPC can attribute FlexC Set/Unset operations authenticated through a Command
Profile to an internal Command Profile user.

The SPC event log may still identify the ATS / ATP Command Profile as the
technical origin, while user-related fields and native SMS notifications show
the internal Command Profile user.

This behaviour is generated by the SPC panel.

#### SPC User Only authentication

`SPC User Only / Utilisateur SPC seulement` authentication is not part of the
validated v1.0 configuration.

The supported and validated configuration for v1.0 is **Command User Only**.

#### Part Set support

Part Set A and Part Set B are only available when enabled and reported as
supported by the corresponding SPC area.

#### Hardware-dependent diagnostics

Diagnostic availability depends on:

- SPC panel model;
- firmware version;
- installed modules;
- communication configuration;
- optional hardware.

Not every SPC installation exposes every diagnostic field.

---

## Future development

Possible future improvements include:

- additional SPC diagnostic entities;
- additional FlexC event decoding;
- additional optional SPC hardware support;
- RF module diagnostics where exposed by SPC;
- modem diagnostics where exposed by SPC;
- additional FLEXML capabilities;
- enhanced Home Assistant alarm presentation;
- a dedicated SPC Lovelace card.

Safety rules introduced in v1.0 for state-changing commands will remain a core
design requirement for future alarm-control features.
