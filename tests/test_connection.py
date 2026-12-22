"""Tests for the FlexC transport client."""

import asyncio
import hashlib
import logging
import weakref
import zlib
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from Crypto.Cipher import AES
from homeassistant.const import CONF_HOST

from custom_components.spc_flexc.const import (
    CONF_COMMAND_PASSWORD,
    CONF_COMMAND_USERNAME,
    CONF_CUSTOM_IV,
    CONF_KEY,
    CONF_PORT,
    DEFAULT_PORT,
)
from custom_components.spc_flexc.flexc.connection import (
    MSG_CONNECTION_ACK_LEGACY,
    MSG_CONNECTION_REQUEST,
    MSG_CONNECTION_REQUEST_LEGACY,
    MSG_DATA,
    MSG_DATA_ACK,
    MSG_ERROR,
    MSG_EVENT,
    MSG_KEY_ACK,
    MSG_KEY_UPDATE,
    MSG_POLL,
    PROTOCOL_ID,
    PROTOCOL_VERSION,
    RCT_CONNECTION_ID,
    FlexCAuthenticationError,
    FlexCClient,
    FlexCCommandError,
    FlexCConnectionError,
    FlexCProtocolError,
    _be16,
    _be32,
    _put16,
    _put32,
)


def _config(key: str | bytes, *, port: int | None = 52000) -> dict[str, object]:
    config: dict[str, object] = {
        CONF_HOST: "192.0.2.10",
        CONF_KEY: key,
        CONF_COMMAND_USERNAME: "HomeAssistant",
        CONF_COMMAND_PASSWORD: "password",
    }
    if port is not None:
        config[CONF_PORT] = port
    return config


def _client() -> FlexCClient:
    return FlexCClient(_config("11" * 32))


def _message() -> dict[str, object]:
    clear = bytearray(16)
    clear[0] = PROTOCOL_ID
    clear[1] = PROTOCOL_VERSION
    clear[4:8] = _put32(0x10203040)
    return {
        "clear": bytes(clear),
        "protocol_id": PROTOCOL_ID,
        "version": PROTOCOL_VERSION,
        "connection_id": 0x10203040,
        "spt_sequence": 0x11223344,
        "rct_sequence": 0x55667788,
        "spt_account": 0x01020304,
        "rct_identifier": 0xA1A2A3A4,
        "data_header": b"\x00" * 8,
    }


def _expected_context(message: dict[str, object]) -> dict[str, object]:
    """Expected outbound metadata, excluding all incoming frame payloads."""
    return {
        "protocol_id": message["protocol_id"],
        "version": message["version"],
        "connection_id": message["connection_id"],
        "spt_sequence": message["spt_sequence"],
        "rct_sequence": message["rct_sequence"],
        "spt_account": message["spt_account"],
        "rct_identifier": message["rct_identifier"],
    }


def test_integer_wire_helpers() -> None:
    """FlexC integer helpers use big-endian wire encoding."""
    assert _be16(b"\x12\x34") == 0x1234
    assert _be32(b"\x12\x34\x56\x78") == 0x12345678
    assert _put16(0x1234) == b"\x12\x34"
    assert _put32(0x12345678) == b"\x12\x34\x56\x78"
    assert _put32(0x1_0000_0001) == b"\x00\x00\x00\x01"


def test_client_initialization_from_hex_key() -> None:
    """Client accepts the configured hexadecimal 32-byte encryption key."""
    client = _client()

    assert client.host == "192.0.2.10"
    assert client.port == 52000
    assert client._key == bytes.fromhex("11" * 32)
    assert client.command_username == "HomeAssistant"
    assert client.command_password == "password"
    assert client.connected is False
    assert client._server is None
    assert client._reader is None
    assert client._writer is None
    assert client._closed is False
    assert not hasattr(client, "_last_message")
    assert client._pending_reply is None
    assert client._poll_waiter is None
    assert client._response_length is None
    assert client._event_callback is None
    assert client._command_context is None


def test_client_initialization_accepts_bytes_and_default_port() -> None:
    """Client accepts a raw key and falls back to the FlexC default port."""
    client = FlexCClient(_config(b"\x22" * 32, port=None))

    assert client._key == b"\x22" * 32
    assert client.port == DEFAULT_PORT


@pytest.mark.parametrize("key", ["not-hexadecimal", "11" * 31, b"\x11" * 33])
def test_client_rejects_invalid_encryption_key(key: str | bytes) -> None:
    """Client rejects malformed or non-32-byte FlexC encryption keys."""
    with pytest.raises(ValueError, match="FlexC encryption key"):
        FlexCClient(_config(key))


@pytest.mark.asyncio
async def test_ensure_connected_returns_when_session_is_ready() -> None:
    """An established session needs no listener or wait."""
    client = _client()
    client.connected = True
    client._writer = MagicMock()
    client._start_server = AsyncMock()

    await client.async_ensure_connected()

    client._start_server.assert_not_awaited()


@pytest.mark.asyncio
async def test_ensure_connected_starts_listener_and_waits_for_panel() -> None:
    """A disconnected client starts its receiver and waits for the panel."""
    client = _client()

    async def start_server() -> None:
        client._server = MagicMock()
        client._connected_event.set()

    client._start_server = AsyncMock(side_effect=start_server)

    await client.async_ensure_connected()

    client._start_server.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_ensure_connected_times_out() -> None:
    """Failure of the panel to establish its reverse connection is explicit."""
    client = _client()
    client._server = MagicMock()

    with (
        patch("custom_components.spc_flexc.flexc.connection.CONNECT_TIMEOUT", 0),
        pytest.raises(FlexCConnectionError, match="did not connect"),
    ):
        await client.async_ensure_connected()


@pytest.mark.asyncio
async def test_start_server_rejects_closed_client() -> None:
    """A closed transport cannot be restarted."""
    client = _client()
    client._closed = True

    with pytest.raises(FlexCConnectionError, match="closed"):
        await client._start_server()


@pytest.mark.asyncio
async def test_start_server_binds_configured_port() -> None:
    """The receiver binds all interfaces on the configured FlexC port."""
    client = _client()
    socket = MagicMock()
    socket.getsockname.return_value = ("0.0.0.0", 52000)
    server = MagicMock()
    server.sockets = [socket]

    with patch(
        "custom_components.spc_flexc.flexc.connection.asyncio.start_server",
        new=AsyncMock(return_value=server),
    ) as start_server:
        await client._start_server()

    assert client._server is server
    start_server.assert_awaited_once_with(
        client._handle_client, host="0.0.0.0", port=52000
    )


