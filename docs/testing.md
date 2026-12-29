## First rule
I don't want tests to just verify behavior - I want them to describe the component.

## Test structure
```
tests/
├── integration/
    └── core/
        └── config/
            └── test_default_configuration.py
└── unit/
    └── core/
        ├── test_logging.py
        └── config/
            ├── builders.py
            ├── helpers.py
            ├── test_loader.py
            └── test_models.py
```

## Test philosophy
- Loads a valid configuration
- Raises `ConfigurationFileNotFoundError`
- Raises `ConfigurationParsingError`
- Raises `ConfigurationValidationError`
- Resolves relative paths
- Leaves absolute paths unchanged

## Test naming
Use this format consistently:
```
def test_load_returns_settings_for_valid_configuration() -> None:
```

## Testing pattern
```
# Arrange

# Act

# Assert
```
One blank line between Arrange, Act and Assert

## What a unit test does
A unit test should verify one component's responsibility. Avoid re-testing behavior already covered by another test suite.
For example:
- `test_loader.py` verifies loading, parsing, validation, and path resolution.
- `test_models.py` verifies field constraints and model behavior.

That separation keeps the tests fast, focused, and easier to maintain.

## Coverage philosophy

One thing I don't want.

I don't want:
- 100% line coverage.

I want:
- 100% confidence.

Those are different.
One boundary-value test is worth more than five trivial "happy path" tests.

## Testing philosophy
- Test behavior, not implementation.
- Prefer boundary values over arbitrary invalid values.
- Use builders to construct valid objects.
- Use parameterized tests when the behavior is identical.
- Every ADR that affects runtime behavior should have at least one test protecting it.
I genuinely think this last point is one of the strongest ideas we've developed during this project. If an architectural decision is important enough to deserve an ADR, it's usually important enough to deserve a test that will alert us if someone accidentally breaks it in the future.

## Test Structure

Within a test file, organize tests by the production type they verify (e.g., one section per model), and within each section group them as:
- Happy path
- Boundary validation
- Invalid input
- Special behavior (immutability, computed properties, etc.)

That's exactly the structure we're using here, and I think it will scale beautifully as the project grows.

## Pydantic validation failures
When testing Pydantic validation failures, prefer model_validate() with dictionaries over constructing models with statically invalid arguments.
This has several benefits:
- Keeps MyPy completely green.
- Mirrors production usage (configuration is parsed from dictionaries).
- Avoids fighting the type checker.
- Makes tests more expressive for invalid input scenarios.

## audio testing strategy
```
AudioCapture
    ├── contract/unit tests
    └── Windows integration tests

AudioNormalizer
    └── deterministic unit tests

SileroVADAdapter
    ├── adapter contract tests
    └── model integration tests where practical

SpeechSegmentAssembler
    └── deterministic state-machine tests

Storage testing
├── TranscriptRecorder
│   └── deterministic unit tests with repository fake/mock
│
└── SQLiteTranscriptRepository
    └── real SQLite tests using :memory:
```

And specifically test:
- 200 ms pre-roll
- 200 ms post-roll
- speech resuming during post-roll
- ~3 s target
- 5 s hard split
- 10/15 s experimental configurations
- no overlap
- frame ownership
- capture interruption
- shutdown discard
- maximum-duration invariant
- SQLite repository tests use real SQLite;
- `:memory:` is used to avoid filesystem dependency;
- schema initialization is tested;
- insertion/persistence is tested;
- nullable confidence is tested;
- append-only behavior is tested;
- commit behavior is tested;
- database failures propagate;
- composition tests verify database construction/wiring;
- lifecycle tests verify the database connection is closed during application shutdown.

### Unit tests
No Windows audio hardware required.

Use a deterministic fake implementation that generates known frames.

Test:
- frame ordering
- timestamps
- lifecycle
- cancellation
- bounded queue
- overflow behavior
- frame drops
- consumer behavior

