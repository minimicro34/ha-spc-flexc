"""Regression cases for the optional, conservative Ethernet totals."""

from datetime import UTC, datetime, timedelta

from custom_components.spc_flexc.ethernet_history import MODULUS, EthernetHistory

START = datetime(2026, 1, 1, tzinfo=UTC)
LATER = START + timedelta(minutes=5)


def sample(tx: int, packets: int, rx: int, received: int) -> dict[str, int]:
    return {
        "TX_BYTES": tx,
        "TX_PACKETS": packets,
        "RX_BYTES": rx,
        "RX_PACKETS": received,
    }


def test_initial_baseline_and_persistence() -> None:
    history = EthernetHistory()
    assert history.observe(sample(100, 10, 200, 20), START) == sample(0, 0, 0, 0)
    assert history.observe(sample(150, 15, 250, 25), LATER) == sample(50, 5, 50, 5)
    restored = EthernetHistory.restore(history.dump())
    assert restored.observe(
        sample(160, 16, 280, 28), LATER + timedelta(minutes=5)
    ) == sample(60, 6, 80, 8)


def test_isolated_tx_bytes_rollover() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 15, 550, 25), LATER) == sample(150, 5, 50, 5)


def test_reconnection_does_not_assume_rollover() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 15, 550, 25), LATER, continuous=False) == sample(
        0, 5, 50, 5
    )


def test_all_counters_fall() -> None:
    history = EthernetHistory()
    history.observe(sample(MODULUS - 100, 10, 500, 20), START)
    assert history.observe(sample(50, 5, 100, 2), LATER) == sample(50, 5, 100, 2)


def test_observed_boot_even_if_not_all_counters_fall() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 500, 20), START)
    boot = START + timedelta(minutes=1)
    assert history.observe_boot(boot, LATER)
    assert not history.observe_boot(boot, LATER)
    assert not history.observe_boot(START, LATER)
    assert not history.observe_boot(LATER + timedelta(seconds=1), LATER)
    restored = EthernetHistory.restore(history.dump())
    assert restored.last_boot == boot
    assert restored.observe(sample(150, 5, 100, 2), LATER) == sample(150, 5, 100, 2)


def test_unknown_width_and_non_boundary_drop() -> None:
    history = EthernetHistory()
    history.observe(sample(10000, 10, MODULUS - 100, 20), START)
    assert history.observe(sample(50, 15, 50, 25), LATER) == sample(0, 5, 0, 5)


def test_invalid_duplicate_and_long_gap_rebaseline() -> None:
    history = EthernetHistory()
    history.observe(sample(100, 10, 500, 20), START)
    assert history.observe({"TX_BYTES": 200}, LATER) == {}
    assert history.observe(sample(200, 20, 600, 30), START) == {}
    late = START + timedelta(hours=2)
    assert history.observe(sample(300, 30, 700, 40), late) == sample(0, 0, 0, 0)
    assert history.observe(
        sample(350, 35, 750, 45), late + timedelta(minutes=5)
    ) == sample(50, 5, 50, 5)


def test_invalid_storage() -> None:
    assert EthernetHistory.restore(None) == EthernetHistory()
    assert (
        EthernetHistory.restore({"totals": sample(-1, 10, 20, 30), "sampled_at": "bad"})
        == EthernetHistory()
    )
    assert (
        EthernetHistory.restore({"last_boot": "2026-01-01T00:00:00"})
        == EthernetHistory()
    )