@pytest.mark.asyncio
async def test_handle_client_rejects_unexpected_host() -> None:
    """Only the configured SPC address may establish the FlexC session."""
    client = _client()
    reader = MagicMock()
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.99", 12345)
    writer.wait_closed = AsyncMock()

    await client._handle_client(reader, writer)

    writer.close.assert_called_once_with()
    writer.wait_closed.assert_awaited_once_with()
    assert client._writer is None


@pytest.mark.asyncio
async def test_handle_client_cleans_up_closed_session_and_pending_reply() -> None:
    """Peer disconnect clears transport state and fails an outstanding reply."""
    client = _client()
    reader = MagicMock()
    reader.readexactly = AsyncMock(side_effect=asyncio.IncompleteReadError(b"", 16))
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.10", 12345)
    writer.wait_closed = AsyncMock()
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending

    await client._handle_client(reader, writer)

    assert client.connected is False
    assert client._reader is None
    assert client._writer is None
    assert client._pending_reply is None
    assert isinstance(pending.exception(), FlexCConnectionError)
    writer.close.assert_called_once_with()
    writer.wait_closed.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_receiver_releases_decoded_frame_before_waiting() -> None:
    """The receiver itself must not hold an obsolete decoded frame."""
    client = _client()
    wire = client._build_clone_ack(_message(), MSG_POLL)
    parse_frame = client._parse_frame

    class DecodedMessage(dict):
        pass

    references = []
    waiting_with_released_frame = False

    def parse(frame: bytes) -> dict:
        decoded = DecodedMessage(parse_frame(frame))
        references.append(weakref.ref(decoded))
        return decoded

    async def read(_reader) -> bytes:
        nonlocal waiting_with_released_frame
        if not references:
            return wire
        assert references[0]() is None
        assert not hasattr(client, "_last_message")
        assert client._command_context == _expected_context(_message())
        waiting_with_released_frame = True
        raise asyncio.IncompleteReadError(b"", 16)

    client._parse_frame = parse
    client._read_frame = read
    client._send_wire = AsyncMock()
    reader = MagicMock()
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.10", 12345)
    writer.wait_closed = AsyncMock()

    await client._handle_client(reader, writer)

    assert waiting_with_released_frame
    assert len(references) == 1
    assert references[0]() is None
    assert client._command_context is None
    client._send_wire.assert_awaited_once()


@pytest.mark.asyncio
async def test_read_frame_validates_protocol_and_version() -> None:
    """Malformed clear headers are rejected before reading an encrypted body."""
    client = _client()

    for header, expected in (
        (bytes((0, PROTOCOL_VERSION)) + b"\x00" * 14, "protocol ID"),
        (bytes((PROTOCOL_ID, 0)) + b"\x00" * 14, "version"),
    ):
        reader = MagicMock()
        reader.readexactly = AsyncMock(return_value=header)
        with pytest.raises(FlexCProtocolError, match=expected):
            await client._read_frame(reader)


@pytest.mark.asyncio
async def test_read_frame_reads_complete_minimum_frame() -> None:
    """A zero-unit frame consists of its 16-byte header plus 48-byte body."""
    client = _client()
    header = bytes((PROTOCOL_ID, PROTOCOL_VERSION, 0, 0)) + b"\x00" * 12
    body = b"\xaa" * 48
    reader = MagicMock()
    reader.readexactly = AsyncMock(side_effect=[header, body])

    assert await client._read_frame(reader) == header + body
    assert reader.readexactly.await_args_list[1].args == (48,)


def test_parse_frame_rejects_invalid_encrypted_length() -> None:
    """Encrypted frames must respect the FlexC block layout."""
    client = _client()

    with pytest.raises(FlexCProtocolError, match="Invalid encrypted"):
        client._parse_frame(b"\x00" * 63)


def test_digest_and_encryption_round_trip() -> None:
    """Encrypted frames decrypt with the validated digest intact."""
    client = _client()
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    plain = bytearray(48)
    plain[18] = 0x21

    wire = client._encrypt_message(clear, plain)
    parsed = client._parse_frame(wire)

    assert parsed["message_id"] == 0x21
    assert parsed["sha1_ok"] is True
    logical = bytearray(clear + parsed["plain"])
    logical[44:64] = b"\x00" * 20
    assert parsed["recv_sha1"] == hashlib.sha1(logical).digest()


def test_key_derived_iv_is_detected_and_used_for_outgoing_frames() -> None:
    """An authenticated incoming frame selects the panel's IV variant."""
    client = _client()
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    plain = bytearray(48)
    plain[18] = MSG_CONNECTION_REQUEST_LEGACY
    plain[28:48] = client._digest_for(clear, plain)
    alternative_iv = client._key.hex().upper()[:16].encode("ascii")
    wire = clear + AES.new(client._key, AES.MODE_CBC, alternative_iv).encrypt(
        bytes(plain)
    )

    parsed = client._parse_frame(wire)

    assert parsed["sha1_ok"] is True
    assert parsed["message_id"] == MSG_CONNECTION_REQUEST_LEGACY
    assert client._iv == alternative_iv

    response = client._encrypt_message(clear, plain)
    decrypted = AES.new(client._key, AES.MODE_CBC, alternative_iv).decrypt(
        response[16:]
    )
    assert decrypted[28:48] == client._digest_for(clear, decrypted)


def test_invalid_digest_does_not_select_alternative_iv() -> None:
    """An unauthenticated frame must not change the session IV."""
    client = _client()
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    wire = clear + AES.new(client._key, AES.MODE_CBC, client._iv_candidates[1]).encrypt(
        bytes(48)
    )

    parsed = client._parse_frame(wire)

    assert parsed["sha1_ok"] is False
    assert client._iv == client._iv_candidates[0]


def test_standard_iv_keeps_existing_behavior() -> None:
    """The existing panel IV remains selected when its SHA-1 is valid."""
    client = _client()
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    wire = client._encrypt_message(clear, bytearray(48))

    assert client._parse_frame(wire)["sha1_ok"] is True
    assert client._iv == client._iv_candidates[0]


