from __future__ import annotations

import errno
from typing import Protocol, cast

import pytest
from ats_pipewire_native._native import (  # type: ignore[import-untyped]
    ffi,
    lib,
)


class _Pointer(Protocol):
    def __getitem__(
        self,
        index: int,
    ) -> object: ...


@pytest.mark.parametrize(
    "constructor_name",
    [
        "ats_pw_microphone_create",
        "ats_pw_system_audio_create",
    ],
    ids=["microphone", "system-audio"],
)
def test_capture_requires_started_client(
    constructor_name: str,
) -> None:
    constructor = getattr(lib, constructor_name)

    client_pointer = cast(
        _Pointer,
        ffi.new("ats_pw_client **"),
    )

    capture_pointer = cast(
        _Pointer,
        ffi.new("ats_pw_capture **"),
    )

    error = ffi.new("ats_pw_error *")

    assert (
        lib.ats_pw_client_create(
            client_pointer,
            error,
        )
        == 0
    )

    client = client_pointer[0]

    try:
        assert (
            constructor(
                client,
                4,
                65_536,
                capture_pointer,
                error,
            )
            == 0
        )

        capture = capture_pointer[0]

        try:
            result = int(
                lib.ats_pw_capture_start(
                    capture,
                    error,
                )
            )

            assert result == -errno.ENOTCONN

            record = ffi.new("ats_pw_transport_record *")

            payload = ffi.new(
                "unsigned char[]",
                65_536,
            )

            assert (
                lib.ats_pw_capture_read(
                    capture,
                    record,
                    payload,
                    65_536,
                )
                == lib.ATS_PW_TRANSPORT_READ_EMPTY
            )

        finally:
            lib.ats_pw_capture_destroy(capture)

    finally:
        lib.ats_pw_client_destroy(client)


def test_capture_instances_have_independent_transport_configuration() -> None:
    client_pointer = ffi.new("ats_pw_client **")
    microphone_pointer = ffi.new("ats_pw_capture **")
    system_audio_pointer = ffi.new("ats_pw_capture **")

    error = ffi.new("ats_pw_error *")

    assert (
        lib.ats_pw_client_create(
            client_pointer,
            error,
        )
        == 0
    )

    client = client_pointer[0]

    microphone = ffi.NULL
    system_audio = ffi.NULL

    try:
        assert (
            lib.ats_pw_microphone_create(
                client,
                4,
                4_096,
                microphone_pointer,
                error,
            )
            == 0
        )

        microphone = microphone_pointer[0]

        assert (
            lib.ats_pw_system_audio_create(
                client,
                8,
                8_192,
                system_audio_pointer,
                error,
            )
            == 0
        )

        system_audio = system_audio_pointer[0]

        assert microphone != system_audio

        microphone_stats = ffi.new("ats_pw_capture_stats *")

        system_audio_stats = ffi.new("ats_pw_capture_stats *")

        lib.ats_pw_capture_get_stats(
            microphone,
            microphone_stats,
        )

        lib.ats_pw_capture_get_stats(
            system_audio,
            system_audio_stats,
        )

        assert microphone_stats.transport.capacity == 4
        assert microphone_stats.transport.max_payload_size == 4_096

        assert system_audio_stats.transport.capacity == 8
        assert system_audio_stats.transport.max_payload_size == 8_192

        for stats in (
            microphone_stats,
            system_audio_stats,
        ):
            assert stats.stream_state == lib.ATS_PW_CAPTURE_STATE_UNCONNECTED

            assert stats.process_callbacks == 0
            assert stats.transport.depth == 0
            assert stats.transport.written_records == 0
            assert stats.transport.dropped_records == 0

        lib.ats_pw_capture_destroy(microphone)
        microphone = ffi.NULL

        # Destroying one capture must not invalidate
        # the other capture's transport.
        lib.ats_pw_capture_get_stats(
            system_audio,
            system_audio_stats,
        )

        assert system_audio_stats.transport.capacity == 8
        assert system_audio_stats.transport.max_payload_size == 8_192

    finally:
        if microphone != ffi.NULL:
            lib.ats_pw_capture_destroy(microphone)

        if system_audio != ffi.NULL:
            lib.ats_pw_capture_destroy(system_audio)

        lib.ats_pw_client_destroy(client)


@pytest.mark.parametrize(
    "constructor_name",
    [
        "ats_pw_microphone_create",
        "ats_pw_system_audio_create",
    ],
    ids=["microphone", "system-audio"],
)
def test_capture_constructor_rejects_null_client(
    constructor_name: str,
) -> None:
    constructor = getattr(lib, constructor_name)

    capture_pointer = ffi.new("ats_pw_capture **")
    error = ffi.new("ats_pw_error *")

    result = int(
        constructor(
            ffi.NULL,
            4,
            65_536,
            capture_pointer,
            error,
        )
    )

    assert result == -errno.EINVAL
    assert error.code == errno.EINVAL
    assert capture_pointer[0] == ffi.NULL
