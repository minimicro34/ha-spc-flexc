"""Constants for the SPC FlexC integration."""

from homeassistant.const import Platform

# Integration
DOMAIN = "spc_flexc"

PLATFORMS = (
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.SENSOR,
    Platform.SWITCH,
)

# Configuration
DEFAULT_PORT = 52000
DEFAULT_PANEL_INTERVAL = 60.0

CONF_PORT = "port"
CONF_KEY = "encryption_key"
CONF_CUSTOM_IV = "custom_iv"
CONF_COMMAND_USERNAME = "command_username"
CONF_COMMAND_PASSWORD = "command_password"
CONF_USER_ALIASES = "user_aliases"

# Panel clock. The panel update reads the clock offset; when it is more than
# CLOCK_SYNC_LIMIT seconds, CMD_SET_CLOCK sets the panel to Home Assistant's
# local time, at most once per CLOCK_SYNC_INTERVAL seconds. The option is off
# unless DEFAULT_CLOCK_SYNC is True; installs that never saved the option
# follow this default. Reading the clock has about +-2 s of noise, so a limit
# much below 3 s would set the clock on noise alone.
CONF_CLOCK_SYNC = "keep_clock_in_sync"
DEFAULT_CLOCK_SYNC = False
CLOCK_SYNC_LIMIT = 3
CLOCK_SYNC_INTERVAL = 3600.0

# Panel calendars as calendar entities: off unless the option is saved on,
# so an upgrade sends no new reads until the user turns them on.
CONF_CALENDARS = "read_calendars"
DEFAULT_CALENDARS = False

# Live polling
ZONE_POLL_INTERVAL = 1.0
ZONE_POLL_PHASE = 0.0
ZONE_POLL_BATCH_SIZE = 16

DOOR_POLL_INTERVAL = 1.0
DOOR_POLL_PHASE = 1.0 / 3.0

MG_POLL_INTERVAL = 1.0
MG_POLL_PHASE = 2.0 / 3.0

# X-BUS status is aggregate and FlexC events provide immediate fault changes.
# Poll periodically as a reconciliation path for missed events and state drift.
XBUS_POLL_INTERVAL = 30.0
XBUS_POLL_PHASE = 5.0

# The Ethernet traffic counters are read with the panel update, at most every
# ETHERNET_COUNTER_INTERVAL seconds and only while one of their sensors is
# enabled. The margin lets a panel update that comes a moment early still read
# them, rather than one update (a minute) later.
ETHERNET_COUNTER_INTERVAL = 300.0
ETHERNET_COUNTER_MARGIN = 5.0
# Users, user profiles and calendars: after an unreadable or refused reply
# wait this long before reading that part again.
CONFIGURATION_RETRY_AFTER = 900
# Read in this order, at most one per panel update.
CONFIGURATION_PARTS = ("users", "user_profiles", "calendars")
# Read each part at least this often, in case a change moved neither
# TIME_USERS nor TIME_SYSCFG; also the wait after a transport failure.
CONFIGURATION_MAX_AGE = 86400

# Validated on a real X-BUS keypad with an active tamper fault.
# Bit 0x0002 identifies the physical tamper input and its inhibit/isolate state.
XBUS_TAMPER_INPUT_MASK = 0x0002
XBUS_TAMPER_INHIBIT_MASK = 0x0002
XBUS_TAMPER_ISOLATE_MASK = 0x0002

# FlexC ATS
ATS_IDS = range(1, 5)

# Discovery is protocol-driven: valid-but-unused IDs may return RESULT=0 with
# an empty reply, while the first out-of-range IDs return RESULT=102. The
# generous safety caps below prevent an endless scan if a panel never reports
# that boundary.
DISCOVERY_BATCH_SIZE = 8
AREA_DISCOVERY_MAX_ID = 64
ZONE_DISCOVERY_MAX_ID = 512
DOOR_DISCOVERY_MAX_ID = 128
# Entry granted/denied and exit granted/denied.
DOOR_ACCESS_EVENTS = frozenset({3000, 3001, 3002, 3003})

# SPC zone types
SPC_ZONE_TYPES: dict[int, str] = {
    0: "alarm",
    1: "entry_exit",
    2: "exit_terminator",
    3: "fire",
    4: "emergency_exit",
    5: "line",
    6: "panic",
    7: "hold_up",
    8: "tamper",
    9: "technical",
    10: "medical",
    11: "keyswitch",
    13: "shunt",
    14: "x_shunt",
    15: "detector_fault",
    16: "locking_supervision",
    18: "all_well",
    19: "hold_up_fault",
    20: "warning_fault",
    21: "set_unset_authorization",
    22: "locking_element",
    23: "glass_break",
    24: "water",
    25: "heat",
    26: "fridge_freezer",
    27: "gas",
    28: "sprinkler",
    29: "co2",
    30: "entry_exit_2",
}