def test_build_connection_ack_preserves_validated_fields() -> None:
    """Legacy connection ACK contains the expected session identifiers."""
    client = _client()
    request = _message()

    parsed = client._parse_frame(client._build_connection_ack(request))

    assert parsed["message_id"] == MSG_CONNECTION_ACK_LEGACY
    assert parsed["connection_id"] == RCT_CONNECTION_ID
    assert parsed["spt_sequence"] == request["spt_sequence"]
    assert parsed["spt_account"] == request["spt_account"]
    assert parsed["rct_identifier"] == request["rct_identifier"]
    assert parsed["sha1_ok"] is True


def test_build_clone_ack_preserves_session_fields() -> None:
    """Clone ACK keeps the incoming FlexC session and sequence values."""
    client = _client()
    request = _message()

    parsed = client._parse_frame(client._build_clone_ack(request, 0x21))

    assert parsed["message_id"] == 0x21
    assert parsed["connection_id"] == request["connection_id"]
    assert parsed["spt_sequence"] == request["spt_sequence"]
    assert parsed["rct_sequence"] == request["rct_sequence"]
    assert parsed["spt_account"] == request["spt_account"]
    assert parsed["rct_identifier"] == request["rct_identifier"]
    assert parsed["sha1_ok"] is True


def test_build_application_buffer_metadata_and_alignment() -> None:
    """Application buffer carries exact FLEXML length/CRC and block alignment."""
    client = _client()
    command = '<FLEXML><COMMAND TYPE="TEST" /></FLEXML>'
    command_bytes = command.encode("ascii")

    with patch(
        "custom_components.spc_flexc.flexc.connection.os.urandom",
        side_effect=lambda length: b"\xaa" * length,
    ):
        application = client._build_application_buffer(command)

    header, payload = application.split(b"\x00", 1)
    assert len(application) % 16 == 0
    assert f'XML_LEN="{len(command_bytes)}"'.encode() in header
    assert f'XML_CLEN="{len(command_bytes)}"'.encode() in header
    assert f'XML_CRC="{zlib.crc32(command_bytes) & 0xFFFFFFFF}"'.encode() in header
    assert payload.startswith(command_bytes + b"\x00")


def test_build_application_buffer_rejects_non_ascii_command() -> None:
    """FLEXML wire commands are explicitly restricted to ASCII."""
    client = _client()

    with pytest.raises(FlexCProtocolError, match="ASCII"):
        client._build_application_buffer("<FLEXML>é</FLEXML>")


def test_build_outbound_data_contains_application() -> None:
    """Outbound DATA advertises and carries the complete application buffer."""
    client = _client()
    request = _message()
    application = b"A" * 32

    parsed = client._parse_frame(
        client._build_outbound_data(request, 0x12345679, application)
    )

    assert parsed["message_id"] == MSG_DATA
    assert parsed["length_units"] == 2
    assert parsed["application_length"] == len(application)
    assert parsed["new_application_message"] is True
    assert parsed["rct_sequence"] == 0x12345679
    assert parsed["app_data"] == application
    assert parsed["sha1_ok"] is True


@pytest.mark.asyncio
async def test_recover_session_waits_for_fresh_command_context() -> None:
    """Recovery requires both a connection and a fresh POLL command context."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._command_context = None
    client._context_event.clear()

    async def establish_context() -> None:
        await asyncio.sleep(0)
        client._command_context = _expected_context(_message())
        client._context_event.set()

    task = asyncio.create_task(establish_context())
    await client.async_recover_session()
    await task

    client.async_ensure_connected.assert_awaited_once_with()
    assert client._command_context is not None


@pytest.mark.asyncio
async def test_send_wire_requires_active_connection_and_writes_frame() -> None:
    """Wire writes fail without a session and drain an active writer."""
    client = _client()

    with pytest.raises(FlexCConnectionError, match="No active"):
        await client._send_wire(b"frame")

    closing_writer = MagicMock()
    closing_writer.is_closing.return_value = True
    client._writer = closing_writer
    with pytest.raises(FlexCConnectionError, match="No active"):
        await client._send_wire(b"frame")

    writer = MagicMock()
    writer.is_closing.return_value = False
    writer.drain = AsyncMock()
    client._writer = writer

    await client._send_wire(b"frame")

    writer.write.assert_called_once_with(b"frame")
    writer.drain.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_handle_message_connection_and_poll_context() -> None:
    """Connection requests and POLL establish a synchronized command context."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_connection_ack = MagicMock(return_value=b"legacy-ack")
    client._build_clone_ack = MagicMock(return_value=b"clone-ack")

    legacy = _message()
    legacy["message_id"] = MSG_CONNECTION_REQUEST_LEGACY
    await client._handle_message(legacy)
    assert client.connected is True
    client._send_wire.assert_awaited_with(b"legacy-ack")

    request = _message()
    request["message_id"] = MSG_CONNECTION_REQUEST
    await client._handle_message(request)
    client._send_wire.assert_awaited_with(b"clone-ack")

    poll = _message()
    poll["message_id"] = MSG_POLL
    poll["plain"] = b"synthetic-private-poll"
    poll["app_data"] = b"synthetic-private-poll"
    waiter = asyncio.get_running_loop().create_future()
    client._poll_waiter = waiter
    await client._handle_message(poll)

    assert client._command_context == _expected_context(poll)
    assert client._rct_sequence == poll["rct_sequence"]
    assert client._context_event.is_set()
    assert waiter.result() == poll


@pytest.mark.asyncio
async def test_session_ready_callback_runs_once_per_connection_generation() -> None:
    """A valid POLL announces each TCP session exactly once."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    callback = MagicMock()
    client.set_session_ready_callback(callback)

    poll = _message()
    poll["message_id"] = MSG_POLL

    client._session_generation = 1
    await client._handle_message(poll)
    await client._handle_message(poll)
    callback.assert_called_once_with(1)

    client._session_generation = 2
    await client._handle_message(poll)
    assert callback.call_args_list == [call(1), call(2)]


@pytest.mark.asyncio
async def test_handle_message_poll_does_not_replace_active_command_context() -> None:
    """A POLL during an in-flight command cannot replace its DATA context."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending
    original = {"rct_sequence": 1}
    client._command_context = original

    poll = _message()
    poll["message_id"] = MSG_POLL
    poll["rct_sequence"] = 2
    await client._handle_message(poll)

    assert client._command_context is original
    assert client._rct_sequence != 2
    pending.cancel()