### Integration tests
Run on Windows where appropriate.

Test the actual PyAudioWPatch adapter:

- device discovery
- loopback opening
- actual frame acquisition
- format reporting
- startup/shutdown
- potentially device recovery

This keeps CI/test architecture clean.


## Transcription execution testing

The transcription execution boundary must be tested independently from the
real-time audio processing components.

### Required behavior

Tests must verify:

- speech segments are accepted without waiting for transcription completion;
- transcription work is processed by the configured worker;
- the synchronous `Transcriber` contract remains unchanged;
- transcription results are delivered through the existing result handler;
- submitted segments are processed in chronological order;
- transcription failures are observable and follow the configured failure
  semantics;
- shutdown handles queued transcription work deterministically;
- an in-progress transcription does not cause the audio-processing loop to
  stop consuming capture frames;
- the transcription queue is bounded.

### Throughput/backpressure tests

Tests should distinguish the two buffering boundaries:

```text
AudioCapture
    ↓
capture transport
    ↓
real-time audio processing
    ↓
transcription queue
    ↓
transcription worker

Capture queue capacity must not be used as the mechanism for absorbing normal
transcription inference latency.

The transcription queue's capacity and overflow behavior must be tested
independently.
```

**Real ML integration**
Real Faster-Whisper integration tests continue to validate the transcriber
implementation itself.

End-to-end runtime tests additionally verify that real transcription does not
cause capture-frame loss under the expected workload.

The last point is particularly important because we now have a real regression criterion:
```py
frames_dropped = 0
```
for the controlled workload.


### Windows default-output recovery

Default-output recovery is tested at multiple boundaries.

Unit tests verify:

- Windows audio-device monitor lifecycle;
- filtering for the relevant default render endpoint change;
- delivery of the endpoint-change notification;
- capture recovery when the default output changes;
- PyAudio reinitialization and fresh device discovery;
- recovery coalescing when multiple recovery signals occur;
- downstream discontinuity signaling;
- continued retry when no usable default loopback is immediately available.

Real-hardware validation verifies behavior that cannot be represented reliably
through mocks alone.

The recovery path has been validated by switching the Windows default output
in both directions between speakers and Bluetooth headphones with different
native sample rates.

The expected result is:

- the application remains running;
- the new default WASAPI loopback endpoint is selected;
- capture resumes;
- processing state is reset at the discontinuity;
- transcription and persistence continue;
- shutdown remains clean.

The test does not require zero audio loss during the Windows device transition.

Windows may take several seconds to remove, discover, activate, and select
audio endpoints. Audio unavailable during that operating-system transition is
outside the capture recovery guarantee.

The important invariant is that once Windows exposes a usable default output
endpoint, the application recovers automatically without restart.


## Realistic runtime and performance validation

Unit and integration tests protect deterministic behavior, but they do not
establish whether the complete local transcription service can keep up with a
real conversation on target hardware.

Performance and backpressure decisions must therefore include controlled
real-runtime validation.

### Long-running conversation test

For transcription-throughput investigations, run a realistic two-sided
conversation for at least 10–30 minutes.

The test should exercise:

```text
system audio
+
microphone
+
independent source pipelines
+
shared transcription executor
+
Faster-Whisper
+
SQLite persistence
```

The test is considered diagnostic rather than a deterministic automated test.

Record the following runtime configuration:

```text
Whisper model
Whisper device
compute type
transcription queue capacity
segmentation target duration
segmentation maximum duration
VAD configuration
machine/hardware used
```

At shutdown, preserve the final statistics from:

```text
SpeechPipeline(source=system_audio)
SpeechPipeline(source=microphone)
TranscriptionExecutor
```

The pipeline summaries should provide:

```text
captured_frames
processing_frames
segments_emitted
segments_rejected
short_segments
avg_segment_duration
max_segment_duration
```

The executor summary should provide:

```text
submitted
completed
rejected
failed
queue_high_water_mark
avg_queue_wait
max_queue_wait
avg_transcription_duration
max_transcription_duration
```

### What the test is intended to answer

The test should provide enough evidence to determine:

1. whether either capture path drops frames;
2. how many speech segments each source produces;
3. how frequently segments shorter than one second are produced;
4. whether either source disproportionately contributes to executor load;
5. whether the executor reaches queue capacity;
6. whether accepted work spends significant time waiting;
7. whether transcription duration is stable or varies under machine load;
8. how many segments are rejected;
9. whether graceful shutdown drains all accepted work.

### Throughput comparisons

When comparing performance strategies, change one major variable at a time.

Examples:

```text
baseline single worker
vs.
segment aggregation

baseline single worker
vs.
two workers

aggregation only
vs.
aggregation + multiple workers
```

Use the same or comparable conversation/audio workload where practical.

Do not select a throughput strategy solely because one synthetic benchmark is
faster.

The service runs on user hardware alongside other applications, so stability,
resource usage, rejection rate, and queue latency are all relevant.

### Success criteria

There is currently no fixed universal performance threshold.

The immediate goal is to collect enough evidence to choose between:

```text
segment aggregation
additional worker capacity
combination of both
```

without compromising the existing guarantees:

- real-time capture must remain non-blocking;
- queues remain bounded;
- sustained overload must not crash the service;
- capture and transcription pressure remain independently observable.


## Coordinated Windows PortAudio refresh

Default-device recovery requires both deterministic unit tests and real
hardware validation.

Unit tests must not attempt to reproduce Windows or PortAudio itself.

They verify application-owned lifecycle semantics using fakes and controlled
async scheduling.

### Coordinator behavior

Tests cover:

- all registered capture participants are disposed before any participant is
  recreated;
- the notification-settle period begins only after all participants are
  disposed;
- duplicate and concurrent notifications are coalesced;
- shared refresh generation advances immediately when a device-change signal
  arrives;
- notifications arriving while a refresh caller is already awaiting the
  coordinator extend the same logical refresh;
- a later `request_refresh()` is a no-op when that generation was already
  completed;
- expected `LookupError`/`OSError` from one participant restoration does not
  prevent restoration attempts for other participants;
- unexpected restoration failures remain visible;
- teardown attempts all participants before reporting teardown failure.

### Capture behavior

Capture tests cover:

- matching default-device notifications request process-wide refresh;
- ordinary inactive-stream failure remains source-local;
- coordinated preparation disposes the capture's native PortAudio session;
- source-local native reopening is suspended while coordinated refresh is
  active;
- coordinated restoration opens a fresh source-owned session;
- failure during coordinated restoration re-enables source-local recovery;
- startup device-discovery `LookupError` and `OSError` enter recovery instead
  of terminating the service;
- recovery backoff is interruptible by a default-device notification;
- microphone discovery uses WASAPI `defaultInputDevice`;
- an input device with no input channels is rejected;
- the generic PortAudio default-input lookup is not used for microphone
  selection.

### Composition behavior

Composition tests prove:

- one `PortAudioRefreshCoordinator` is created for the conversation;
- the same coordinator is injected into both captures;
- both captures are registered as refresh participants;
- each capture retains its own device-provider policy and native session.

### Real-device validation matrix

The automated suite cannot establish whether Windows and PortAudio actually
refresh native enumeration correctly.

ADR-043 therefore requires manual real-device validation on Windows.

Validated scenarios:

| Scenario | Expected result |
| --- | --- |
| Headphones → Speakers in Windows Settings | system capture follows Speakers |
| Speakers → Headphones in Windows Settings | system capture follows Headphones |
| Headset → Microphone Array in Settings | microphone follows Microphone Array |
| Microphone Array → Headset in Settings | microphone follows Headset |
| Physical headset disconnect | current Windows defaults are rediscovered |
| Physical headset reconnect | current Windows defaults are rediscovered |
| Start with no usable microphone | application remains alive |
| Enable microphone after startup | microphone joins running conversation |
| Notification burst | one coordinated refresh |
| Application shutdown after refresh | clean shutdown |

