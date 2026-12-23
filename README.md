# SPC FlexC

> Native SPC alarm integration for Home Assistant using the FlexC protocol.

<p align="center">

[![GitHub Release](https://img.shields.io/github/v/release/minimicro34/ha-spc-flexc)](https://github.com/minimicro34/ha-spc-flexc/releases)
[![CI](https://github.com/minimicro34/ha-spc-flexc/actions/workflows/ci.yml/badge.svg)](https://github.com/minimicro34/ha-spc-flexc/actions/workflows/ci.yml)
[![Hassfest](https://github.com/minimicro34/ha-spc-flexc/actions/workflows/hassfest.yml/badge.svg)](https://github.com/minimicro34/ha-spc-flexc/actions/workflows/hassfest.yml)
[![HACS](https://img.shields.io/badge/HACS-Default-blue.svg)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![Compatibility report](https://img.shields.io/badge/Compatibility-Report-41BDF5.svg)](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-☕-FFDD00?logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/minimicro34)
[![License](https://img.shields.io/github/license/minimicro34/ha-spc-flexc)](LICENSE)

</p>

<p align="center">
  🔐 Alarm control • 🏠 Areas • 🚪 Zones • 🔌 Outputs • 🧩 X-BUS • 📡 FlexC • 🩺 Diagnostics
</p>

---

SPC FlexC is a custom Home Assistant integration for compatible **SPC alarm panels**.

It implements a native FlexC receiver directly inside Home Assistant. The SPC panel connects directly to Home Assistant through its FlexC communication path, allowing Home Assistant to retrieve panel information, monitor areas and zones, discover X-BUS hardware, receive events and control supported alarm and output functions without an additional SPC gateway.

> [!IMPORTANT]
> SPC FlexC can change the state of your alarm system.
>
> State-changing commands are never retried blindly after an uncertain communication failure. A bounded retry is only allowed when a fresh SPC status read can first prove that the requested effect was not applied; otherwise the outcome remains uncertain and the command is not replayed. The integration also checks SPC-reported capabilities before sending supported alarm, inhibition and isolation commands.

---

## Contents

- [Features](#features)
- [Supported systems](#supported-systems)
- [Compatibility](#compatibility)
  - [Home Assistant compatibility testing](#home-assistant-compatibility-testing)
- [Requirements](#requirements)
- [Installation](#installation)
- [SPC configuration](#spc-configuration)
- [Home Assistant configuration](#home-assistant-configuration)
- [Reconfiguration](#reconfiguration)
- [Available entities](#available-entities)
  - [Doors](#doors)
  - [Ethernet traffic counters](#ethernet-traffic-counters)
  - [Users, user profiles and calendars](#users-user-profiles-and-calendars-read-only)
  - [Wireless (RF) diagnostics](#wireless-rf-diagnostics)
  - [Recent FlexC events](#flexc-event-id-diagnostics-optional)
- [SPC FlexC Card](#spc-flexc-card)
- [Alarm control](#alarm-control)
- [Area arming history and user aliases](#area-arming-history-and-user-aliases)
- [Zone inhibition, isolation and restoration](#zone-inhibition-isolation-and-restoration)
- [Mapping Gates / outputs](#mapping-gates--outputs)
- [X-BUS](#x-bus)
- [Panel logs](#panel-logs)
- [Panel clock](#panel-clock)
- [Diagnostics](#diagnostics)
- [Security recommendations](#security-recommendations)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Contributing](#contributing)
- [Disclaimer](#disclaimer)
- [Support](#support)
- [License](#license)

---

## Features

### FlexC

- 📡 Native FlexC receiver implemented directly in Home Assistant
- 🔐 Fixed AES-256 encrypted FlexC communication with automatic detection of known AES-CBC IV variants and an optional advanced custom IV
- 🔄 FlexC connection lifecycle management
- 💓 FlexC polling and acknowledgements
- 📥 FLEXML command/reply handling
- ⚡ Processing of unsolicited FlexC events
- 📶 FlexC ATS / ATP communication monitoring
- 🔁 Bounded recovery/retry handling for read-only status requests
- ♻️ Command-timeout recovery through session invalidation, fresh SPC reconnect/handshake/POLL synchronization and a new valid command context

### Alarm

- 🏠 Automatic SPC area discovery
- 🚪 Automatic SPC zone discovery
- 🔓 Individual area Unset / Disarm
- 🔒 Individual area Full Set / Arm Away
- 🏡 Part Set A / Arm Home when supported
- 🌙 Part Set B / Arm Night when supported
- 🛡️ Global Full Set and Global Unset, with consistent aggregate states for homogeneous Part Set A/B modes
- ✅ SPC capability prechecks before mode-changing operations
- 🚫 Automatic arming refusal when an area is not ready
- 🚪 Identification of the zone preventing arming when reported by SPC
- 🛠️ Engineer / Installer mode detection
- ⚡ Live state updates from supported FlexC events
- 🚨 Latched `triggered` state for intrusion events (`1000` and `1001`), cleared on confirmed disarming
- 🔎 Triggering zone IDs and names exposed on individual area and aggregate alarm entities
- 🧭 Successive confirmed alarm zones are accumulated; physical input changes during entry delay alone do not mark an intrusion

### Zones

- Live zone state monitoring
- Individual zone binary sensor attributes `intrusion_active` (currently active intrusion) and `intrusion_triggered` (latched until disarming)
- Zone inhibition and de-inhibition controls when explicitly allowed by SPC
- Zone isolation and de-isolation controls when explicitly allowed by SPC
- Zone restoration through a dedicated Home Assistant button when SPC reports `RESTORE_ALLOWED=1`
- Dynamic creation of supported Home Assistant control entities

### X-BUS

- Dynamic discovery of X-BUS peripherals reported by SPC
- Validated identification of tested SPC keypad, comfort keypad, SPCE650, SPCE450 and SPCA210 hardware
- Auxiliary voltage/current information where reported
- Independent X-BUS tamper fault, inhibition and isolation diagnostics with real-time event updates and status reconciliation
- Device-specific metadata retained in Home Assistant diagnostics

### Outputs and access control

- Mapping Gate discovery
- Mapping Gate state monitoring
- Home Assistant switch entities for discovered Mapping Gates
- Resulting output state verification after commands
- Door status monitoring for discovered access-control doors
- More responsive access-control door status updates after FlexC DRS event `3012`.
- Validated door actions: temporary open, permanent open/free access, normal mode and forced lock
- Persistent door-mode verification and bounded timeout recovery
- Door position, exit button and last access per door, from the panel's own door configuration, door status and door events
- Last observed access retained across Home Assistant restarts, with locally configured user aliases

### Diagnostics and journals

- Panel clock offset, administrator-confirmed manual synchronization and optional automatic correction
- Four raw Ethernet traffic counters and four separate estimated cumulative traffic sensors, with localized units in the card; last observed boot and elapsed-time diagnostics (enabled by default for new installs)
- Wireless (RF) diagnostics and observed wireless events, where exposed by the panel
- Optional read-only panel users, user profiles and calendars, with calendars as Home Assistant calendar entities
- Recent FlexC event history with descriptions from the shared 608-event catalogue
- Eight read-only panel journals through the administrator-only Logs tab and `spc_flexc.get_log` action, including wireless, access and network logs

### Home Assistant

- Native `alarm_control_panel` entities
- Zone, switch, sensor and binary sensor entities
- Dynamic entity discovery
- Home Assistant device grouping
- UI configuration and reconfiguration flows
- HACS-compatible repository structure
- English, French, Italian, Swedish and German translations for both the integration and bundled card

---

## Supported systems

SPC FlexC is designed for SPC intrusion panels supporting the FlexC protocol.

Actual feature availability depends on the panel model, firmware, installed modules, Command Profile permissions and SPC configuration.

---

## Compatibility

| Component | Supported |
| --- | --- |
| Home Assistant | ✅ |
| HACS | ✅ |
| SPC FlexC | ✅ |
| Fixed AES-256 FlexC encryption | ✅ |
| Automatic encryption key negotiation | Not supported |
| Automatic AES-CBC IV compatibility detection | ✅ Historical and key-derived variants; optional custom IV (advanced, real-panel validation pending) |
| Areas | ✅ |
| Zones | ✅ |
| Full Set / Unset | ✅ |
| Global Full Set / Unset | ✅ |
| Part Set A / B | ✅ When enabled by the area |
| Zone inhibition | ✅ When allowed by SPC |
| Zone isolation | ✅ When allowed by SPC |
| Zone restoration | ✅ When `RESTORE_ALLOWED=1` |
| Mapping Gates / outputs | ✅ |
| X-BUS discovery | ✅ |
| FlexC events | ✅ |
| Intrusion `triggered` state and triggering zone identification | ✅ |
| Per-zone intrusion attributes | ✅ |
| Panel diagnostics | ✅ |
| FlexC ATS / ATP diagnostics | ✅ |
| Ethernet traffic counters | ✅ When supported by the panel; enabled by default |
| Users, user profiles and calendars | ✅ Read-only, where permitted; optional, off by default |
| Wireless (RF) diagnostics | ✅ Where reported by the panel |
| Door contact, exit button and last access | ✅ Where supported and configured |
| Panel logs | ✅ Administrator-only, where supported |
| Panel clock synchronization | ✅ Manual and opt-in automatic, where permitted |

### Home Assistant compatibility testing

The supported Home Assistant minimum is **2026.11.0**, validated by the fixed Minimum channel. Older versions may still work but are outside the current tested support policy. Automated compatibility checks run daily against available Home Assistant environments. See the [Home Assistant compatibility report](https://github.com/minimicro34/ha-spc-flexc/blob/compatibility-report/COMPATIBILITY.md) for tested commits, versions, results, test counts and coverage. Automated results do not replace real-hardware validation.

---

## Requirements

You need:

- Home Assistant 2026.11.0 or newer (supported minimum);
- a compatible SPC panel with FlexC support;
- network connectivity between the SPC panel and Home Assistant;
- an available FlexC ATS / ATP configuration;
- a manually configured, fixed AES-256 FlexC encryption key;
- a dedicated SPC Command Profile;
- a command username and password.

Home Assistant must be reachable by the SPC panel on the configured FlexC TCP port. The port configured in the SPC ATP and Home Assistant must be identical. A typical port is `52000`, but another available TCP port may be used.

---

## Installation

### HACS

1. Open **HACS → Integrations** and search for **SPC FlexC** in the default HACS catalog.
2. Install **SPC FlexC**.
3. Restart Home Assistant.
4. Open **Settings → Devices & services → Add integration → SPC FlexC**.

### Manual installation

Copy `custom_components/spc_flexc` to `/config/custom_components/spc_flexc` and restart Home Assistant.

---

## SPC configuration

### FlexC communication path

Configure an SPC ATS / ATP using FlexC. The SPC panel initiates the TCP connection to Home Assistant, which acts as the FlexC receiver.

Configure the ATP destination with:

- the Home Assistant IP address;
- the TCP port configured in SPC FlexC;
- **Fixed Encryption** selected in the ATP's advanced encryption settings;
- the same manually configured AES-256 encryption key configured in Home Assistant.

Automatic encryption/key negotiation is not supported. Automatic IV detection is a separate receiver compatibility mechanism that uses the configured fixed key; it does not negotiate or replace that key. For the panel-side encryption setting, see [Henrik's SPC panel setup guide — Set the encryption key](https://github.com/henrikekblad/spc-flexc-home-assistant/blob/main/docs/panel-setup.md#5-set-the-encryption-key). Follow the configuration requirements in this README for the other settings.

Make sure the destination is reachable, the TCP port is not blocked and the ATS / ATP is enabled.

Starting with **v1.1.5**, an ATP client account set to `0` (automatic assignment) receives a nonzero account identifier in the FlexC CONNECT acknowledgement, following the behavior observed in the decompiled SPCLink receiver. Explicit nonzero ATP accounts are preserved. **This behavior still requires live validation on an SPC4300**; if the connection drops before the first POLL, use an explicit nonzero ATP account as a temporary workaround.

### Command Profile

Create a dedicated SPC Command Profile. The configuration validated for this integration uses:

```text
Authentication mode: Command User Only
```

On a French SPC interface:

```text
Mode Authentification : Utilisateur Commandes seulement
```

Use dedicated command credentials and enable only the FLEXML permissions required by your installation.

Read permissions are required for the panel and hardware status used by the integration. Users, user profiles and calendars additionally use `GET_USER_CONFIG`, `GET_USER_PROFILE_CONFIG` and `GET_CALENDAR_CONFIG`; without them, those entities stay unavailable and the rest of the integration is unaffected. Alarm control requires area change-mode permissions. Zone inhibition/isolation and Mapping Gate controls additionally require the corresponding commands to be permitted by the Command Profile.

> [!IMPORTANT]
> `SPC User Only / Utilisateur SPC seulement` has not been validated as the authentication mode for this integration.

> [!NOTE]
> **Firmware-specific authentication findings (SPC 3.14.1):** Authentication error `54` may occur when credentials accepted by the panel's web interface are rejected over FlexC. If authentication fails, verify the configured credentials and command-user settings. Behavior may vary across SPC firmware versions.
>
> If panel-user credentials produce error `54`, check **Communications → FlexC → ATS Command Profile**: the **Command User or Panel User** setting and the Command Profile's own credentials may affect authentication. This is distinct from the **Command User Only** configuration validated above. See [Henrik's SPC panel setup guide](https://github.com/henrikekblad/spc-flexc-home-assistant/blob/main/docs/panel-setup.md) for details.

---

## Home Assistant configuration

After installation, add **SPC FlexC** from **Settings → Devices & services**.

The configuration flow asks for:

- SPC address;
- FlexC TCP port;
- AES-256 key;
- Command Profile username;
- Command Profile password.

The collapsed **Advanced settings** section contains an optional custom encryption IV (initialization vector). For normal installations, leave it empty: the receiver automatically detects the two known variants. If your panel requires another IV and you already know its value, enter its 16 raw bytes as exactly 32 hexadecimal characters. It is an additional candidate, not an override of the existing automatic detection. The field is masked in the form, but saved in the Home Assistant configuration entry; protect your backups and never share the value.

After setup, the SPC panel should establish its FlexC connection to Home Assistant.

---

## Reconfiguration

Connection settings can be changed without removing and recreating the integration.

Open **Settings → Devices & services → SPC FlexC → Reconfigure** to change the SPC address, FlexC TCP port, AES-256 key or Command Profile credentials. Expand **Advanced settings** to add, change or clear a custom IV; clearing it restores the default automatic detection without removing the integration.

After a successful panel refresh, the SPC panel serial number is used as the stable config-entry unique identifier. This allows the panel IP address to change without changing the logical identity of the SPC installation in Home Assistant.

---

## Available entities

After a complete discovery, the integration removes orphaned area, zone and empty area-device registry entries that are no longer reported by the panel.

The exact entities depend on the SPC panel, its configuration, capabilities and installed hardware.

### Alarm control panels

An `alarm_control_panel` entity is created for every discovered SPC area, together with a global SPC alarm control panel representing the complete installation.

### Zones

Discovered zones are represented in Home Assistant and are also used to resolve SPC arming refusal reasons. When SPC explicitly reports the relevant capabilities, dedicated switches are dynamically created for zone inhibition and isolation. A dedicated **Restore** button is also created for each zone and becomes available only while SPC explicitly reports `RESTORE_ALLOWED=1`.

### Mapping Gates

Discovered Mapping Gates are represented as Home Assistant switches. Their friendly names are taken from SPC when available.

### Doors

Each discovered access-control door has buttons for the door modes the panel offers: temporary open, permanent open/free access, normal mode and forced lock. A button is unavailable while the panel reports that action as not allowed for the door (`LOCK_ALLOWED`, `UNLOCK_ALLOWED`, `NORMAL_ALLOWED`, `MOMENTARY_ALLOWED`); when the panel does not report a flag, the button stays available.

Each door also has three entities. They are additive: the existing door entities, their unique IDs and their `dps_input`/`drs_input` attributes (the panel's raw values) are unchanged.

- **Door** (binary sensor, device class `door`): whether the door is open. From the door contact (`DPS_INPUT`) and the contact type in the door configuration; a normally-open contact is read the other way round. While the contact type is unknown, the polled contact is not interpreted and only door events `3010`/`3011` give the position; that position is dropped after a reconnect, since events may have been missed.
- **Exit button** (binary sensor): whether the exit button (DRS) is pressed, from `DRS_INPUT` and the button type. Unknown until the door configuration is read; unavailable on a door configured to ignore its exit button.
- **Last access** (sensor): the latest access event observed by Home Assistant for the door: *entry granted*, *entry denied*, *exit granted* or *exit denied* (events `3000`–`3003`). The event ID, receipt timestamp and optional SPC user number are stored locally per integration entry and door, and restored after a restart once the door is discovered. The display name comes from the current [user aliases](#area-arming-history-and-user-aliases); the panel's user name, card data and PINs are not stored in this history. Events missed while Home Assistant is offline are not backfilled. A DRS input change alone does not establish an access grant.

The **Door** and **Exit button** sensors are unavailable while the FlexC connection is down, rather than show a stale value. The door mode and status keep coming from door polling and the `3012` refresh, as before.

The contact and exit-button types come from `CMD_GET_DOOR_CONFIG`. It is read once per door in the background after discovery, one door at a time, so it never delays discovery, polling or the `3012` refresh. A refused reply (the command not permitted by the Command Profile) or an invalid `ATTRIB` is not retried until the integration is reloaded; after a connection error or timeout the door is tried again after the next reconnect, up to three times. Without it the door works as before, and only the **Door** position (outside `3010`/`3011` events) and the **Exit button** stay unknown.

### X-BUS devices

X-BUS peripherals are dynamically grouped as Home Assistant devices. Tested device families can be identified as SPC keypads, comfort keypads, SPCE650 I/O expanders, SPCE450 output expanders and SPCA210 door controllers. Unknown hardware remains generic rather than being assigned guessed semantics.

### Diagnostics

Diagnostic entities are associated with the appropriate SPC devices and can include panel power/battery/tamper faults, modem/RF information, FlexC ATS/ATP state and X-BUS operational information.

Each discovered SPC zone also exposes separate **tamper** and **trouble** diagnostic binary sensors. These are independent from the zone's physical input (motion, opening, etc.). FlexC zone-event families `1200–1223` / `1300–1323` (tamper / restore) and `1800–1823` / `1900–1923` (trouble / restore) update the corresponding diagnostic states. Event suffixes identify the zone type, not an additional physical detector; events for unknown zone IDs do not create phantom zones. Zone alarms may remain latched until their explicit restore event. A normal PIR motion/rest state does not clear a latched tamper/trouble event.

Availability is hardware- and firmware-dependent.

### Panel status diagnostics

The **Panel status diagnostics** sensor exposes the timestamp of the latest successful `CMD_STATUS_PANEL` snapshot, with `system_alerts` and `ethernet` attributes. The bundled card shows these in a collapsible System section. Active conditions, latched alerts, inhibition and isolation are separate flags; a clear bit is not proof that the corresponding hardware is installed. This snapshot is distinct from real-time event-driven fault entities. Missing or failed reads leave the snapshot unknown without clearing existing fault entities. Ethernet values are reported configuration, not a connectivity test. No additional polling command or configuration write is introduced.

### Ethernet traffic counters

Four diagnostic sensors show the panel's Ethernet traffic counters from `GET_ETHERNET_STATUS`: packets and bytes sent and received. They are read with the panel update, at most every 5 minutes, and only while at least one raw or cumulative Ethernet counter sensor is enabled. The read follows `CMD_STATUS_PANEL` when the panel answered it, also with an unsupported or unreadable reply; after a transport failure there the read is skipped and the counters become unavailable.

The counters start again from 0 when the panel restarts, which `total_increasing` treats as a reset. A 32-bit rollover of transmitted bytes was reported on SPC4300 firmware 3.14.1; the width of the other counters remains unconfirmed. If a counter wraps, Home Assistant also treats it as a reset: the traffic between the last read before the wrap and the wrap itself is not counted in the long-term statistics.

Four additional estimated cumulative sensors count traffic observed after the initial complete sample, starting at zero. They preserve their totals across Home Assistant restarts. A plausible isolated 32-bit TX bytes rollover is accounted for only during continuous observation; simultaneous decreases of all four counters or a dated observed boot event are treated as a reset. Unknown decreases and long gaps may lose increments rather than inventing traffic. These estimates are not exact lifetime totals. The original entities and Recorder statistics are unchanged.

Two boot diagnostics show the last dated FlexC system boot event actually observed and the elapsed time since it. Neither is a native uptime counter; a missed event may leave the last observed date stale. There is no automatic panel journal read or new network command. All ten Ethernet and boot diagnostic entities are enabled by default for new registry entries. Existing enabled or disabled registry choices are preserved; users can disable any diagnostic entity. A new installation therefore performs the existing read-only Ethernet polling by default when supported, without increasing its frequency or adding a command.

The panel reports no error or drop counters, so a packet lost on the network does not show here. A reply that says the command is not available stops the read until the next FlexC session; any other failed read makes the sensors unavailable until the next read.

The bundled card displays these counters in a collapsible **Ethernet network** section of the **System** tab, with independent availability indicators for raw and cumulative counters (four each). The two observed boot diagnostics appear beside the panel clock, outside the Ethernet section. The card formats the elapsed time in localized seconds, minutes, hours or days (up to two adjacent units, for example 5 min 59 s); the sensor retains its native seconds unit for statistics and automations. Manage the desired diagnostic entities under **Settings → Devices & services → SPC FlexC → Entities**, then reload the integration or dashboard if needed. Missing and unavailable values are distinguished; the card only displays existing Home Assistant entity states and does not request additional panel reads. Packet counts and data sizes are formatted for the card language, using decimal units for byte/SI states and binary units for explicitly IEC states; entity values and statistics are unchanged.

### Users, user profiles and calendars (read-only)

The integration can read the panel's users, user profiles and calendars. Nothing is written to the panel. All three are **off by default**, so an upgrade sends no new commands to the panel until you turn them on:

- **Users** (diagnostic sensor, disabled by default): the number of users, with each user's number, name, user profiles, validity dates, whether a card is assigned and the keypad language as attributes. PINs, card numbers and web passwords are dropped while the reply is parsed: they are never kept, logged or shown. Enable the sensor under **Settings → Devices & services → SPC FlexC → Entities**.
- **User profiles** (diagnostic sensor, disabled by default): the number of profiles, with each profile's name, areas, calendar and the doors it has a setting for. Enable it the same way.
- **Calendars**: turn on **Read the panel calendars** in the integration options (**Configure**). One calendar entity is then added per panel calendar, also for calendars added on the panel later. Turning the option off removes the calendar entities and stops the reads. While it is off, the integration does not load Home Assistant's calendar component either.

A calendar entity shows the periods from the panel's week types and week times; an exception day of the calendar replaces the week times on its days. A time without an end in the panel is shown as a one-minute event. Times are placed in Home Assistant's time zone: a period that crosses a daylight saving change keeps its real length, and a time in the hour skipped when the clocks go forward starts when that hour ends. **The calendars show the schedules configured in the panel. They do not show or guarantee who actually has access at a given moment**: that also depends on the users, their profiles, validity dates and the panel's own rules.

Each part is read only while it is on and an entity showing it is enabled. The users are also forgotten at the next panel update once the Users sensor is disabled, also while the panel cannot be reached. A part is read at start-up, again when the panel's last configuration change times (`TIME_USERS`, `TIME_SYSCFG` in the panel summary) move, and at least once a day in case a change moved neither. A change made on the panel's web page or a keypad therefore normally appears within a few panel updates.

The read follows the Ethernet counters in the panel update, and is skipped when the panel did not answer them. At most one part is read per update and each command is sent once, with the normal command deadline and no retry within the update, so an alarm command waits for at most one of these replies. Nothing is sent unless the command can go out at once: the read never waits for the panel to reconnect.

- A command refused by the Command Profile (not available or not permitted) makes that part unavailable until the next FlexC session.
- An unreadable reply, another error code or a FlexC error message keeps the last values and waits 15 minutes before that part is read again. A lost connection is never followed by a quick retry, also not in the next FlexC session: it waits 15 minutes, and every further loss in a row twice as long (at most a day). A reply after which the session changed while it was waited on for the whole deadline counts as a slow reply (below).
- A reply slower than the command deadline also ends the FlexC session. A first one waits 15 minutes like the failures above; every further one in a row waits twice as long (30 minutes, an hour, …, at most a day), also when the configuration changes in between. Only a reply that arrives starts the count again. A user list too large to arrive within the deadline therefore stays unavailable rather than ending the session again and again.
- When a read fails after an earlier one succeeded, the entities keep the last values read and set the attribute `stale` to `true`; `last_read` shows when the values were read. A failed refresh is therefore never shown as an empty list or a calendar without periods.
- None of these fails the update.

**Who can see this.** Home Assistant has no per-entity permissions: every Home Assistant user, and every dashboard or automation, can read the state and attributes of these entities, including user names and validity dates. Enable them only if that is acceptable for your installation. The lists, schedules and `last_read`/`stale` are kept out of the recorder, so they are not stored in the history database; only the entity states (counts, current calendar period) are recorded.

### Wireless (RF) diagnostics

The card's collapsible **Wireless (RF)** section groups available RF diagnostic entities, including RF jamming, and recent recognized wireless events when the optional Last FlexC event ID sensor is enabled. X-BUS RF type and version are shown where reported. The event-driven RF jamming state and the controller RF jamming flag in the panel status snapshot are distinct observations. Do not infer the presence of a wireless peripheral or its battery/signal status from an absent event or a clear flag.

The administrator-only wireless panel journal is available through the **Logs** tab when the panel supports it. It is an explicit read, not a live RF device inventory or automatic polling of individual wireless peripherals.

### PIR slow-read diagnostics (optional)

The **PIR Slow-Read** diagnostic sensor is disabled by default. Enable it under **Settings → Devices & services → SPC FlexC → Entities** to monitor slow PIR zone reads. It tracks the number of slow reads over a rolling one-hour window, the maximum observed read duration, and timestamped readings. The bundled SPC FlexC Card displays these diagnostics in a collapsible section of the **System** tab when available.

Read duration is measured separately from command synchronization and operation-lock waits, so a delayed operation does not automatically imply a slow SPC zone read. Occasional slow reads have been observed, particularly with multiple FlexC ATS connections to the same panel; the cause is not yet confirmed.

### FlexC event ID diagnostics (optional)

For testing unknown FlexC event IDs (for example WPAN, WRMT or WKP-SIM),
enable the **Last FlexC event ID** diagnostic sensor in Home Assistant under
**Settings → Devices & services → SPC FlexC → Entities**. This sensor is
**disabled by default** to avoid unnecessary state recording.

Its state is the most recent numeric `EV_ID`; attributes expose the matching
`area_id`, `zone_id`, a human-readable `event_description` when documented,
`event_origin`, `alarm_type`, `alarm_transition`, and the **20 most recent**
observed event identifiers with their decoded descriptions and classifications. Each recent event also includes its Home Assistant reception time (`received_at`) and, when discovered, the corresponding `area_name` and `zone_name` alongside the original numeric IDs.
This includes the zone input events `2100/2101`, the observed `2103/2107`
diagnostics, zone-type tamper/trouble and restore families, and selected
Wireless / X-BUS events. Unknown events retain their numeric ID without an
invented description. No raw EVENT XML, user names, passwords or device payloads are
retained in this diagnostic history. The history is in memory only and resets
when the integration reloads. It is intended for event discovery, not a
permanent audit log or an implementation of additional devices.

Diagnostic FlexC event classifications are historical observations, not persistent alarm states. The optional last-event diagnostic sensor may expose `alarm_type` and `alarm_transition` for validated keypad and user alarm events; these fields must not be interpreted as proof that an alarm is still active.

Routine PIR, EVENT and POLL resynchronization traces are logged at
`DEBUG`, not `INFO`. To capture detailed timing, enable DEBUG logging for
`custom_components.spc_flexc` temporarily.

---

## SPC FlexC Card

Starting with **SPC FlexC v1.1.2**, the SPC FlexC Card is bundled with this
integration. It is no longer distributed as a separate HACS Dashboard plugin.
The integration and bundled card versions are documented in the
[release notes](https://github.com/minimicro34/ha-spc-flexc/releases) and
[CHANGELOG.md](CHANGELOG.md).

The integration serves the bundled card at
`/spc_flexc/ha-spc-flexc-card.js?v=<version>&revision=<content-hash>` and automatically registers it as a
Lovelace JavaScript module when resources are managed in storage mode.
The `<version>` parameter corresponds to the installed bundled card version
and the revision identifies the bundled script content, including beta rebuilds with the same card version. Both are managed automatically for cache busting in storage mode. YAML-mode resources can use the current URL printed in the Home Assistant log.
The card supports alarm control, areas, detectors, doors, Mapping Gates,
X-BUS and system diagnostics. The bundled card preserves the physical detector
icon and displays separate tamper/trouble labels and counts in detector groups
and the general view. The **System** tab can show the recent FlexC event history
when the optional **Last FlexC event ID** sensor is enabled. The collapsible event panel shows a localized count (for example, **11 événements**) without repeating the section heading. If the sensor is disabled or missing, the card displays a localized activation hint. Recent events include their reception timestamp and discovered area/zone names alongside numeric IDs. The card maintains its own English, French, Italian, Swedish and German JavaScript translations, separate from Home Assistant integration translations. These observations
are not persistent alarm states. Use the custom card type
`custom:spc-flexc-card` in your dashboard.

The **Doors** tab exposes the available door commands and door contact, exit button and last observed access. The **System** tab also provides collapsible raw and estimated cumulative Ethernet counters, last observed boot and elapsed-time diagnostics, wireless diagnostics, recent events, and the panel clock with its signed offset and manual synchronization control. The administrator-only **Logs** tab reads the panel's own journals on demand; see [Panel logs](#panel-logs) for permissions and limitations. The recent-event diagnostic is separate from those journals.

### Screenshots

**General view**

![SPC FlexC Card - General view](docs/screenshots/general.png)

**Areas**

![SPC FlexC Card - Areas view](docs/screenshots/areas.png)

**Detectors**

![SPC FlexC Card - Detectors view](docs/screenshots/detectors.png)

**Outputs**

![SPC FlexC Card - Outputs view](docs/screenshots/outputs.png)

**System**

![SPC FlexC Card - System view](docs/screenshots/system.png)

### Migrating from the standalone HACS card

1. Update the SPC FlexC integration and restart Home Assistant.
2. In **Settings → Dashboards → Resources**, verify that the bundled
   `/spc_flexc/ha-spc-flexc-card.js?v=<version>&revision=<content-hash>` resource is registered, with `<version>` matching the installed bundled card.
   If a single legacy HACS resource exists, the integration migrates its
   resource URL automatically.
3. Uninstall the old **SPC FlexC Card** Dashboard repository from HACS.
   Remove any leftover legacy resource entries pointing to
   `/hacsfiles/ha-spc-flexc-card/` or `/local/community/ha-spc-flexc-card/`.
   Avoid loading two copies of the card, which register the same custom element.
4. Reload the browser with a hard refresh. Your existing card configuration
   does not need to be recreated.

If Lovelace uses **YAML-managed resources**, automatic registration is not
possible. Add the bundled URL as a `module` under
`lovelace: resources:` in `configuration.yaml` and remove the old URL.
Do not edit Home Assistant's `.storage` files manually.

### Frontend development

The canonical JavaScript sources and build tooling live in
[`frontend/`](frontend/). The card version has one editable source:
`frontend/package.json`. With Node.js 20 or later:

```bash
cd frontend
npm ci
npm run build
npm run check
```

The build updates `package-lock.json` and generates
`custom_components/spc_flexc/www/ha-spc-flexc-card.js`. The integration reads
the embedded card version for its Lovelace cache-busting URL. Commit source
changes and generated artifacts together; CI checks consistency rather than
rebuilding them.

From the repository root, run `make card-test` for Node.js regression tests.
`make check` includes these tests alongside Python checks; CI also runs the
frontend bundle check and `make coverage`.

The former
[standalone card repository](https://github.com/minimicro34/ha-spc-flexc-card)
is retained as development history.


---

## Alarm control

SPC FlexC maps the validated SPC area modes as follows:

| SPC mode | SPC meaning | Home Assistant |
| ---: | --- | --- |
| `0` | Unset | Disarmed |
| `1` | Part Set A | Armed Home |
| `2` | Part Set B | Armed Night |
| `3` | Full Set | Armed Away |

Part Set controls are only exposed when the corresponding capability is reported by SPC.

### Global alarm control

The global `alarm_control_panel` reports a standard Home Assistant alarm state only when all discovered SPC areas have a consistent, known arming mode. If the areas have different modes, its state is `unknown` because Home Assistant does not define a native mixed arming state. The `arming_summary` attribute explicitly reports `mixed` in that case. It can also report `disarmed`, `armed_away`, `armed_home`, `armed_night` or `unknown` according to the aggregate area modes. If any area mode is unavailable or unrecognized, the global state and `arming_summary` remain `unknown` rather than incorrectly indicating that the installation is disarmed. Individual area alarm entities continue to show their own modes.

Before Global Full Set, every discovered area is prechecked. If any precheck fails, the operation is aborted before the first Full Set command is sent. Only after all prechecks succeed are individual area commands sent.

Global Full Set is therefore coordinated but not atomic. A communication failure or panel state change after prechecks can still produce a partially completed operation. State-changing commands are not automatically retried.

### Arming errors

Validated SPC reasons in the form `1000 + zone_id` identify a zone preventing arming. The integration resolves the zone ID against discovered zones and reports it in the Home Assistant error when possible.

SPC reason `10006` is handled as Engineer / Installer mode preventing the requested arming operation. SPC reason `2007` is handled as an active system fault and known active diagnostic faults are included when available.

Unknown reason codes are preserved and are not assigned guessed meanings.

---

## Area arming history and user aliases

Each individual SPC area `alarm_control_panel` exposes the most recent confirmed arming and disarming events as attributes:

| Arming | Disarming | Meaning |
| --- | --- | --- |
| `last_arm_time` | `last_disarm_time` | SPC event timestamp |
| `last_arm_user_id` | `last_disarm_user_id` | SPC user identifier |
| `last_arm_user_name` | `last_disarm_user_name` | Original user name reported by SPC |
| `last_arm_user_display_name` | `last_disarm_user_display_name` | Display name, using a configured alias when available |

This history is stored and restored after Home Assistant restarts. It is populated from received SPC events, not reconstructed retroactively from older panel events. Existing `last_set_*` and `last_unset_*` attributes remain available.

### Configure user display names

Open **Settings → Devices & services → SPC FlexC → Configure** and find the **User aliases** multiline field. Enter **one mapping per line** in the format `ID=Name`, for example:

```text
1=Alice
2=Bob
9995=Home Assistant
9999=Engineer
```

Press **Enter** after each mapping to start a new line. Do not enter literal `\\n` characters, commas, semicolons, quotes or list markers. No spaces are needed around `=`; spaces **within a display name** are allowed. The ID must be a numeric SPC user ID, and each name must be non-empty. Save the options to apply the aliases, including to previously recorded area history.

Aliases only affect the `*_user_display_name` attributes. The original `*_user_name` and `*_user_id` attributes are preserved. Display names use the configured alias first, then a user name retrieved from SPC when available, then the name supplied by the event.

**Important:** An event attributed to the SPC Command Profile (for example user ID `9995`) identifies the technical command account, not necessarily the individual who initiated the operation in Home Assistant. An alias such as `9995=Home Assistant` is a display label, not proof of a person's identity.

---

## Zone inhibition, isolation and restoration

SPC FlexC exposes zone inhibition and isolation controls only when the SPC panel explicitly reports the corresponding capability. Zone restoration is likewise exposed only when the zone status explicitly reports `RESTORE_ALLOWED=1`.

Real-panel testing validated:

| Action | Meaning |
| ---: | --- |
| `0` | Inhibit |
| `1` | De-inhibit |
| `2` | Isolate |
| `3` | De-isolate |
| `4` | Restore |

`ISOLATED=1` is used as the canonical reported zone isolation state. `ISOLATE_ALLOWED=1` and `DEISOLATE_ALLOWED=1` are used as the corresponding capability fields.

The integration does not infer permission from unrelated status values. If the expected capability is not explicitly reported, the state-changing command is not sent.

Zone restore action `4` was validated end-to-end on an SPC4300: a zone at physical rest with a latched alarm reported `RESTORE_ALLOWED=1`; the restore command returned `RESULT=0`, the subsequent zone status returned to normal and `RESTORE_ALLOWED` disappeared. After a restore request, SPC FlexC rereads the zone status and only considers the operation complete once SPC no longer reports restoration as allowed.

---

## Mapping Gates / outputs

SPC Mapping Gates discovered through FLEXML are exposed as Home Assistant switches.

The integration:

1. discovers the available Mapping Gates;
2. tracks their reported state;
3. sends the requested state change;
4. refreshes Mapping Gate status;
5. confirms the resulting state reported by SPC.

If a Mapping Gate control times out, the timed-out FlexC session is invalidated. The integration waits for the SPC to reconnect and establish a fresh handshake/POLL command context before reading Mapping Gate status again.

If the requested state is already reported, the timed-out command is treated as applied and is not repeated. If the fresh status explicitly proves that the requested state was not applied, the control is retried once and its resulting state is verified. If the result cannot be determined unambiguously, the command is not replayed.

A command is rejected when the Mapping Gate is unknown or the requested state cannot be confirmed.

---

## X-BUS

SPC FlexC dynamically discovers X-BUS peripherals reported by the panel.

Validated mappings currently include:

- SPC keypad;
- SPC comfort keypad;
- SPCE650 I/O expander;
- SPCE450 output expander;
- SPCA210 door controller.

Operational entities can include auxiliary voltage/current and independent tamper fault, inhibition and isolation states. Validated keypad tamper inhibition/isolation events update Home Assistant immediately, while periodic X-BUS status polling reconciles the reported state if an event is missed. Lower-level hardware identifiers and raw protocol values remain available in diagnostics where useful.

Unknown or unvalidated values are deliberately not given speculative meanings.

X-BUS control is not exposed unless the corresponding write semantics have been validated.

---

## Panel logs

The bundled SPC FlexC Card has an administrator-only **Logs** tab (English/French/Italian/Swedish/German). Select a log and, where required, an individual discovered zone, door, ATS or ATP, then read or refresh it explicitly. Zones are grouped by their discovered areas. ATP journals address the ATS-local sequence, using the explicit panel sequence when provided or the order of the complete ATS status reply, not the global ATP entity ID. Shortcuts on equipment views open the matching journal at the top, reveal the active Logs tab, and start a read. Opening the dashboard or tab, changing a selection and paginating never request a log. The card sends the selected configuration entry ID, keeps up to twelve results per panel in the current frontend page (up to eight panels, keyed by journal, equipment and requested limit), and displays 25 entries per page. Log content is not persisted in browser storage or Home Assistant entities. Cached results survive card recreation and tab changes in the same loaded page, and remain isolated by panel and administrator. They are cleared on user/permission changes or a full page reload. Completed reads show their duration (milliseconds for sub-second reads); known ATP communication successes and failures are colored by protocol message ID; unchanged journal DOM is kept connected during routine state updates. The backend still enforces administrator access and one simultaneous read per panel; regular polling can wait while a log is being transferred.

Panel text is displayed as received, independently of the card language. The card formats timestamps in Home Assistant's configured time zone with seconds. For zone logs, the displayed resistance is an estimate based on raw value × 100 Ω (corroborated by the 4.7 kΩ / 4.7 kΩ termination and web diagnostics of an SPC4300 running 3.16.1); the raw value remains in the details. This scale has not been independently confirmed on other firmware or panel models. No resistance alarm thresholds are inferred.

The `spc_flexc.get_log` action reads one of the panel's own logs and returns its entries, newest first. It only reads, and only Home Assistant administrators can use it, because the logs show who came and went and when.

What is returned:

- Only the fields listed below. Card data (card number, format, bit count, as the ATS event log carries them) is dropped, and so are the panel's undecoded fields (the system log's `RAW`, the ATP log's `DATA`), because their content cannot be checked.
- The panel's texts (`text`) are returned as the panel writes them. On an SPC4300 (firmware 3.14.1) they hold names, user numbers and IP addresses; about 2,300 entries checked, including unknown-card and invalid-card-format entries, held no card number. Other panels or firmware versions are not checked.

| `log` | `id` | Entry fields |
| --- | --- | --- |
| `access` | door number | `time`, `type`, `type_name`, `detail`, `door_id`, `door_name`, `user_id`, `user_name`, `text` |
| `system` | — | `time`, `text` |
| `zone` | zone number | `time`, `zone_id`, `input`, `resistance` |
| `wireless` | — | `time`, `radio_id`, `status`, `battery`, `signal`, `receiver_id` |
| `ats` | FlexC ATS number | the fields of a FlexC event (`event_id`, `text`, area, zone, door, user, SIA/CID codes) |
| `ats_network` | FlexC ATS number | `time`, `ats_id`, `message_id`, `text` |
| `atp`, `atp_network` | FlexC ATS number, with `atp` = ATP number (default 1) | `time`, `ats_id`, `atp`, `message_id`, `text` |

`limit` caps the number of entries returned (default 100); the response also gives the total. It does not shorten what the panel sends: the panel always sends the whole log, so `limit` does not reduce the panel or network load. On an SPC4300 the access log holds about 900 entries per door, so the reply spans several FlexC DATA parts (see #20).

Load: the action reads a log only when it is called; nothing is read automatically. One log is read at a time per panel; a second call while one is running fails with *Another log is being read* instead of queueing. The read uses the same operation lock as the regular polling, so the polling waiting for it runs before the next log read.

The Command Profile must allow the matching `GET_*_LOG` command; if it does not, the panel answers `65` and the action says which command to tick.

Times: the panel's time stamps carry no time zone. They are returned in Home Assistant's time zone, which assumes the panel's clock is set to the same local time.

```yaml
action: spc_flexc.get_log
data:
  log: access
  id: 3
  limit: 20
response_variable: access_log
```

---

## Panel clock

The panels this was tested on (SPC4300 with firmware 3.14.1) do not set their clock from NTP, and the clock drifts. Whether other models or firmware versions can is not known here. The **Clock offset** diagnostic sensor shows the panel clock (`SPC_TIME` from the panel summary, read with every panel update) minus Home Assistant's local time, in seconds; negative means the panel is behind. Both are compared as local wall-clock times, so the repeated hour of a daylight saving change does not show as a one-hour offset. The offset has about ±2 s of noise: the panel reports whole seconds, and the reply takes time to arrive.

The `spc_flexc.set_clock` action sets the panel clock to Home Assistant's local time with `CMD_SET_CLOCK`. Only Home Assistant administrators can use it. The command is sent once and never repeated; afterwards the panel summary is read again and the action returns the new offset (`clock_offset`). If the panel does not answer the command, the action fails and gives the offset read afterwards, so you can see whether the clock was set; if the clock cannot be read back either, it says so. The panel logs event 7002 (*date and time changed*). The Command Profile must allow `SET_CLOCK`; if it does not, the panel answers `65` and the action says so.

**Keep the panel clock in sync with Home Assistant** (integration options, off by default): when the offset is more than 3 seconds, the integration sets the panel clock to Home Assistant's time, at most once an hour. The command is never repeated within the hour, also when it failed, and a failure does not stop the rest of the panel update. It runs at the end of the panel update, after the alarm state has been read. A `spc_flexc.set_clock` action also starts the hour, but the action itself can be used again at any time. The hour is kept in memory only, so after a reload or a Home Assistant restart the first panel update can set the clock again. The time is taken when the command goes out, after any wait for the connection. The Clock offset sensor shows the new offset at the next panel update, a minute later. If the panel answers that the command is not available or not permitted (`17`, `65` or `103`; `65` means it is not in the Command Profile), it is not asked again until the integration is reloaded or a `spc_flexc.set_clock` action succeeds, and a warning is logged once. With the option off, the panel clock is left alone; the sensor and the action still work.

The bundled SPC FlexC Card displays the panel-scoped **Panel clock** diagnostic in a collapsible section of the **System** tab. The signed offset stays visible in the summary; expand the section for the explanation and manual action. The expanded state is preserved during routine card updates. Positive offsets mean the panel is ahead; negative offsets mean it is behind. The 3-second indication is diagnostic, not an alarm. Administrators can explicitly synchronize the selected panel after confirmation when the FlexC connection and the action are available. The card sends one `spc_flexc.set_clock` action with the selected configuration entry ID, displays the actual returned offset or an uncertainty/error message, and never retries or changes the displayed sensor optimistically. The card neither enables automatic synchronization nor adds polling. A clock change may generate panel-configured notifications: both manual and automatic correction have been observed on SPC4300 firmware 3.16.1, with time-change notifications. Manual correction was also confirmed on SPC5300. Automatic correction on normal subsequent polling cycles remains under observation. Consider the panel's notification settings before enabling automatic correction.

The limit, the interval and the default are `CLOCK_SYNC_LIMIT`, `CLOCK_SYNC_INTERVAL` and `DEFAULT_CLOCK_SYNC` in `const.py`. A limit below about 3 seconds mostly corrects noise. On an SPC4300 with firmware 3.14.1 the real drift was about a second a day or less over ten days, and the clock came back 15–30 seconds off after each panel restart.

The panel keeps local time without a time zone, so Home Assistant's local time is sent. Whether the panel itself also changes the clock for daylight saving time has not been checked. If it does not, the offset becomes about one hour after a change, and the option corrects it at the next check.

---

## Diagnostics

Depending on the panel, firmware and installed hardware, SPC FlexC can expose information related to:

- panel identity and firmware;
- panel operating state and summary;
- 230 V mains, battery and enclosure tamper faults;
- modem and RF information where reported;
- area information and last Set/Unset data;
- FlexC ATS / ATP communication state;
- X-BUS peripheral identity and status;
- X-BUS auxiliary power values;
- X-BUS tamper fault, inhibition and isolation states;
- raw protocol metadata retained for troubleshooting.

The downloadable diagnostics contain only the number of users, user profiles, calendars and exception days, never their contents.

Some states are updated immediately from unsolicited FlexC events. Missing optional fields are tolerated because not every SPC installation exposes the same diagnostics.

---

## SPC command attribution

When FLEXML commands use **Command User Only** authentication, SPC can attribute Set/Unset operations to its internal Command Profile user. The SPC event log may still identify the ATS / ATP and Command Profile as the technical origin.

This behaviour is generated by the SPC panel and is not a Home Assistant user mapping.

---

## Security recommendations

SPC FlexC controls security equipment. Use a dedicated FlexC AES-256 key, a dedicated Command Profile, unique command credentials and only the permissions required by the integration. Restrict network access to the FlexC listener and keep another method of controlling the alarm available.

Never publish FlexC encryption keys, custom IV values, Command Profile passwords, SPC user PINs or installer codes in issues, logs, diagnostics or screenshots.

Do not expose the FlexC listener directly to the Internet.

---

## Known limitations

### Encryption and hardware validation

Use fixed encryption; automatic key negotiation is not implemented. On a reported SPC42 with firmware 4.0.1, the transient nonstandard IV disappeared after a panel restart and the built-in IV then worked without a custom value. The optional custom IV is covered by automated tests but has not yet been validated against a panel that actually needs it ([#62](https://github.com/minimicro34/ha-spc-flexc/issues/62)).

All four door commands, door contact, exit button, entry-granted/denied aliases and last-access restoration after Home Assistant restart were confirmed on an SPC5300 installation. Physical validation of exit-granted/denied events (3002/3003) and forced FlexC reconnection remains outstanding; DRS input changes do not imply an access event. Manual and initial automatic clock corrections were verified, but further periodic automatic operation and firmware-specific clock behavior remain under observation ([#52](https://github.com/minimicro34/ha-spc-flexc/issues/52)).

### PIR event updates and diagnostics

On supported motion zones (SPC zone types `0` and `2`), FlexC event `2100` updates the Home Assistant motion state immediately, while event `2101` restores it. The event must identify a known zone and match its area. This event-driven path does not wait for the next zone status poll.

Zone polling remains enabled to reconcile state. If an EVENT arrives while a zone-status batch is being read, the integration preserves the newer event-driven motion state rather than overwriting it with a potentially stale poll result. This behavior was validated through live PIR testing and regression tests for v1.1.4.

**Diagnostic logging:** Detailed PIR, EVENT and POLL context traces are emitted at `DEBUG` (not `INFO`). Enable `custom_components.spc_flexc` DEBUG logging temporarily when investigating a problem:

- `FlexC EVENT diagnostic`: incoming event ID, zone ID and area ID (not raw credentials).
- `FlexC zone EVENT state`: motion state applied from event `2100` or `2101`.
- `FlexC PIR diagnostic`: changes detected by polling, including logic input, actuation counters and timing.
- `FlexC PIR publish diagnostic`: processing and Home Assistant publication timings.
- `FlexC command context refreshed from acknowledged unsolicited EVENT`: an idle session uses the acknowledged EVENT transport context without waiting for the next POLL.
- `FlexC context resynchronized from SPC POLL`: a fallback diagnostic for a context restored by POLL; it is no longer the expected idle-EVENT path.

A slow zone polling cycle emits `FlexC PIR poll slow` at `WARNING`, with `interval_ms`, `lock_wait_ms`, `read_ms` and per-batch durations. Command timeouts and connection/protocol errors retain their existing warning diagnostics.

**Protocol safety:** When no DATA command is pending, the receiver acknowledges an unsolicited EVENT and uses its validated transport context for the next command. An EVENT received during an in-flight command does not displace that command's DATA reply context. A new TCP session still requires a valid handshake and initial POLL. This behavior was validated during the beta cycle on a production SPC installation; it does not alter the configured ATP supervision category or timeout. Zone polling releases the coordinator operation lock between batches to allow other operations to proceed. The `FlexC command context wait after EVENT` diagnostic and `lock_wait_ms` continue to distinguish transport synchronization from lock acquisition delays.

For a hardware test, compare `2100` / `2101` timestamps with the Home Assistant motion entity transitions, then inspect `wait_ms` and `FlexC PIR poll slow` warnings. Do not share credentials, encryption keys or raw sensitive protocol payloads in logs or issues.

### Intrusion event tracking

FlexC intrusion event `1000` marks an armed area as `triggered` and records the triggering zone. A zone restore event `1100` can clear its active intrusion indication, but the area alarm and the zone's `intrusion_triggered` attribute remain latched until confirmed disarming. Area and aggregate `alarm_control_panel` entities expose `alarm_event_active`, `alarm_zone_ids`, and `alarm_zones` (zone IDs and names). Each individual zone binary sensor exposes `intrusion_active` and `intrusion_triggered` attributes without changing its normal on/off state.

The intrusion latch is retained across normal polling and same-arming-mode reconnections while Home Assistant is running. Intrusions occurring entirely while Home Assistant is disconnected or restarting may not be reconstructed from subsequent status polling.


### Global Full Set is not atomic

Global Full Set coordinates individual area operations. All areas are prechecked first, but a later communication failure or panel state change can still result in an incomplete operation. State-changing commands are not blindly retried after an uncertain result. Automatic recovery is only used for operations whose resulting SPC state can be verified unambiguously.

### Door-control timeout recovery

Door actions 6 (permanent open/free access), 7 (normal mode) and 8 (forced lock) have persistent, verifiable target modes. After a control timeout, SPC FlexC recovers the FlexC session and reads the current door status before deciding whether any replay is safe.

If the requested mode is already reported, the timed-out command is treated as applied and is not repeated. If the fresh status reports another known persistent mode, the control is retried once and the final mode is verified. If the resulting mode is unknown or ambiguous, the command is not replayed.

Action 5 (temporary open) remains deliberately non-replaying after a timeout because the persistent door mode cannot prove whether the temporary pulse has already been executed.

### Hardware-dependent diagnostics

Entity and diagnostic availability depends on panel model, firmware, installed modules and configuration.

### X-BUS topology

X-BUS discovery reflects the peripherals returned by the SPC FlexC/FLEXML interface. If a panel does not return a peripheral in the available status data, Home Assistant cannot represent it from that response.

### Unvalidated protocol fields

Unknown values are retained for diagnostics rather than assigned guessed semantics. Additional hardware and write operations are added only when their behaviour is sufficiently validated.

---

## Troubleshooting

### SPC does not connect

Check the Home Assistant destination configured in the SPC ATP, FlexC TCP port, firewall rules, ATS / ATP enabled state, AES-256 configuration and network connectivity. Remember that the SPC panel initiates the connection to Home Assistant.

### AES encryption or SHA-1 validation errors

SPC FlexC automatically detects the historical FlexC AES-CBC IV and the key-derived IV variant observed on SPC4300 firmware 3.12.0. The receiver keeps the historical IV unless an incoming frame passes SHA-1 validation with the alternative IV; the selected IV is used for the current TCP session and detected again on reconnect. Both variants have been validated on SPC4300 hardware. An optional custom IV can be provided locally for other panel variants; it is considered only if the previous candidates do not pass validation, and support for other variants requires real-panel testing. With INFO logging enabled for `custom_components.spc_flexc`, affected panels may log `FlexC: switching AES IV variant (panel firmware compatibility)`; no switch is expected for the historical variant.

If SHA-1 validation errors persist, first verify that the panel uses Fixed Encryption (not automatic encryption) and that the AES-256 key matches the SPC configuration, inspect connection logs and report the panel model, firmware and relevant redacted diagnostics in [GitHub Issues](https://github.com/minimicro34/ha-spc-flexc/issues). Never publish the encryption key or raw sensitive protocol payloads.

### FlexC connects but FLEXML commands fail

Check the Command Profile authentication mode, command username/password and command permissions.

### Arming fails

Use the Home Assistant error message and individual area/zone states. If a blocking zone or SPC reason is reported, correct the panel condition before retrying.

### Dynamic hardware is missing

Check Home Assistant diagnostics and the raw SPC/FLEXML data first. Hardware-dependent entities can only be created for objects actually returned by SPC.

---

## Development


Development instructions are documented in [CONTRIBUTING.md](CONTRIBUTING.md).

The main validation commands are:

```bash
make format
make check
make coverage
```

`make format` applies Ruff formatting.

`make check` runs compilation, formatting verification, linting, type checking and the test suite. It **does not** run the coverage gate.

`make coverage` runs the tests with pytest-cov and enforces the repository minimum coverage threshold.

Before a pull request or release, run both:

```bash
make check
make coverage
git diff --check
```

The coverage gate is 90%. Current test results and release-specific validation are documented in [CHANGELOG.md](CHANGELOG.md) and [GitHub Releases](https://github.com/minimicro34/ha-spc-flexc/releases). ATP account auto-assignment with account `0` remains pending independent validation across SPC firmware versions.

---

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting changes.

Useful contributions include bug fixes, additional SPC hardware validation, diagnostics, FlexC/FLEXML support, event decoding, tests, translations and documentation.

For protocol semantics, prefer real-panel evidence or reliable documentation. Do not assign meanings to unknown fields solely from names or observed numeric coincidences.

> [!WARNING]
> Never publish FlexC encryption keys, Command Profile passwords, SPC user PINs, installer codes or other alarm credentials.

---

## Disclaimer

SPC FlexC is an independent open-source project. It is not affiliated with, endorsed by, or supported by any alarm system manufacturer, trademark owner or the Home Assistant project.

Alarm systems are security equipment. Always validate the behaviour of your specific panel and installation before relying on remote alarm control.

The authors and contributors cannot be held responsible for alarm activations, failed arming operations, missed events or other consequences resulting from use of this integration.

---

## Support

If you find SPC FlexC useful and would like to support its development, you can buy me a coffee.

<p align="center">
  <a href="https://buymeacoffee.com/minimicro34">
    <img
      src="https://github.com/appcraftstudio/buymeacoffee/raw/master/Images/snapshot-bmc-button.png"
      alt="Buy Me a Coffee"
      width="300"
    />
  </a>
</p>

Bug reports, feature suggestions, contributions and GitHub stars are also appreciated. Please use GitHub Issues for bug reports and feature requests and include the panel model, firmware, integration version, Home Assistant version, relevant logs and diagnostics when possible — without credentials or encryption keys.

---

## License

Copyright © 2026 minimicro34.

This project is licensed under the [GNU General Public License v3.0 or later](LICENSE).