@pytest.mark.asyncio
async def test_unsolicited_event_refreshes_idle_command_context() -> None:
    """An acknowledged EVENT provides a fresh context without a POLL."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._command_context = _expected_context(_message())
    client._context_event.set()

    event = {
        **_message(),
        "message_id": MSG_EVENT,
        "rct_sequence": 41,
        "app_data": b"synthetic-private-event",
        "plain": b"synthetic-private-event",
    }
    with patch(
        "custom_components.spc_flexc.flexc.connection.parse_event_payload",
        return_value=None,
    ):
        await client._handle_message(event)

    client._send_wire.assert_awaited_once_with(b"ack")
    assert client._command_context == _expected_context(event)
    assert client._rct_sequence == 41
    assert client._context_event.is_set()
    assert client._awaiting_poll_after_event is False
    assert await client.async_wait_for_event_resync() == 0.0


@pytest.mark.asyncio
async def test_event_ack_failure_does_not_promote_command_context() -> None:
    """A failed EVENT ACK must never seed a new outbound DATA sequence."""
    client = _client()
    original = _expected_context(_message())
    client._command_context = original
    client._rct_sequence = int(original["rct_sequence"])
    client._context_event.set()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._send_wire = AsyncMock(side_effect=OSError("connection lost"))

    event = {
        **_message(),
        "message_id": MSG_EVENT,
        "rct_sequence": 55,
        "app_data": b"event",
    }
    with pytest.raises(OSError, match="connection lost"):
        await client._handle_message(event)

    assert client._command_context is original
    assert client._rct_sequence == int(original["rct_sequence"])
    assert client._context_event.is_set()


@pytest.mark.asyncio
async def test_successive_unsolicited_events_use_latest_context() -> None:
    """A second EVENT supersedes the first before a new command."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    for sequence in (41, 42):
        event = {
            **_message(),
            "message_id": MSG_EVENT,
            "rct_sequence": sequence,
            "app_data": b"event",
        }
        with patch(
            "custom_components.spc_flexc.flexc.connection.parse_event_payload",
            return_value=None,
        ):
            await client._handle_message(event)
    assert client._command_context == _expected_context(event)
    assert client._rct_sequence == 42
    assert client._context_event.is_set()
    assert client._send_wire.await_count == 2


@pytest.mark.asyncio
async def test_command_after_event_sends_without_waiting_for_poll() -> None:
    """Disarm can send immediately after a validated EVENT acknowledgment."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._build_outbound_data = MagicMock(return_value=b"command")
    event = {
        **_message(),
        "message_id": MSG_EVENT,
        "rct_sequence": 41,
        "app_data": b"synthetic-private-event",
        "plain": b"synthetic-private-event",
    }
    with patch(
        "custom_components.spc_flexc.flexc.connection.parse_event_payload",
        return_value=None,
    ):
        await client._handle_message(event)

    task = asyncio.create_task(client.async_send_flexml("<FLEXML/>"))
    await asyncio.sleep(0)
    client._build_outbound_data.assert_called_once()
    assert client._build_outbound_data.call_args.args[0] == _expected_context(event)
    assert client._build_outbound_data.call_args.args[1] == 42
    assert client._pending_reply is not None
    client._pending_reply.set_result("<REPLY/>")
    assert await task == "<REPLY/>"


@pytest.mark.asyncio
async def test_event_during_pending_command_preserves_reply_context() -> None:
    """An EVENT must not invalidate a command awaiting its DATA reply."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    original = _expected_context(_message())
    client._command_context = original
    client._context_event.set()
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending

    event = {**_message(), "message_id": MSG_EVENT, "app_data": b"event"}
    with patch(
        "custom_components.spc_flexc.flexc.connection.parse_event_payload",
        return_value=None,
    ):
        await client._handle_message(event)

    assert client._command_context is original
    assert client._context_event.is_set()
    assert client._awaiting_poll_after_event is False
    pending.cancel()


@pytest.mark.asyncio
async def test_handle_message_event_and_data() -> None:
    """EVENT invokes its callback and DATA promotes the next command context."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    callback = MagicMock()
    client.set_event_callback(callback)

    event = _message()
    event.update({"message_id": MSG_EVENT, "app_data": b"event"})
    parsed_event = {"type": "test"}
    with patch(
        "custom_components.spc_flexc.flexc.connection.parse_event_payload",
        return_value=parsed_event,
    ):
        await client._handle_message(event)
    callback.assert_called_once_with(parsed_event)

    data = _message()
    data.update(
        {
            "message_id": MSG_DATA,
            "new_application_message": True,
            "application_length": 0,
            "app_data": b"",
        }
    )
    client._handle_incoming_data = MagicMock()
    await client._handle_message(data)

    assert client._command_context == _expected_context(data)
    assert client._rct_sequence == data["rct_sequence"]
    client._handle_incoming_data.assert_called_once_with(data)

    ack = _message()
    ack["message_id"] = MSG_DATA_ACK
    await client._handle_message(ack)


@pytest.mark.asyncio
async def test_user_lookup_releases_payload_and_chains_next_command() -> None:
    """A parsed user reply leaves only outbound metadata, not decoded data."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    await client._handle_message({**_message(), "message_id": MSG_POLL})

    task = asyncio.create_task(client.async_get_user_name(1))
    await asyncio.sleep(0)
    assert client._pending_reply is not None
    response = (
        b'<FLEXML_REPLY><REPLY_GET_USER_CONFIG RESULT="0">'
        b'<USER_CONFIG USER_ID="1" USER_NAME="Test user" '
        b'PIN="synthetic-private-value" />'
        b"</REPLY_GET_USER_CONFIG></FLEXML_REPLY>"
    )
    application = response + b"\x00" * (-len(response) % 16)
    data = client._parse_frame(client._build_outbound_data(_message(), 53, application))
    assert b"synthetic-private-value" in data["plain"]
    await client._handle_message(data)
    assert await task == "Test user"

    assert client._command_context == _expected_context(data)
    assert client._response_buffer == bytearray()
    assert client._response_length is None
    assert client._ack_last_part is None
    assert client._pending_reply is None
    ack = client._parse_frame(client._send_wire.await_args.args[0])
    assert ack["message_id"] == MSG_DATA_ACK
    assert ack["data_header"] == data["data_header"]
    assert ack["rct_sequence"] == 53

    # The next command must use the DATA reply's sequence and session identity.
    followup = asyncio.create_task(client.async_send_flexml("<FLEXML/>"))
    await asyncio.sleep(0)
    outbound = client._parse_frame(client._send_wire.await_args.args[0])
    assert outbound["message_id"] == MSG_DATA
    assert outbound["rct_sequence"] == 54
    for key in ("connection_id", "spt_sequence", "spt_account", "rct_identifier"):
        assert outbound[key] == data[key]
    assert client._pending_reply is not None
    client._pending_reply.set_result("<REPLY/>")
    assert await followup == "<REPLY/>"