Validation must inspect:

- selected device name;
- native channel count;
- native sample rate;
- refresh generation behavior;
- source discontinuity delivery;
- continued shared conversation timestamps;
- `frames_dropped`;
- clean shutdown.

The latest ADR-043 validation completed with:

```text
402 passed
2 existing PyTorch/Python 3.14 deprecation warnings

mypy:
Success: no issues found in 103 source files

ruff:
All checks passed
```

The two warnings originate from `torch.jit.load` under Python 3.14 and are not
related to audio-device recovery.


## AMD / TheRock transcription validation

AMD support has multiple validation levels.

They intentionally test different failure boundaries.

### Normal preparation acceptance

The normal entry point is:

```powershell
.\scripts\amd\prepare.ps1
```

This validates:

- pinned build prerequisites;
- exact CTranslate2 source revision;
- HIP + Intel OpenMP native configuration;
- native DLL dependencies;
- custom wheel packaging;
- fresh TheRock runtime installation;
- exact script-produced CTranslate2 DLL loading;
- GPU discovery;
- `float16` support;
- real Faster-Whisper inference;
- model destruction;
- child-process exit;
- application dependency compatibility;
- CPU-only PyTorch/Silero behavior;
- preservation of the custom CTranslate2 runtime after application dependency
  installation.

Developers should not manually run every stage script for ordinary setup.

Individual scripts remain directly executable for stage-specific diagnosis.

### Sustained teardown regression

The long-running native lifecycle test is:

```powershell
.\scripts\amd\test_long_runtime.ps1
```

or as part of complete preparation:

```powershell
.\scripts\amd\prepare.ps1 `
    -RunLongValidation
```

The validated 20-minute run produced:

```text
transcriptions=1039
duration_seconds=1200.3
average_inference_seconds=1.155
maximum_inference_seconds=1.633
model_destruction_seconds=0.044
exit_code=0
```

This test exists specifically because the original CTranslate2
`OPENMP_RUNTIME=NONE` build could pass short inference tests and still deadlock
during sustained-use teardown.

A short smoke test is therefore not considered sufficient evidence for native
shutdown correctness.

### Real application AMD acceptance

The final acceptance test must use the complete application:

```text
system_audio
+
microphone
+
CPU Silero
+
per-source aggregation
+
shared executor
+
AMD Faster-Whisper
+
SQLite persistence
```

The validated application run produced:

```text
system_audio frames_dropped=0
system_audio segments_rejected=0

microphone frames_dropped=0
microphone segments_rejected=0

