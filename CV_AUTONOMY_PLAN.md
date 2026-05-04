# Incremental CV Autonomy Development Plan

Build this in small vertical slices so every phase proves one thing before adding more autonomy.

The main rule:

```text
Do not let the drone move from CV commands until detection, state transitions, UART, and failsafes are already proven.
```

```mermaid
flowchart TD
    P0[Phase 0<br/>Project Skeleton] --> P1[Phase 1<br/>Camera + YOLO Test]
    P1 --> P2[Phase 2<br/>Target Selection + Error Calculation]
    P2 --> P3[Phase 3<br/>Confidence Filter + SEARCH State]
    P3 --> P4[Phase 4<br/>UART TARGET_REPORT]
    P4 --> P5[Phase 5<br/>LOCK_REQUEST Handshake]
    P5 --> P6[Phase 6<br/>LOCK State, No Motion]
    P6 --> P7[Phase 7<br/>Yaw-Only Setpoints]
    P7 --> P8[Phase 8<br/>Slow Forward Approach]
    P8 --> P9[Phase 9<br/>VERIFY State]
    P9 --> P10[Phase 10<br/>Full Loop + Replay Testing]

    F[Safety/Failsafe Layer<br/>added from Phase 4 onward] --> P4
    F --> P5
    F --> P6
    F --> P7
    F --> P8
    F --> P9
    F --> P10
```

## Phase 0 - Project Skeleton

Goal: create the program structure before writing real autonomy.

```text
cv_module/
├── main.py
├── config.py
├── camera.py
├── detector.py
├── target_selector.py
├── confidence_filter.py
├── state_machine.py
├── setpoint_generator.py
├── uart_link.py
├── messages.py
├── logger.py
└── tools/
    ├── test_camera.py
    ├── test_detector.py
    ├── test_uart.py
    └── replay_log.py
```

### Validation Checkpoint

You should be able to run:

```bash
python main.py
```

And see:

```text
CV module started
State: SEARCH
No camera/detector initialized yet
```

Success criteria:

```text
Program runs without hardware.
Config loads.
Logging works.
State enum exists.
No flight controller needed yet.
```

Do not move on until this is boring and reliable.

## Phase 1 - Camera + YOLO Sanity Test

Goal: prove the Pi can capture frames and run `yolo11n.pt`.

Use:

```text
Picamera2 or OpenCV
Ultralytics YOLO11n
No UART
No autonomy
No setpoints
```

The program should show a camera window or save frames with bounding boxes.

### Validation Checkpoint

Test with objects like:

```text
bottle
chair
backpack
sports ball
book
cup
```

Success criteria:

```text
Camera opens consistently.
YOLO runs without crashing.
Bounding boxes appear.
Confidence values are visible.
FPS is acceptable.
Frame latency feels stable.
```

Log this:

```text
timestamp
frame_id
detected class
confidence
bbox
inference time
```

At this phase, do not care about drone behavior. Only prove detection works.

## Phase 2 - Target Selection + Image Error

Goal: convert YOLO detections into one selected target.

Input:

```text
YOLO detections
```

Output:

```text
selected target
x_error
y_error
bbox_area_norm
confidence
class_id
```

Target selection rule for now:

```text
Pick the highest-confidence detection above threshold.
```

Calculate:

```text
x_error = -1.0 left, 0.0 center, +1.0 right
y_error = -1.0 up,   0.0 center, +1.0 down
```

### Validation Checkpoint

Display overlay:

```text
bounding box
center dot
image center line
x_error
confidence
selected class
```

Success criteria:

```text
Object on left gives negative x_error.
Object on right gives positive x_error.
Centered object gives x_error near 0.
bbox_area increases as object gets closer.
Only one target is selected.
```

This phase proves the math needed for control.

## Phase 3 - Confidence Filter + SEARCH State

Goal: stop reacting to single-frame detections.

Add:

```text
SEARCH state
confidence history
consecutive detected frames
consecutive lost frames
lock candidate flag
```

Example thresholds:

```text
detect_confidence = 0.60
lock_avg_confidence = 0.70
lock_confirm_frames = 10
lost_frames_limit = 15
```

State behavior:

```text
SEARCH:
    run detector
    select target
    update confidence filter
    if stable target:
        mark lock request ready
```

No UART yet.

### Validation Checkpoint

Print:

```text
CV_STATE=SEARCH
confidence=0.82
avg_confidence=0.76
detected_frames=8/10
lock_ready=false
```

Then:

```text
detected_frames=10/10
lock_ready=true
```

Success criteria:

```text
One random detection does not trigger lock_ready.
Stable object triggers lock_ready.
Moving object out of view resets detection counter.
Confidence average behaves smoothly.
```

This phase proves the CV logic is not twitchy.

## Phase 4 - UART TARGET_REPORT Only