@pytest.mark.asyncio
async def test_handle_message_error_clears_context_and_fails_pending_reply() -> None:
    """Explicit FlexC ERROR invalidates context and propagates to the command."""
    client = _client()
    client._command_context = _expected_context(_message())
    client._context_event.set()
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending

    error = _message()
    error.update(
        {"message_id": MSG_ERROR, "data_header": b"\x00\x00\x00\x00\x00\x00\x00\x36"}
    )
    await client._handle_message(error)

    assert client._command_context is None
    assert not client._context_event.is_set()
    assert isinstance(pending.exception(), FlexCCommandError)


@pytest.mark.asyncio
async def test_error_54_is_distinct_authentication_failure() -> None:
    """Error 54 is classified without logging or returning credentials."""
    client = _client()
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending
    await client._handle_message(
        {
            **_message(),
            "message_id": MSG_ERROR,
            "data_header": b"\x00\x00\x00\x00\x00\x00\x00\x36",
        }
    )
    error = pending.exception()
    assert isinstance(error, FlexCAuthenticationError)
    assert "Authentication failed" in str(error)
    assert "54" in str(error)
    assert client.command_password not in str(error)


@pytest.mark.parametrize("code", [24, 25, 52])
def test_other_panel_error_codes_remain_command_errors(code: int) -> None:
    """Other SPC error codes remain distinguishable in the message."""
    client = _client()
    pending = asyncio.get_event_loop().create_future()
    client._pending_reply = pending
    client._handle_error({"data_header": b"\x00" * 4 + _put32(code)})
    error = pending.exception()
    assert type(error) is FlexCCommandError
    assert f"code={code}" in str(error)


def test_decode_application_extracts_reply_and_rejects_missing_reply() -> None:
    """Application decoding ignores framing/noise and returns FLEXML_REPLY."""
    reply = '<FLEXML_REPLY STATUS="OK" />'
    application = b'noise\x00<FLEXML XML_LEN="1" />\x00' + reply.encode() + b"\x00"
    assert FlexCClient._decode_application(application) == reply

    with pytest.raises(FlexCProtocolError, match="no FLEXML_REPLY"):
        FlexCClient._decode_application(b"noise\x00\xff<bad\x00<FLEXML />\x00")


def test_handle_incoming_data_reassembles_fragments() -> None:
    """Fragmented DATA completes only after the advertised logical length."""
    client = _client()
    pending = asyncio.get_event_loop().create_future()
    client._pending_reply = pending
    reply = b'<FLEXML_REPLY STATUS="OK" />'

    client._handle_incoming_data(
        {
            "new_application_message": True,
            "application_length": len(reply),
            "app_data": reply[:10],
        }
    )
    assert not pending.done()

    client._handle_incoming_data(
        {
            "new_application_message": False,
            "application_length": 0,
            "app_data": reply[10:],
        }
    )
    assert pending.result() == reply.decode()


def test_handle_incoming_data_propagates_malformed_reply() -> None:
    """Malformed complete application data fails the outstanding command."""
    client = _client()
    pending = asyncio.get_event_loop().create_future()
    client._pending_reply = pending
    payload = b"not-a-flexml-reply"

    client._handle_incoming_data(
        {
            "new_application_message": True,
            "application_length": len(payload),
            "app_data": payload,
        }
    )

    assert isinstance(pending.exception(), FlexCProtocolError)


@pytest.mark.asyncio
async def test_repeated_events_do_not_require_poll_resync() -> None:
    """Repeated EVENTs keep the latest acknowledged transport context."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._command_context = _expected_context(_message())
    client._context_event.set()

    for sequence in (41, 42):
        event = {
            **_message(),
            "message_id": MSG_EVENT,
            "rct_sequence": sequence,
            "app_data": b"event",
        }
        with patch(
            "custom_components.spc_flexc.flexc.connection.parse_event_payload",
            return_value=None,
        ):
            await client._handle_message(event)
        assert client._event_resync_started_at is None
        assert client._awaiting_poll_after_event is False
        assert client._context_event.is_set()

    assert client._command_context == _expected_context(event)
    assert client._rct_sequence == 42


@pytest.mark.asyncio
async def test_data_reply_restores_context_after_unsolicited_event() -> None:
    """A validated DATA reply may restore command context after an EVENT."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._command_context = _expected_context(_message())
    client._context_event.set()

    event = {**_message(), "message_id": MSG_EVENT, "app_data": b"event"}
    with patch(
        "custom_components.spc_flexc.flexc.connection.parse_event_payload",
        return_value=None,
    ):
        await client._handle_message(event)

    assert client._command_context == _expected_context(event)
    assert client._awaiting_poll_after_event is False

    data = {
        **_message(),
        "message_id": MSG_DATA,
        "rct_sequence": 53,
        "new_application_message": True,
        "application_length": 0,
        "app_data": b"",
    }
    client._handle_incoming_data = MagicMock()
    await client._handle_message(data)

    assert client._command_context == _expected_context(data)
    assert client._context_event.is_set()
    assert client._awaiting_poll_after_event is False
    client._handle_incoming_data.assert_called_once_with(data)