worker_count=1
submitted=166
completed=166
rejected=0
failed=0
queue_high_water_mark=2
avg_queue_wait=0.191
```

Graceful shutdown completed after draining and persisting the final accepted
transcription.

The Python process then returned normally.

This real application test is the final acceptance boundary for the current
AMD integration.


## Windows packaged distribution metadata acceptance

Distribution metadata requires both unit coverage and packaged-artifact
acceptance.

Unit tests cover:

```text
metadata parsing and validation
development metadata creation
support-info integration
generation from build inputs
NVIDIA toolchain/runtime mismatch detection
Windows entry-point composition
```

### Packaged CPU acceptance verifies:

```text
CPU metadata is generated
profile = cpu
runtime.kind = default
manifest is bundled unchanged
real packaged controller creates a support bundle
system-info.json reports distribution.available = true
```

### Packaged NVIDIA acceptance additionally verifies:

```text
profile = nvidia
runtime.kind = nvidia
cuBLAS/cuDNN/NVRTC versions match pinned build inputs
existing twelve-DLL runtime contract remains intact
real packaged controller creates a support bundle without starting transcription
```

### AMD packaged distribution acceptance

Validated on AMD Radeon RX 6800M / gfx1031:

- isolated staged TheRock runtime
- frozen runtime smoke executable
- full packaged controller/runtime process
- system-audio and microphone capture
- Faster-Whisper GPU inference
- SQLite persistence
- clean Stop
- deterministic distribution metadata
- runtime hardware/transcription diagnostics
- installed application execution
- uninstall preserving mutable data

Independent clean-machine validation on a second compatible AMD system
is deferred due to hardware availability.

Do not describe that deferred test as passed.

A configuration/distribution mismatch is a valid acceptance case because
artifact identity and mutable runtime configuration are intentionally
independent.


## Runtime Hardware and Transcription Diagnostics

ADR-053 diagnostics are tested at multiple boundaries.

### Hardware observer tests

Tests cover:

```text
zero adapters
single adapter
multiple adapters
deterministic adapter ordering
driver and PNP identifiers
PowerShell/CIM command failure
timeout
malformed JSON
diagnostic-only failure behavior
```

The Windows graphics observer must never make application startup depend on successful hardware diagnostics.

### CTranslate2 observer tests

Tests cover:

```text
CPU capability observation
accelerator capability observation
CUDA device count
supported compute types
deterministic compute-type ordering
import/query failure degradation
explicit handling of device=auto without guessing
serialization
```

The observer is tested behind an injected CTranslate2 API boundary so unit tests do not require real GPU initialization.

### Controller/runtime IPC tests

Tests verify that:

```text
hardware diagnostic events
```

and:

```text
transcription-runtime diagnostic events
```

cross the existing spawned-process status queue.

Diagnostic events update diagnostic state only and do not independently change runtime lifecycle state.

A fresh Start clears the previous runtime's observations.

Normal Stop retains the latest observations so they remain available for post-run support-bundle creation.

### Support-bundle tests

Tests verify serialization of:

```text
distribution
configuration
hardware
transcription_runtime
packages
```

and preserve the distinction between:

```text
NotObserved
```

and:

```text
actual observation failure
```

The support collector receives runtime diagnostics through dependency injection rather than depending directly on `RuntimeProcessHost`.

### Real AMD/TheRock acceptance

Windows runtime acceptance was completed using:

```text
AMD Radeon RX 6800M
driver 32.0.21045.5002

AMD Radeon(TM) Graphics
driver 31.0.21925.1001
```

with:

```text
runtime = therock
device = cuda
compute_type = float16
```

CTranslate2 reported:

```text
cuda_device_count = 1
```

with:

```text
bfloat16
float16
float32
int8
int8_bfloat16
int8_float16
int8_float32
```

supported.

The acceptance sequence:

```text
Start
    ↓
Running
    ↓
Stop
    ↓
Stopped
    ↓
Start
    ↓
Running
    ↓
Stop
    ↓
Stopped
```

successfully reproduced both hardware and transcription-runtime diagnostics across two fresh spawned runtime processes.

A real support bundle created after Stop preserved both observations in `system-info.json`.

The development metadata hardening from ADR-052 was validated in the same TheRock environment:

```text
distribution.available = true
distribution.profile = development
application_version = 0.1.0
```

without requiring `audio-transcription-service` to be installed as Python package metadata.

### Quality gate at milestone close

```text
pytest:
624 passed

mypy:
clean

ruff format:
clean

