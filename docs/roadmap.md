# Roadmap

## ✅ Completed milestone — Complete two-sided conversation transcription

The service now supports a complete local two-sided conversation pipeline:

```text
System AudioCapture ─→ source-local processing ─→ aggregator ─→ preprocessor ─┐
                                                                             │
                                                                             ▼
                                                                  shared bounded
                                                               TranscriptionExecutor
                                                                             │
                                                                             ▼
                                                                  source-aware
                                                               transcription policy
                                                                             │
                                                                             ▼
                                                                    Faster-Whisper
                                                                             │
                                                                             ▼
                                                                      persistence

Microphone AudioCapture → source-local processing → aggregator → preprocessor ┘
```

The milestone includes:

- Windows system-audio capture;
- Windows microphone capture;
- independent source-local normalization;
- independent VAD and speech segmentation;
- shared monotonic conversation timeline;
- source-preserving transcription and persistence;
- automatic default-output recovery;
- automatic default-microphone recovery;
- per-source transcription-segment aggregation;
- bounded non-blocking transcription execution;
- runtime overload rejection without crashing the service;
- concurrent Faster-Whisper execution;
- multi-worker lifecycle supervision;
- graceful draining of accepted transcription work;
- application-owned rotating file logging;
- queue, aggregation, capture, and concurrency observability.
- per-source transcription-audio preprocessing;
- per-source multilingual transcription policy with adaptive language state;

### ADR-042 concurrency validation

Concurrent transcription execution has been implemented and validated.

Real-conversation benchmarks produced approximately:

```text
Workers    Rejection    Avg queue wait    Avg inference
--------------------------------------------------------
1          18.36%       28.263 s          4.207 s
2           9.52%       17.676 s          6.740 s
3           0.00%       10.779 s          8.130 s
```

Incoming transcription workload was similar across the three measured
conversations at approximately 18 jobs per minute.

All benchmark runs retained:

```text
capture frames dropped = 0
transcription failures = 0
```

Three workers delivered the highest measured transcription throughput but
kept CPU utilization above approximately 90% during intensive conversation.

The selected default is therefore:

```yaml
transcription:
  worker_count: 2
```

Two workers provide the preferred balance between transcript completeness,
queue latency, and leaving compute capacity available to the call application
and other workloads running on the user's machine.

`worker_count` remains configurable for machines or workloads requiring a
different resource/throughput trade-off.

ADR-042 is considered implemented and runtime validated.

---

## 🎯 Current milestone — Conversation quality and operational hardening

The core capture-to-persistence architecture is now functional.

The next milestone is to improve the quality and operational reliability of
real long-running conversations without destabilizing the validated execution
architecture.

### Completed quality slices

Multilingual transcription quality has moved from investigation into an
implemented source-aware policy.

Completed work includes:

- per-source `auto`, `fixed`, and `adaptive` language modes;
- conversation-scoped adaptive language state;
- probe-based language establishment and switching;
- confirmation hysteresis for language switches;
- explicit-language decoding for short established-language speech;
- low-confidence fallback to the established language;
- structured adaptive-language decision observability;
- exact captured microphone-audio replay and language-detection benchmarking;
- configurable microphone transcription gain;
- `0.0 dB` gain as the safe default;
- clipping observability for excessive configured gain.

Automatic microphone gain control and automatic normalization remain outside
the current scope.

### Current priorities

1. **Long-running stability**
   - continue real 15–30+ minute conversation runs;
   - verify capture remains drop-free;
   - verify executor lifecycle remains clean;
   - watch for resource degradation over time.

2. **Transcription overload visibility**
   - continue using executor rejection and queue-wait statistics as the
     authoritative transcription-capacity signals;
   - preserve reject-newest bounded overload behavior;
   - avoid increasing queue capacity merely to hide sustained throughput
     deficits.

3. **Multilingual transcription validation**
   - continue validating adaptive language behavior in longer real
     conversations;
   - include repeated genuine language switches and short speech around those
     transitions;
   - validate independent language behavior across `system_audio` and
     `microphone`;
   - tune adaptive thresholds only from measured runtime evidence.