Goal: prove Pi to RP2350 communication without control authority.

The Pi sends:

```text
CV_HEARTBEAT
TARGET_REPORT
```

Example JSON-line message:

```json
{
  "type": "TARGET_REPORT",
  "seq": 42,
  "cv_state": "SEARCH",
  "detected": true,
  "class_id": 39,
  "confidence": 0.81,
  "x_error": -0.12,
  "y_error": 0.03,
  "bbox_area": 0.18
}
```

The FC should only print/log it.

No state transitions yet.

No motion.

### Validation Checkpoint

On FC side, verify:

```text
Messages arrive at expected rate.
Sequence numbers increase.
No malformed messages.
No UART buffer overflow.
FC can detect missing heartbeat.
```

Success criteria:

```text
RP2350 receives CV_HEARTBEAT.
RP2350 receives TARGET_REPORT.
RP2350 rejects malformed packets.
RP2350 detects timeout if Pi program stops.
```

This phase proves the communication path.

## Phase 5 - LOCK_REQUEST Handshake

Goal: prove state negotiation without movement.

The CV module sends:

```text
LOCK_REQUEST
```

Only after the confidence filter says the target is stable.

The FC responds:

```text
LOCK_ACCEPTED
```

or:

```text
LOCK_REJECTED
```

The CV only enters `LOCK` after FC acceptance.

### Validation Checkpoint

Test both paths.

Accepted case:

```text
CV: SEARCH
CV detects stable object
CV -> FC: LOCK_REQUEST
FC -> CV: LOCK_ACCEPTED
CV: LOCK
FC: LOCK
```

Rejected case:

Force FC to reject:

```text
autonomy_allowed = false
```

Expected result:

```text
CV sends LOCK_REQUEST
FC sends LOCK_REJECTED
CV remains SEARCH
FC remains MISSION
```

Success criteria:

```text
CV never enters LOCK without FC acceptance.
FC can reject lock.
CV handles rejection cleanly.
Repeated requests are rate-limited.
No movement commands exist yet.
```

This phase proves authority is correct.

## Phase 6 - LOCK State, Still No Motion

Goal: prove LOCK tracking before commanding motion.

In this phase:

```text
CV enters LOCK.
CV tracks the object.
CV sends CV_SETPOINT messages.
FC receives them.
FC does not apply them to control yet.
```

The setpoint is dry-run only.

Example:

```json
{
  "type": "CV_SETPOINT",
  "seq": 120,
  "cv_state": "LOCK",
  "confidence": 0.79,
  "x_error": -0.18,
  "vx_body": 0.0,
  "yaw_rate": -3.2,
  "dry_run": true
}
```

FC should log:

```text
Received CV_SETPOINT, ignored because dry_run=true
```

### Validation Checkpoint

Move object left/right in camera view.

Success criteria:

```text
yaw_rate sign changes correctly.
yaw_rate magnitude increases with x_error.
vx_body stays zero.
Target lost causes CV to exit LOCK or notify FC.
FC detects stale setpoints.
```

This phase proves guidance logic without risk.

## Phase 7 - Yaw-Only Control

Goal: allow the FC to use only CV-generated yaw rate.

Still no forward movement.

CV sends:

```text
vx_body = 0
yaw_rate = K_yaw * x_error
```

FC clamps:

```text
max_yaw_rate = safe limit
```

The drone or test rig should only rotate to center the object.

### Validation Checkpoint

Do this in the safest setup possible:

```text
props off first
bench test command outputs
then tethered / controlled test if appropriate
```

Expected behavior:

```text
object left -> yaw left
object right -> yaw right
object centered -> yaw_rate near zero
object lost -> yaw_rate zero or FC exits LOCK
```

Success criteria:

```text
No forward motion.
Yaw direction is correct.
Yaw command is smooth enough.
FC clamps excessive yaw commands.
UART timeout stops yaw command.
Target lost stops yaw command.
```

This is the first real closed-loop CV behavior.

## Phase 8 - Slow Forward Approach

Goal: add forward motion only when the target is centered.

Rule:

```text
if abs(x_error) < center_deadband
and confidence_avg > threshold
and target is stable:
    vx_body = slow_forward_speed
else:
    vx_body = 0
```

Example values:

```text
center_deadband = 0.15
slow_forward_speed = 0.2 to 0.4 m/s
max_yaw_rate = 10 to 20 deg/s
```

FC still owns safety.

The FC should override forward motion if:

```text
TOF distance too close
target stale
confidence drops
altitude unsafe
manual override
UART timeout
```

### Validation Checkpoint

Expected behavior:

```text
Target off-center:
    drone yaws only

Target centered:
    drone moves forward slowly

Target lost:
    drone stops forward motion

TOF too close:
    FC blocks forward motion
```

Success criteria:

```text
Forward motion only occurs when centered.
FC can force vx_body = 0.
TOF prevents collision.
CV losing target exits approach.
Setpoints remain bounded.
```

This phase proves the `LOCK` state.

## Phase 9 - VERIFY State

Goal: add the final verify behavior without making it too complicated.

Transition:

```text
FC LOCK -> FC VERIFY
CV LOCK -> CV VERIFY
```

Triggered by FC when:

```text
TOF distance within verify range
target centered
confidence stable
vehicle motion stable
```

In `VERIFY`:

```text
FC controls movement pattern.
CV logs object confidence and stability.
```

Start with a simple verify sequence:

```text
hold 2 seconds
yaw left slightly
return center
yaw right slightly
return center
finish
```

CV records:

```text
avg_confidence
min_confidence
detection_rate
centered_rate
class_consistency
lost_frame_count
```

### Validation Checkpoint

Success criteria:

```text
FC can command ENTER_VERIFY.
CV enters VERIFY only when commanded.
CV sends VERIFY_STATUS during sequence.
CV sends VERIFY_REPORT at end.
FC returns to MISSION.
CV returns to SEARCH.
```

At this point the full conceptual loop exists.

## Phase 10 - Full Loop + Replay Testing

Goal: make the whole thing repeatable and debuggable.

You should be able to run:

```text
MISSION/SEARCH
-> LOCK_REQUEST
-> LOCK/LOCK
-> VERIFY/VERIFY
-> MISSION/SEARCH
```

Add replay tools:

```text
record camera/video + UART logs
replay detections without live camera
replay FC messages into CV module
plot confidence and setpoints
```

### Validation Checkpoint

Run multiple trials and verify:

```text
State transitions happen in the correct order.
No state gets stuck forever.
Timeouts work.
Bad detections do not trigger lock.
Target loss exits lock.
Verify completes and resets state.
Logs are enough to debug failures.
```

Success criteria:

```text
The autonomy loop works repeatedly.
Every transition has a logged reason.
Every FC command has an ACK or response.
Every CV request has a timeout path.
Every setpoint is bounded.
```

## Suggested Milestone Order

### Milestone A - Vision Only

Includes:

```text
Phase 0
Phase 1
Phase 2
Phase 3
```

Deliverable:

```text
Pi can detect objects, select a target, compute errors, and decide lock_ready.
```

No FC needed.

### Milestone B - Communication Only

Includes:

```text
Phase 4
Phase 5
Phase 6
```

Deliverable:

```text
Pi and RP2350 can exchange target reports, lock requests, lock accepts/rejects, and dry-run setpoints.
```

No motion.

### Milestone C - Controlled Lock

Includes:

```text
Phase 7
Phase 8
```

Deliverable:

```text
Drone can yaw-center the object and slowly approach only when centered.
```

This is the first motion milestone.

### Milestone D - Verification Loop

Includes:

```text
Phase 9
Phase 10
```

Deliverable:

```text
Drone can approach, verify, report, and return to mission/search.
```

## Testing Matrix

| Test | Expected Result |
| --- | --- |
| Object appears briefly | No lock request |
| Object stable for enough frames | CV sends `LOCK_REQUEST` |
| FC rejects lock | CV stays in `SEARCH` |
| FC accepts lock | CV enters `LOCK` |
| Object moves left | CV sends yaw-left correction |
| Object moves right | CV sends yaw-right correction |
| Object centered | CV allows slow forward motion |
| Object disappears | CV sends `TARGET_LOST`; FC exits lock |
| UART disconnected | FC exits autonomy / enters hold |
| TOF detects close obstacle | FC blocks forward motion |
| Verify finishes | FC returns to `MISSION`, CV returns to `SEARCH` |

## Safety Gates to Add Early

Add these from Phase 4 onward:

```text
CV heartbeat timeout
FC heartbeat timeout
message sequence number check
stale target timeout
maximum setpoint limits
lock request rate limit
state transition timeout
explicit ABORT_LOCK message
manual override behavior
```

The most important ones:

```text
If CV messages stop:
    FC exits LOCK and ignores old setpoints.

If target is lost:
    CV stops sending approach setpoints.

If FC rejects autonomy:
    CV remains SEARCH.

If TOF says too close:
    FC blocks forward motion.
```

## Practical First Sprint

Your first sprint should be only this:

```text
1. Install YOLO11n.
2. Open camera.
3. Draw detections.
4. Select highest-confidence object.
5. Compute x_error.
6. Print SEARCH state info.
7. Log confidence and bbox data.
```

Do not touch FC integration yet.

Your first success output should look like:

```text
state=SEARCH class=bottle conf=0.82 x_error=-0.14 bbox_area=0.18 lock_ready=false
state=SEARCH class=bottle conf=0.84 x_error=-0.09 bbox_area=0.19 lock_ready=true
```

Once that works, UART becomes straightforward.
