from __future__ import annotations

import errno
import time
from concurrent.futures import (
    ThreadPoolExecutor,
)
from threading import Barrier, Event
from typing import Protocol, cast

from ats_pipewire_native._native import (  # type: ignore[import-untyped]
    ffi,
    lib,
)


class _TransportPointer(Protocol):
    def __getitem__(
        self,
        index: int,
    ) -> object: ...


def _create_transport(
    *,
    capacity: int,
    max_payload_size: int,
) -> object:
    transport_pointer = cast(
        _TransportPointer,
        ffi.new("ats_pw_transport **"),
    )
    error = ffi.new("ats_pw_error *")

    result = int(
        lib.ats_pw_transport_create(
            capacity,
            max_payload_size,
            transport_pointer,
            error,
        )
    )

    assert result == 0

    return transport_pointer[0]


def test_transport_round_trips_record_and_payload() -> None:
    transport = _create_transport(
        capacity=4,
        max_payload_size=32,
    )

    try:
        record = ffi.new("ats_pw_transport_record *")
        record.timestamp_ns = 123_456_789
        record.sample_rate = 48_000
        record.channels = 2
        record.sample_type = lib.ATS_PW_SAMPLE_TYPE_INT16
        record.frame_count = 3
        record.payload_size = 6

        payload = ffi.new(
            "unsigned char[]",
            b"abcdef",
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                payload,
            )
            == 0
        )

        out_record = ffi.new("ats_pw_transport_record *")
        out_payload = ffi.new(
            "unsigned char[]",
            32,
        )

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                out_payload,
                32,
            )
            == lib.ATS_PW_TRANSPORT_READ_OK
        )

        assert out_record.timestamp_ns == 123_456_789
        assert out_record.sample_rate == 48_000
        assert out_record.channels == 2
        assert out_record.sample_type == lib.ATS_PW_SAMPLE_TYPE_INT16
        assert out_record.frame_count == 3
        assert out_record.payload_size == 6

        assert (
            bytes(
                ffi.buffer(
                    out_payload,
                    6,
                )
            )
            == b"abcdef"
        )

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_empty_transport_returns_empty_status() -> None:
    transport = _create_transport(
        capacity=2,
        max_payload_size=8,
    )

    try:
        out_record = ffi.new("ats_pw_transport_record *")
        out_payload = ffi.new(
            "unsigned char[]",
            8,
        )

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                out_payload,
                8,
            )
            == lib.ATS_PW_TRANSPORT_READ_EMPTY
        )

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_full_transport_rejects_newest_record() -> None:
    transport = _create_transport(
        capacity=2,
        max_payload_size=8,
    )

    try:
        record = ffi.new("ats_pw_transport_record *")
        record.sample_rate = 48_000
        record.channels = 1
        record.sample_type = lib.ATS_PW_SAMPLE_TYPE_INT16
        record.frame_count = 1
        record.payload_size = 1

        first = ffi.new(
            "unsigned char[]",
            b"a",
        )
        second = ffi.new(
            "unsigned char[]",
            b"b",
        )
        third = ffi.new(
            "unsigned char[]",
            b"c",
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                first,
            )
            == 0
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                second,
            )
            == 0
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                third,
            )
            == -errno.EAGAIN
        )

        stats = ffi.new("ats_pw_transport_stats *")

        lib.ats_pw_transport_get_stats(
            transport,
            stats,
        )

        assert stats.written_records == 2
        assert stats.read_records == 0
        assert stats.dropped_records == 1
        assert stats.depth == 2
        assert stats.depth_valid == 1

        out_record = ffi.new("ats_pw_transport_record *")
        out_payload = ffi.new(
            "unsigned char[]",
            8,
        )

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                out_payload,
                8,
            )
            == lib.ATS_PW_TRANSPORT_READ_OK
        )
        assert out_payload[0] == ord("a")

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                out_payload,
                8,
            )
            == lib.ATS_PW_TRANSPORT_READ_OK
        )
        assert out_payload[0] == ord("b")

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_oversized_payload_is_rejected() -> None:
    transport = _create_transport(
        capacity=2,
        max_payload_size=4,
    )

    try:
        record = ffi.new("ats_pw_transport_record *")
        record.payload_size = 5

        payload = ffi.new(
            "unsigned char[]",
            b"abcde",
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                payload,
            )
            == -errno.EMSGSIZE
        )

        stats = ffi.new("ats_pw_transport_stats *")

        lib.ats_pw_transport_get_stats(
            transport,
            stats,
        )

        assert stats.depth == 0
        assert stats.depth_valid == 1
        assert stats.dropped_records == 0

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_small_read_buffer_does_not_consume_record() -> None:
    transport = _create_transport(
        capacity=2,
        max_payload_size=8,
    )

    try:
        record = ffi.new("ats_pw_transport_record *")
        record.payload_size = 4

        payload = ffi.new(
            "unsigned char[]",
            b"abcd",
        )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                payload,
            )
            == 0
        )

        out_record = ffi.new("ats_pw_transport_record *")
        small_buffer = ffi.new(
            "unsigned char[]",
            2,
        )

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                small_buffer,
                2,
            )
            == -errno.ENOBUFS
        )

        stats = ffi.new("ats_pw_transport_stats *")

        lib.ats_pw_transport_get_stats(
            transport,
            stats,
        )

        assert stats.depth == 1
        assert stats.depth_valid == 1

        correct_buffer = ffi.new(
            "unsigned char[]",
            8,
        )

        assert (
            lib.ats_pw_transport_read(
                transport,
                out_record,
                correct_buffer,
                8,
            )
            == lib.ATS_PW_TRANSPORT_READ_OK
        )

        assert (
            bytes(
                ffi.buffer(
                    correct_buffer,
                    4,
                )
            )
            == b"abcd"
        )

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_transport_stats_are_exact_when_quiescent() -> None:
    transport = _create_transport(
        capacity=4,
        max_payload_size=8,
    )

    try:
        stats = ffi.new("ats_pw_transport_stats *")

        record = ffi.new("ats_pw_transport_record *")
        record.sample_rate = 48_000
        record.channels = 1
        record.sample_type = lib.ATS_PW_SAMPLE_TYPE_INT16
        record.frame_count = 4
        record.payload_size = 8

        payload = ffi.new("uint64_t *")

        out_record = ffi.new("ats_pw_transport_record *")
        out_payload = ffi.new("uint64_t *")

        def assert_stats(
            *,
            written: int,
            read: int,
            dropped: int,
            depth: int,
        ) -> None:
            lib.ats_pw_transport_get_stats(
                transport,
                stats,
            )

            assert stats.depth_valid == 1
            assert stats.written_records == written
            assert stats.read_records == read
            assert stats.dropped_records == dropped
            assert stats.depth == depth
            assert stats.capacity == 4
            assert stats.max_payload_size == 8

        assert_stats(
            written=0,
            read=0,
            dropped=0,
            depth=0,
        )

        for sequence in range(4):
            record.timestamp_ns = sequence
            payload[0] = sequence

            assert (
                lib.ats_pw_transport_write(
                    transport,
                    record,
                    payload,
                )
                == 0
            )

            assert_stats(
                written=sequence + 1,
                read=0,
                dropped=0,
                depth=sequence + 1,
            )

        assert (
            lib.ats_pw_transport_write(
                transport,
                record,
                payload,
            )
            == -errno.EAGAIN
        )

        assert_stats(
            written=4,
            read=0,
            dropped=1,
            depth=4,
        )

        for sequence in range(4):
            assert (
                lib.ats_pw_transport_read(
                    transport,
                    out_record,
                    out_payload,
                    8,
                )
                == lib.ATS_PW_TRANSPORT_READ_OK
            )

            assert out_record.timestamp_ns == sequence
            assert out_payload[0] == sequence

            assert_stats(
                written=4,
                read=sequence + 1,
                dropped=1,
                depth=3 - sequence,
            )

    finally:
        lib.ats_pw_transport_destroy(transport)