4. **Source quality**
   - keep microphone transcription gain optional and configuration-driven;
   - retain `0.0 dB` as the default;
   - validate useful gain values on additional microphone/device types before
     recommending hardware-specific values;
   - evaluate VAD/segmentation changes only from measured conversation evidence;
   - do not introduce automatic gain control or normalization without new
     evidence.

5. **Resource behavior**
   - retain the validated runtime-specific worker defaults:
   - CPU: two workers;
   - AMD/TheRock: one worker;
   - treat other worker counts as explicit machine-specific tuning;
   - avoid automatic worker scaling until there is evidence that it can be done
     reliably.

### Definition of success

The next milestone succeeds when normal real conversations can run for
extended periods while maintaining:

```text
capture-frame drops = 0
application remains responsive
graceful shutdown remains correct
accepted transcription work drains correctly
transcription overload remains observable and bounded
CPU/resource usage remains acceptable for normal desktop use
```

Transcript-quality improvements must not compromise these runtime guarantees.


## As of 2026-08-29 — reliable multi-source Windows capture

### Completed

✅ Two independent capture paths:

```text
system_audio
microphone
```

✅ Shared monotonic conversation timeline

✅ Source-specific normalization, VAD, segmentation, and transcription
aggregation

✅ Shared bounded transcription executor

✅ Concurrent Faster-Whisper execution

✅ `worker_count=2` selected as the balanced default after real-call
benchmarking

✅ Source-tagged SQLite persistence

✅ Windows default render monitoring:

```text
eRender / eConsole
```

✅ Windows default microphone monitoring:

```text
eCapture / eConsole
```

✅ ADR-043 — process-wide PortAudio refresh

A controlled two-PyAudio experiment demonstrated that recreating only one
PyAudio instance can retain stale default-device enumeration while another
instance remains alive.

Default-device changes now coordinate:

```text
all streams closed
        ↓
all PyAudio sessions terminated
        ↓
notification burst settles
        ↓
fresh source-owned sessions created
        ↓
current defaults rediscovered
```

✅ Duplicate Core Audio notification bursts coalesced into one refresh

✅ Source-local native recovery suspended during coordinated refresh

✅ Settings-based output switching validated in both directions

✅ Settings-based microphone switching validated in both directions

✅ Physical disconnect/reconnect validated

✅ Startup with microphone unavailable validated

✅ Later microphone availability/recovery validated

✅ Recovery backoff interrupted immediately by a default-device notification

✅ Both processing paths receive discontinuity reset after coordinated refresh

✅ Capture timeline preserved through recovery

✅ Capture transport remained healthy with:

```text
frames_dropped=0
```

✅ Graceful shutdown validated after repeated native refreshes

### Quality gate

```text
pytest:
402 passed

mypy:
Success: no issues found in 103 source files

ruff:
All checks passed
```

### Current architecture milestone

The complete two-sided Windows capture foundation is now operational:

```text
system audio ─┐
              ├─ independent real-time processing
microphone ───┘
              ↓
per-source aggregation
              ↓
shared bounded concurrent transcription
              ↓
source-tagged persistence
```

Native Windows default-device recovery is now reliable with both audio sources
active.

ADR-043 is implemented and real-device validated.


## ✅ Completed milestone — AMD GPU transcription runtime

As of 2026-09-01, the AMD GPU investigation and integration are complete for
the validated Windows `gfx1031` environment.

The service now supports two transcription runtime profiles:

```text
CPU
    Faster-Whisper
    device=cpu
    compute_type=int8
    worker_count=2

AMD
    Faster-Whisper
    custom CTranslate2
    TheRock / HIP
    device=cuda
    compute_type=float16
    worker_count=1
```

Silero VAD remains CPU-backed in both cases.

Completed work includes:

- TheRock runtime feasibility investigation;
- rejection of the unstable official ROCm Windows path;
- exact CTranslate2 4.8.1 source pinning;
- HIP `gfx1031` native build;
- native shutdown-deadlock diagnosis;
- replacement of the non-OpenMP CTranslate2 fallback with Intel OpenMP;
- reproducible prerequisite validation;
- reproducible CTranslate2 source preparation;
- reproducible native configuration/build;
- native dependency inspection;
- reproducible Python wheel packaging;
- pinned fresh-runtime installation;
- real GPU smoke inference;
- exact runtime DLL hash verification;
- 20-minute sustained teardown regression;
- isolated full-application dependency preparation;
- CPU Silero + AMD Whisper hybrid-runtime validation;
- real two-source application acceptance;
- clean coordinated application shutdown;
- zero capture-frame drops during the acceptance run;
- zero transcription rejection/failure during the acceptance run;
- one normal AMD setup entry point through `scripts/amd/prepare.ps1`.

Final application-level executor result:

```text
submitted=166
completed=166
rejected=0
failed=0
queue_high_water_mark=2
```

ADR-044 records the final runtime, native-build, and fallback policy.

The AMD integration is considered complete for the currently supported target.

Further AMD GPU architectures require independent artifact and acceptance
validation.


## ✅ Completed milestone — Windows AMD gfx1031 packaged distribution

The validated AMD/TheRock development runtime is now available as a
deterministic Windows packaged distribution and installer.

Validated target:

- Windows x86_64
- AMD Radeon RX 6800M
- gfx1031
- TheRock 10.1.0a20260829
- custom HIP-enabled CTranslate2 4.8.1
- Faster-Whisper 1.2.1
- Intel OpenMP 2026.1

Completed:

- reduced AMD runtime staging
- frozen PyInstaller runtime smoke test
- deterministic `profile=amd` distribution metadata
- full `dist\amd\AudioTranscriptionService` package
- real packaged transcription acceptance
- SQLite persistence
- support-bundle diagnostics
- AMD Inno Setup installer
- installed application acceptance
- uninstall with mutable user data preserved

Independent clean-machine acceptance on a second supported AMD machine
is deferred because suitable hardware is not currently available.

This deferred validation is not considered passed and should be performed
when compatible external hardware becomes available.

## Linux platform support — native microphone foundation

Status: native microphone hardware acceptance complete.

The Linux capture implementation follows ADR-056, ADR-057, and
ADR-058.

### Completed

- Native PipeWire package with compiled CFFI bindings.
- Native client lifecycle.
- Bounded preallocated SPSC audio transport.
- Native microphone capture stream.
- Registry and default-source metadata observation.
- Synchronized initial registry and metadata discovery.
- Semantic microphone source validation.
- Invalid microphone startup rejection.
- Native Ubuntu microphone PCM capture acceptance.
- Default microphone migration in both directions.
- Physical Bluetooth microphone disconnect.
- Automatic internal microphone fallback.
- Automatic Bluetooth microphone restoration after reconnect.
- Audible verification of captured microphone audio.
- Clean native capture and client shutdown.

Native hardware acceptance confirmed that ordinary default-source
migration and physical Bluetooth device recovery can be handled by
PipeWire and WirePlumber without application-driven stream recreation.

### Current milestone — native system audio capture

Implement and validate the second native Linux capture path.

Scope:

- default audio sink observation;
- semantic sink resolution;
- native sink-monitor capture;
- shared microphone and system audio stream infrastructure;
- bounded native PCM transport;
- native system audio lifecycle tests;
- real output-device capture acceptance;
- default output-device migration;
- physical output-device disconnect and reconnect;
- simultaneous microphone and system audio capture.

### Subsequent milestones

1. Native capture health and discontinuity detection.
2. Native stream and PipeWire connection recovery.
3. Python `AudioCapture` adapter.
4. Linux platform composition.
5. Complete capture-to-persistence transcription acceptance.
6. Sustained Linux runtime validation.
7. Windows regression validation.
8. Linux distribution and packaging.

Linux application support is not considered complete until both capture
paths, recovery behavior, shared pipeline integration, and platform
quality gates have been validated.