ruff check:
clean
```

The two existing Python 3.14 `torch.jit.load` deprecation warnings remain known and unrelated.

### Whisper model provisioning

Provisioning tests cover:

- `NOT_INSTALLED → DOWNLOADING`;
- duplicate provisioning suppression;
- successful `DOWNLOADING → READY`;
- failed `DOWNLOADING → FAILED`;
- retry after failure;
- READY short-circuiting;
- persisted readiness through `.ready`;
- local model validation;
- deterministic installer-model staging.

Manual Windows acceptance additionally verifies:

- runtime startup without network access;
- missing-model startup rejection;
- controller Install Model and Retry flows;
- controller restart with a persisted READY model;
- CPU, NVIDIA, and AMD fresh-install default-model seeding;
- reinstall preservation of existing model data;
- uninstall preservation of application-owned model data.

### Controller/runtime persistent logging acceptance

ADR-055 logging ownership is covered by automated tests for:

- deterministic controller-log path derivation;
- distinct controller and runtime log ownership;
- preservation of configured level and rotation settings;
- persistent logging when packaged execution has no stderr stream;
- repeat logging configuration without duplicate handlers;
- controller logging before controller-owned hosts are constructed;
- runtime and controller log-family collection;
- rotated log collection;
- duplicate-path suppression;
- configuration-load fallback behavior.

Packaged AMD acceptance was completed on Windows using the production
windowed controller.

#### Controller-only acceptance

The controller was started without starting the transcription runtime.

The configured `tiny` Whisper model was provisioned through the controller.

The resulting files were:

```text
logs/audio-transcription-service.controller.log
    present and non-empty

logs/audio-transcription-service.log
    absent
```

The controller log contained:

```text
controller logging initialized
Whisper model provisioning started
Whisper model provisioning completed
```

A support bundle created before runtime startup contained the controller log
and did not contain a runtime log.

#### Controller + runtime acceptance

The transcription runtime was then started successfully and stopped through
the controller.

After runtime execution, both files existed:

```text
logs/audio-transcription-service.controller.log
logs/audio-transcription-service.log
```

A subsequent support bundle contained both process-owned logs.

This validates the intended ownership model:

```text
controller process
    → controller log

runtime child process
    → runtime log

support bundle
    → all available process-owned log families
```

#### Milestone quality gate

After ADR-054 provisioning and ADR-055 logging work:

```text
ruff format:
clean

ruff check:
clean

mypy:
clean across 178 source files

pytest:
686 passed
```

Two existing `torch.jit.load` deprecation warnings under Python 3.14 remain
known and unrelated to this milestone.


## Native Linux PipeWire microphone acceptance

The native microphone implementation requires both deterministic automated
tests and real-device acceptance on native Linux.

WSL validation does not replace native hardware acceptance.

### Validated environment

- Ubuntu 26.04.1 LTS, native Live USB
- PipeWire 1.6.2
- WirePlumber 1.6.2
- Python 3.14
- Internal ALSA microphone (Realtek ALC294)
- Razer Barracuda X Bluetooth microphone

The native CFFI extension was built successfully against the installed
PipeWire development headers.

The compiled extension reported matching header and runtime library
versions.

### Automated validation

The focused Linux native audio test suite completed successfully:

```text
20 passed
```

Coverage includes:

- native client lifecycle;
- bounded native transport;
- native microphone capture lifecycle;
- Python native-client wrapper;
- default-source lookup before client startup;
- invalid argument handling.

### Default-source eligibility

The microphone capture implementation resolves the effective default
source through PipeWire registry and metadata observation.

A default source must resolve to an eligible `Audio/Source` node.

Validated scenarios:

| Environment | Default source | Result |
| --- | --- | --- |
| WSL without a microphone | `auto_null` | Capture startup rejected with `ENODEV` |
| Native Ubuntu | Internal ALSA microphone | Source resolved immediately after client startup |
| Native Ubuntu | Bluetooth microphone | Source resolved and capture started |

The native positive-path result confirms that registry observation,
metadata parsing, semantic source resolution, and initial synchronization
work together.

### Stable microphone PCM capture

A ten-second native capture experiment validated:

- negotiated PCM format;
- actual microphone speech;
- monotonically increasing timestamps;
- payload size consistency;
- bounded transport integrity;
- clean resource shutdown.

Measured results:

```text
sample_rate=48000
channels=1
sample_type=S16LE