@pytest.mark.asyncio
async def test_precommand_event_resync_waits_until_fresh_poll() -> None:
    """Pre-command wait does not consume or manufacture command context."""
    client = _client()
    client._send_wire = AsyncMock()
    client._build_clone_ack = MagicMock(return_value=b"ack")
    client._command_context = None
    client._awaiting_poll_after_event = True
    client._context_event.clear()

    waiting = asyncio.create_task(client.async_wait_for_event_resync())
    await asyncio.sleep(0)
    assert not waiting.done()
    assert client._command_context is None

    poll = {**_message(), "message_id": MSG_POLL}
    await client._handle_message(poll)

    assert await waiting >= 0.0
    assert client._command_context == _expected_context(poll)
    assert client._awaiting_poll_after_event is False
    assert await client.async_wait_for_event_resync() == 0.0


@pytest.mark.asyncio
async def test_command_wait_after_event_resumes_on_poll(caplog) -> None:
    """A command waiting after an EVENT resumes only after a fresh POLL."""
    caplog.set_level(logging.DEBUG)
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    client._build_outbound_data = MagicMock(return_value=b"command")
    client._command_context = None
    client._awaiting_poll_after_event = True
    client._context_event.clear()

    task = asyncio.create_task(client.async_send_flexml("<FLEXML/>"))
    await asyncio.sleep(0)
    assert not task.done()
    poll = {**_message(), "message_id": MSG_POLL}
    client._build_clone_ack = MagicMock(return_value=b"ack")
    await client._handle_message(poll)
    await asyncio.sleep(0)
    assert client._pending_reply is not None
    client._pending_reply.set_result("<REPLY/>")
    assert await task == "<REPLY/>"
    assert "FlexC command context wait after EVENT" in caplog.text


@pytest.mark.asyncio
async def test_command_wait_after_event_timeout(caplog) -> None:
    """A missing POLL fails the command without sending stale-context DATA."""
    caplog.set_level(logging.DEBUG)
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    client._command_context = None
    client._awaiting_poll_after_event = True
    client._context_event.clear()

    with (
        patch("custom_components.spc_flexc.flexc.connection.COMMAND_TIMEOUT", 0.001),
        pytest.raises(FlexCConnectionError, match="fresh FlexC POLL"),
    ):
        await client.async_send_flexml("<FLEXML/>")

    client._send_wire.assert_not_awaited()
    assert "FlexC command context wait after EVENT" in caplog.text


def test_session_identity_diagnostic_is_nonblocking_and_deduplicated(caplog) -> None:
    """Identity changes are observed once per field without rejecting frames."""
    client = _client()
    client._session_generation = 3
    connect = {**_message(), "message_id": MSG_CONNECTION_REQUEST}
    client._diagnose_session_identity(connect)
    assert client._session_identity == (
        connect["spt_account"],
        connect["connection_id"],
        connect["rct_identifier"],
    )

    changed = {
        **connect,
        "message_id": MSG_POLL,
        "spt_account": 999,
        "connection_id": 123,
        "rct_identifier": 456,
    }
    with caplog.at_level(logging.WARNING):
        client._diagnose_session_identity(changed)
        client._diagnose_session_identity(changed)
    assert caplog.text.count("identity changed") == 2
    assert "field=connection_id" not in caplog.text
    assert "diagnostic only; frame accepted" in caplog.text
    assert client._session_identity[0] == connect["spt_account"]


def test_session_identity_diagnostic_waits_for_handshake() -> None:
    """An unsolicited pre-handshake frame cannot establish identity."""
    client = _client()
    client._diagnose_session_identity({**_message(), "message_id": MSG_POLL})
    assert client._session_identity is None
    client._diagnose_session_identity(
        {**_message(), "message_id": MSG_CONNECTION_REQUEST_LEGACY}
    )
    assert client._session_identity is not None


@pytest.mark.asyncio
async def test_new_session_fails_previous_pending_command() -> None:
    """Replacing the TCP socket immediately fails an in-flight command."""
    client = _client()
    old_writer = MagicMock()
    old_writer.wait_closed = AsyncMock()
    client._writer = old_writer
    pending = asyncio.get_running_loop().create_future()
    client._pending_reply = pending

    reader = MagicMock()
    reader.readexactly = AsyncMock(side_effect=asyncio.IncompleteReadError(b"", 16))
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.10", 12345)
    writer.wait_closed = AsyncMock()

    await client._handle_client(reader, writer)

    assert isinstance(pending.exception(), FlexCConnectionError)
    assert "replaced" in str(pending.exception())
    old_writer.close.assert_called_once_with()
    assert client._session_generation == 1


