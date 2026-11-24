# Gesture accuracy upgrade: steadier landmarks, a palm fit, 3D pinch, an optional GPU model (planned)

Status: **steps 1-3 built and tuned on the owner's recorded hand, 2026-11-24 (D164)**: camera input (MJPG; 720p measured at double the CPU, so 640x480 stays), palm centre,
re-tuned glide (the Kalman filter was tried and removed), 3-D pinch, no clicks from a hand leaving the picture. Step 4
(GPU model) is not recommended now: the real jitter is mostly the hand itself. Results in
[gesture.md](../subsystems/gesture.md) and [updates/v1/gesture-accuracy.md](../../updates/v1/gesture-accuracy.md).
Originally: **planned** (owner's request 2026-11-22), to be built **before v1.28** (phone and LAN access). Not
numbered, so the later steps keep their numbers (like the hearing upgrade). Builds on the glide (D154,
[gesture.md](../subsystems/gesture.md)).

## Why
After the glide (D154) the pointer's wobble comes mostly from the landmarks themselves: MediaPipe's per-frame
noise. The owner asked whether a GPU, an AI model or "some matrix solution" can make gestures more accurate, faster
and more reliable.

Measured on this laptop (2026-11-22):
- GPU: NVIDIA RTX 4060 Laptop (8 GB) + AMD Radeon 780M (built in); CPU Ryzen 9 8945HS, 16 threads.
- The webcam gives **30 frames a second at every size** (1280x720 at 30 only in MJPG): the camera is the speed limit.
- MediaPipe (pip build, 0.10.35) runs on the **CPU in ~9-10 ms a frame**; the pip build has **no GPU delegate on
  Linux** (its own probe says "HandLandmarker CPU").
- So a GPU would make landmarks **more precise**, not the pointer faster.

## What to build, in this order (stop when it is good enough)
1. **Better camera input (settings only, no new dependency).**
   - 1280x720 in MJPG instead of 640x480: about twice the pixels on the hand, steadier landmarks. Check CPU and
     that the capture stays at 30 fps.
   - A fixed, short exposure (v4l2 controls, set when gestures start, restored when they stop): no motion blur in
     dim light, where the auto exposure lengthens.
   - MediaPipe's full model (`model_complexity = 1`): more accurate landmarks for ~+5 ms (still far inside 33 ms).
2. **A least-squares palm fit + a Kalman filter (matrix maths, CPU, microseconds).**
   - Replace the 3-point palm anchor with a fit of the hand's palm shape (wrist, the four knuckles, thumb base …,
     ~9 points) to each frame as one rigid move (shift, turn, scale), solved by least squares (SVD / Procrustes);
     the pointer follows the fitted reference point. Independent noise on the points averages out: expect ~2-3x
     less than today's anchor.
   - A Kalman filter (state: position and velocity; noise set from a 2 s still-hand calibration) in front of or
     instead of the One Euro stage: less noise in means less smoothing needed, so less lag.
3. **3D pinch for reliable clicks.** Use MediaPipe's world (3D) landmarks for the thumb-to-finger distances, so a
   hand turned sideways doesn't make or miss clicks.
4. **Optional GPU hand model (only if 1-3 are not enough).** A more accurate hand-pose model (MediaPipe's landmark
   model exported to ONNX, or RTMPose-hand) through ONNX Runtime with CUDA on the RTX 4060, ~2-3 ms a frame.
   Costs: a large new dependency (onnxruntime-gpu + CUDA, several hundred MB, an optional extra like `gesture`),
   battery (the NVIDIA GPU stays awake: off on battery, on when plugged in), and keeping it working on Python 3.13
   and 3.14. Needs the owner's OK before installing.
5. **Later, a small learned gesture model.** A tiny network trained on the owner's own recorded hand sessions for
   pinch / scroll / pause instead of fixed thresholds. Needs recorded, labelled data: a project of its own.

## How it is measured
- `usertests/gesture_bench.py` gets a "landmark noise" input: the real noise recorded from the owner's camera (a
  2 s still hand, a slow pan) with `usertests/gesture.py --live --record`, so tuning uses real data, not the
  simulated noise D154 was tuned on.
- Before / after each item: rest jitter (px), pan wobble, slow-pan lag (ms), clicks made / missed in a scripted
  click test, CPU % and (item 4) battery draw.

## Done when
- On the owner's recorded hands: rest jitter and pan wobble at least **2x lower** than the glide alone, with no more
  slow-pan lag; clicks with the hand turned up to ~45 degrees work.
- CPU stays under ~25 % of one core with gestures on; nothing new loads while gestures are off.
- Kayra's suites still pass in both motions; every new setting has a default and is documented in gesture.md.

## Not in this plan
- A faster cursor link (Hyprland moves take 0.03 ms already, D154). A second camera or depth camera.