def test_transport_is_safe_with_concurrent_statistics_observer() -> None:
    capacity = 8
    record_count = 20_000

    transport = _create_transport(
        capacity=capacity,
        max_payload_size=8,
    )

    barrier = Barrier(3, timeout=5.0)

    cancelled = Event()
    consumer_finished = Event()
    observer_ready = Event()

    deadline = time.monotonic() + 15.0

    def check_progress() -> None:
        if cancelled.is_set():
            raise AssertionError("Concurrent transport test cancelled")

        if time.monotonic() >= deadline:
            raise AssertionError("Concurrent transport test timed out")

    def produce() -> int:
        rejected_writes = 0

        try:
            record = ffi.new("ats_pw_transport_record *")
            record.sample_rate = 48_000
            record.channels = 1
            record.sample_type = lib.ATS_PW_SAMPLE_TYPE_INT16
            record.frame_count = 4
            record.payload_size = 8

            payload = ffi.new("uint64_t *")

            barrier.wait()

            while not observer_ready.wait(timeout=0.01):
                check_progress()

            for sequence in range(record_count):
                record.timestamp_ns = sequence
                payload[0] = sequence

                while True:
                    check_progress()

                    result = int(
                        lib.ats_pw_transport_write(
                            transport,
                            record,
                            payload,
                        )
                    )

                    if result == 0:
                        break

                    assert result == -errno.EAGAIN

                    rejected_writes += 1

                    time.sleep(0)

            return rejected_writes

        except BaseException:
            cancelled.set()
            raise

    def consume() -> list[int]:
        values: list[int] = []

        try:
            record = ffi.new("ats_pw_transport_record *")
            payload = ffi.new("uint64_t *")

            barrier.wait()

            while len(values) < record_count:
                check_progress()

                result = int(
                    lib.ats_pw_transport_read(
                        transport,
                        record,
                        payload,
                        8,
                    )
                )

                if result == lib.ATS_PW_TRANSPORT_READ_EMPTY:
                    time.sleep(0)
                    continue

                assert result == lib.ATS_PW_TRANSPORT_READ_OK

                expected_sequence = len(values)

                assert record.timestamp_ns == expected_sequence
                assert record.sample_rate == 48_000
                assert record.channels == 1
                assert record.sample_type == (lib.ATS_PW_SAMPLE_TYPE_INT16)
                assert record.frame_count == 4
                assert record.payload_size == 8
                assert payload[0] == expected_sequence

                values.append(int(payload[0]))

            consumer_finished.set()

            return values

        except BaseException:
            cancelled.set()
            raise

    def observe() -> tuple[int, int, int]:
        observations = 0
        valid_observations = 0
        invalid_observations = 0

        previous_written = 0
        previous_read = 0
        previous_dropped = 0

        try:
            stats = ffi.new("ats_pw_transport_stats *")

            barrier.wait()

            while True:
                check_progress()

                lib.ats_pw_transport_get_stats(
                    transport,
                    stats,
                )

                observations += 1

                assert stats.capacity == capacity
                assert stats.max_payload_size == 8

                assert stats.written_records >= previous_written
                assert stats.read_records >= previous_read
                assert stats.dropped_records >= previous_dropped

                assert stats.written_records <= record_count
                assert stats.read_records <= record_count

                previous_written = int(stats.written_records)
                previous_read = int(stats.read_records)
                previous_dropped = int(stats.dropped_records)

                assert stats.depth_valid in (0, 1)

                if stats.depth_valid == 1:
                    valid_observations += 1

                    assert 0 <= stats.depth <= capacity

                    assert stats.written_records >= stats.read_records

                    assert stats.depth == (stats.written_records - stats.read_records)
                else:
                    invalid_observations += 1

                    assert stats.depth == 0

                observer_ready.set()

                if consumer_finished.is_set():
                    break

                time.sleep(0)

            return (
                observations,
                valid_observations,
                invalid_observations,
            )

        except BaseException:
            cancelled.set()
            raise

    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            producer = executor.submit(produce)
            consumer = executor.submit(consume)
            observer = executor.submit(observe)

            try:
                rejected_writes = producer.result(timeout=20)
                values = consumer.result(timeout=20)

                (
                    observations,
                    valid_observations,
                    invalid_observations,
                ) = observer.result(timeout=20)

            finally:
                cancelled.set()

        assert values == list(range(record_count))

        assert observations > 1
        assert valid_observations > 0

        assert observations == (valid_observations + invalid_observations)

        stats = ffi.new("ats_pw_transport_stats *")

        lib.ats_pw_transport_get_stats(
            transport,
            stats,
        )

        assert stats.depth_valid == 1
        assert stats.written_records == record_count
        assert stats.read_records == record_count
        assert stats.dropped_records == rejected_writes
        assert stats.depth == 0

    finally:
        lib.ats_pw_transport_destroy(transport)