@pytest.mark.asyncio
async def test_stale_command_timeout_does_not_close_new_connection() -> None:
    """An old command timeout cannot disconnect a replacement TCP session."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    client._command_context = _expected_context(_message())
    client._context_event.set()
    client._session_generation = 1
    old_writer = MagicMock()
    client._writer = old_writer

    async def send_and_replace(_wire: bytes) -> None:
        client._session_generation = 2
        client._writer = MagicMock()
        client._command_context = _expected_context(_message())
        client._context_event.set()

    client._send_wire.side_effect = send_and_replace

    with (
        patch("custom_components.spc_flexc.flexc.connection.COMMAND_TIMEOUT", 0.001),
        pytest.raises(FlexCConnectionError, match="session changed"),
    ):
        await client.async_send_flexml("<FLEXML/>")

    assert client._session_generation == 2
    assert client._writer is not old_writer
    assert client._command_context is not None
    client._writer.close.assert_not_called()
    old_writer.close.assert_not_called()


@pytest.mark.asyncio
async def test_idle_tcp_connection_is_closed() -> None:
    """A half-open socket must not remain connected indefinitely."""
    client = _client()
    reader = MagicMock()

    async def blocked_read(_size: int) -> bytes:
        await asyncio.sleep(1)
        return b""

    reader.readexactly = AsyncMock(side_effect=blocked_read)
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.10", 12345)
    writer.wait_closed = AsyncMock()

    with patch(
        "custom_components.spc_flexc.flexc.connection.FRAME_IDLE_TIMEOUT", 0.001
    ):
        await client._handle_client(reader, writer)

    writer.close.assert_called_once_with()
    assert client._writer is None
    assert not client.connected


@pytest.mark.asyncio
@pytest.mark.parametrize("message_id", [MSG_KEY_UPDATE, MSG_KEY_ACK])
async def test_key_management_messages_are_observed_without_ack(
    message_id: int, caplog: pytest.LogCaptureFixture
) -> None:
    """Unknown key management must not falsely acknowledge a key rotation."""
    client = _client()
    client._session_generation = 3
    client._send_wire = AsyncMock()

    with caplog.at_level(logging.WARNING):
        await client._handle_message({**_message(), "message_id": message_id})

    client._send_wire.assert_not_awaited()
    assert f"MSG_ID=0x{message_id:02X}" in caplog.text
    assert "session #3" in caplog.text
    assert "no key change or ACK sent" in caplog.text


@pytest.mark.parametrize(
    ("connect_id", "poll_id"),
    [(0x3B9ACA00, 0x77359401), (0x11111111, 0x22222222)],
)
def test_session_identity_learns_first_poll_connection_id(
    caplog: pytest.LogCaptureFixture, connect_id: int, poll_id: int
) -> None:
    """Learn a panel-independent active ID without flagging CONNECT transitions."""
    client = _client()
    base = _message()
    with caplog.at_level(logging.INFO):
        client._diagnose_session_identity(
            {
                **base,
                "message_id": MSG_CONNECTION_REQUEST_LEGACY,
                "connection_id": connect_id,
            }
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_EVENT, "connection_id": poll_id}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_POLL, "connection_id": poll_id}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_DATA, "connection_id": poll_id}
        )
    assert client._session_identity[1] == poll_id
    assert "identity changed: field=connection_id" not in caplog.text

    with caplog.at_level(logging.WARNING):
        client._diagnose_session_identity(
            {**base, "message_id": MSG_EVENT, "connection_id": poll_id + 1}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_EVENT, "connection_id": poll_id + 1}
        )
    assert caplog.text.count("identity changed: field=connection_id") == 1


def test_connection_request_02_uses_first_poll_baseline(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A modern CONNECT also learns the active ID without hardcoded assumptions."""
    client = _client()
    base = _message()
    with caplog.at_level(logging.WARNING):
        client._diagnose_session_identity(
            {**base, "message_id": MSG_CONNECTION_REQUEST, "connection_id": 11}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_POLL, "connection_id": 12}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_DATA, "connection_id": 12}
        )
    assert client._session_identity[1] == 12
    assert "identity changed: field=connection_id" not in caplog.text


def test_auto_assigned_atp_account_in_connect_ack(monkeypatch) -> None:
    """An ATP account of zero receives a stable, nonzero assigned account."""
    client = _client()
    monkeypatch.setattr(
        "custom_components.spc_flexc.flexc.connection.secrets.randbelow",
        lambda _: 12345677,
    )
    request = {
        **_message(),
        "message_id": MSG_CONNECTION_REQUEST_LEGACY,
        "spt_account": 0,
    }
    client._learn_connect_account(request)
    parsed = client._parse_frame(client._build_connection_ack(request))
    assert parsed["spt_account"] == 12345678
    assert parsed["sha1_ok"] is True
    assert client._account_for_ack(request) == 12345678
    poll = {**request, "message_id": MSG_POLL, "spt_account": 12345678}
    assert client._account_for_ack(poll) == 12345678


def test_explicit_atp_account_remains_unchanged() -> None:
    """An explicit ATP account is echoed rather than reassigned."""
    client = _client()
    request = {
        **_message(),
        "message_id": MSG_CONNECTION_REQUEST_LEGACY,
        "spt_account": 87654321,
    }
    client._learn_connect_account(request)
    parsed = client._parse_frame(client._build_connection_ack(request))
    assert parsed["spt_account"] == 87654321
    assert client._assigned_spt_account == 87654321


@pytest.mark.asyncio
async def test_modern_connect_assigns_account_in_ack(monkeypatch) -> None:
    """Modern CONNECT 0x02 also returns the assigned ATP account."""
    client = _client()
    monkeypatch.setattr(
        "custom_components.spc_flexc.flexc.connection.secrets.randbelow",
        lambda _: 3456788,
    )
    client._send_wire = AsyncMock()
    request = {
        **_message(),
        "message_id": MSG_CONNECTION_REQUEST,
        "spt_account": 0,
    }
    await client._handle_message(request)

    client._send_wire.assert_awaited_once()
    parsed = client._parse_frame(client._send_wire.await_args.args[0])
    assert parsed["message_id"] == 0x03
    assert parsed["spt_account"] == 3456789
    assert parsed["sha1_ok"] is True


def test_assigned_account_is_not_reused_for_unrelated_ack(monkeypatch) -> None:
    """A later POLL ACK echoes the panel's active account, not stale CONNECT data."""
    client = _client()
    monkeypatch.setattr(
        "custom_components.spc_flexc.flexc.connection.secrets.randbelow",
        lambda _: 2345677,
    )
    connect = {
        **_message(),
        "message_id": MSG_CONNECTION_REQUEST_LEGACY,
        "spt_account": 0,
    }
    client._learn_connect_account(connect)
    assert client._account_for_ack(connect) == 2345678

    poll = {
        **_message(),
        "message_id": MSG_POLL,
        "spt_account": 2345678,
    }
    parsed = client._parse_frame(client._build_clone_ack(poll, 0x21))
    assert parsed["spt_account"] == 2345678
    assert parsed["sha1_ok"] is True


def test_auto_assigned_account_changes_for_next_connect(monkeypatch) -> None:
    """A new CONNECT assignment replaces the previous session's account."""
    client = _client()
    generated = iter((1111110, 2222221))
    monkeypatch.setattr(
        "custom_components.spc_flexc.flexc.connection.secrets.randbelow",
        lambda _: next(generated),
    )
    connect = {
        **_message(),
        "message_id": MSG_CONNECTION_REQUEST_LEGACY,
        "spt_account": 0,
    }
    client._learn_connect_account(connect)
    first = client._parse_frame(client._build_connection_ack(connect))
    client._assigned_spt_account = None
    client._learn_connect_account(connect)
    second = client._parse_frame(client._build_connection_ack(connect))

    assert first["spt_account"] == 1111111
    assert second["spt_account"] == 2222222
    assert first["sha1_ok"] is True
    assert second["sha1_ok"] is True