process_callbacks=466
written_records=466
read_records=466
dropped_records=0

total_frames=477184
total_bytes=954368
audio_duration_seconds=9.941

timestamp_errors=0
size_errors=0
invalid_buffers=0
oversized_buffers=0
remaining_queue_depth=0
```

The captured PCM was exported to WAV and verified through audible
playback.

The native callback delivered 1024 frames per record, corresponding
to approximately 21.333 ms at 48000 Hz.

Native capture must therefore not assume a fixed 20 ms buffer duration.

### Default microphone migration

The existing capture stream was validated while changing the effective
default microphone:

```text
internal microphone
    -> Bluetooth microphone
    -> internal microphone
```

The experiment retained one native client and one application-created
capture stream.

PipeWire graph inspection confirmed that the same stream node was
relinked to the appropriate microphone in each stage.

Captured WAV playback independently confirmed the active microphone.

Measured results:

```text
measurement_duration_seconds=60
source_changes=2
format_changes=0

process_callbacks=2805
written_records=2805
read_records=2805
dropped_records=0

total_frames=2872320
audio_duration_seconds=59.840

timestamp_errors=0
size_errors=0
invalid_buffers=0
oversized_buffers=0

max_excess_timestamp_gap_ms=81.418
max_delivery_interval_ms=103.554
```

No application-driven stream recreation was required.

### Physical microphone disconnect and reconnect

The Bluetooth microphone was physically disconnected while capture
was active, then reconnected.

Validated routing:

```text
Bluetooth microphone
    -> physical disconnect
    -> automatic internal microphone fallback
    -> Bluetooth reconnect
    -> automatic Bluetooth microphone restoration
```

WirePlumber retained the configured Bluetooth preference while
temporarily selecting the available internal microphone.

The native observer detected both effective default-source changes.

The Bluetooth source received a different numerical node ID after
reconnection while retaining its semantic node name.

The existing capture stream recovered without application-driven
recreation.

Measured results:

```text
measurement_duration_seconds=60
source_changes=2
format_changes=0

process_callbacks=2717
written_records=2717
read_records=2717
dropped_records=0

total_frames=2782208
audio_duration_seconds=57.963

timestamp_errors=0
size_errors=0
invalid_buffers=0
oversized_buffers=0

max_excess_timestamp_gap_ms=2080.239
max_delivery_interval_ms=2100.878
```

The observed stream state during physical disconnection was:

```text
STREAMING -> PAUSED -> STREAMING
```

The capture stream recovered automatically after approximately two
seconds of interruption.

PipeWire graph inspection and audible WAV playback confirmed successful
fallback and restoration.

### Acceptance conclusions

The validated environment demonstrates that:

- semantic default-source targeting permits ordinary WirePlumber
  default-device migration;
- physical device removal does not necessarily require application-driven
  stream recreation;
- temporary `PAUSED` state does not necessarily indicate permanent failure;
- numerical PipeWire node IDs must not be treated as persistent identities;
- PipeWire can preserve the negotiated application PCM format across
  hardware changes;
- transport overflow and native audio interruption are distinct failure
  conditions;
- stream-state observation alone is insufficient to detect all audio
  discontinuities.

The measured timing gaps are acceptance observations, not production
recovery thresholds.

The acceptance scripts sampled stream state periodically and may not
have observed every short-lived state transition.

### Remaining Linux acceptance

The microphone hardware acceptance milestone does not establish
complete Linux recovery or application-level correctness.

Remaining validation includes:

- disappearance of all eligible microphone sources;
- invalid fallback-source handling during active capture;
- PipeWire server and core connection failure;
- native system audio capture;
- output-device migration and physical output-device removal;
- simultaneous microphone and system audio capture;
- discontinuity notification ordering;
- Python `AudioCapture` integration;
- complete transcription pipeline acceptance;
- sustained runtime stability;
- Windows regression validation.