def test_auto_assigned_account_transition_on_first_poll_is_not_identity_warning(
    caplog,
) -> None:
    """A nonzero account on first POLL may represent auto-assignment."""
    client = _client()
    base = _message()
    with caplog.at_level(logging.WARNING):
        client._diagnose_session_identity(
            {**base, "message_id": MSG_CONNECTION_REQUEST, "spt_account": 0}
        )
        client._diagnose_session_identity(
            {**base, "message_id": MSG_POLL, "spt_account": 12345678}
        )
    assert client._session_identity is not None
    assert client._session_identity[0] == 12345678
    assert "identity changed: field=spt_account" not in caplog.text


@pytest.mark.parametrize(
    ("command", "expected_timeout"),
    [
        ("CMD_GET_ACCESS_LOG", 120.0),
        ("CMD_GET_SYSTEM_LOG", 120.0),
        ("CMD_GET_ZONE_LOG", 120.0),
        ("CMD_GET_WIRELESS_LOG", 120.0),
        ("CMD_GET_FLEXC_ATS_EVENT_LOG", 120.0),
        ("CMD_GET_FLEXC_ATS_NETWORK_LOG", 120.0),
        ("CMD_GET_FLEXC_ATP_LOG", 120.0),
        ("CMD_GET_FLEXC_ATP_NETWORK_LOG", 120.0),
        ("CMD_STATUS_PANEL", 15.0),
    ],
)
@pytest.mark.asyncio
async def test_command_reply_timeout_by_kind(
    command: str, expected_timeout: float
) -> None:
    """Only log reads receive the extended reply deadline."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._command_context = _expected_context(_message())
    client._context_event.set()

    async def send_reply(_wire: bytes) -> None:
        assert client._pending_reply is not None
        client._pending_reply.set_result("<REPLY/>")

    client._send_wire = AsyncMock(side_effect=send_reply)
    with patch(
        "custom_components.spc_flexc.flexc.connection.asyncio.timeout",
        wraps=asyncio.timeout,
    ) as timeout:
        assert await client.async_send_flexml(f"<{command}/>") == "<REPLY/>"
    timeout.assert_called_once_with(expected_timeout)


@pytest.mark.asyncio
async def test_command_function_is_built_after_the_wait_for_context() -> None:
    """A command carrying the time is built only when it goes out."""
    client = _client()
    client.async_ensure_connected = AsyncMock()
    client._send_wire = AsyncMock()
    client._build_outbound_data = MagicMock(return_value=b"command")
    client._command_context = None
    client._context_event.clear()
    build = MagicMock(return_value="<FLEXML/>")

    task = asyncio.create_task(client.async_send_flexml(build))
    await asyncio.sleep(0)
    build.assert_not_called()

    client._command_context = _expected_context(_message())
    client._context_event.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    build.assert_called_once()
    client._pending_reply.set_result("<REPLY/>")
    assert await task == "<REPLY/>"


@pytest.mark.parametrize("value", [None, "", "ab" * 16])
def test_custom_iv_candidates(value: str | None) -> None:
    """Only a nonempty distinct custom IV extends the known candidates."""
    baseline = _client()
    client = FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: value})
    extra = (bytes.fromhex(value),) if value else ()
    assert client._iv_candidates == baseline._iv_candidates + extra
    assert client._iv == baseline._iv
    for known in baseline._iv_candidates:
        client = FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: known.hex()})
        assert client._iv_candidates == baseline._iv_candidates


@pytest.mark.parametrize("value", ["not-hex", "ab" * 15, "ab " * 16, 123])
def test_invalid_custom_iv_rejected(value: object) -> None:
    """Invalid stored configuration is rejected before connecting."""
    with pytest.raises(ValueError, match="32 hexadecimal characters"):
        FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: value})


@pytest.mark.parametrize("candidate_index", [0, 1, 2])
def test_custom_iv_selection(
    candidate_index: int, caplog: pytest.LogCaptureFixture
) -> None:
    """All three IV candidates still require a matching digest."""
    value = "ab" * 16
    client = FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: value})
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    plain = bytearray(48)
    plain[18] = MSG_CONNECTION_REQUEST_LEGACY
    plain[28:48] = client._digest_for(clear, plain)
    selected_iv = client._iv_candidates[candidate_index]
    wire = clear + AES.new(client._key, AES.MODE_CBC, selected_iv).encrypt(bytes(plain))

    with caplog.at_level(logging.INFO):
        parsed = client._parse_frame(wire)

    assert parsed["sha1_ok"] is True
    assert client._iv == selected_iv
    response = client._encrypt_message(clear, plain)
    decrypted = AES.new(client._key, AES.MODE_CBC, selected_iv).decrypt(response[16:])
    assert decrypted[28:48] == client._digest_for(clear, decrypted)
    assert value not in caplog.text


@pytest.mark.parametrize("wrong_key", [False, True])
def test_custom_iv_rejects_invalid_frames(wrong_key: bool) -> None:
    """A custom IV never permits invalid checksums or the wrong AES key."""
    value = "ab" * 16
    client = FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: value})
    clear = bytes((PROTOCOL_ID, PROTOCOL_VERSION)) + b"\x00" * 14
    plain = bytearray(48)
    key = b"\x22" * 32 if wrong_key else client._key
    if wrong_key:
        plain[28:48] = client._digest_for(clear, plain)
    wire = clear + AES.new(key, AES.MODE_CBC, bytes.fromhex(value)).encrypt(
        bytes(plain)
    )
    assert client._parse_frame(wire)["sha1_ok"] is False
    assert client._iv == client._iv_candidates[0]


@pytest.mark.asyncio
async def test_custom_iv_reconnect_resets_selection() -> None:
    """A new TCP session starts with the normal IV and retains the candidates."""
    value = "ab" * 16
    client = FlexCClient({**_config("11" * 32), CONF_CUSTOM_IV: value})
    client._iv = bytes.fromhex(value)
    reader = MagicMock()
    reader.readexactly = AsyncMock(side_effect=asyncio.IncompleteReadError(b"", 16))
    writer = MagicMock()
    writer.get_extra_info.return_value = ("192.0.2.10", 12345)
    writer.wait_closed = AsyncMock()

    await client._handle_client(reader, writer)

    assert client._iv == client._iv_candidates[0]
    assert client._iv_candidates[-1] == bytes.fromhex(value)
