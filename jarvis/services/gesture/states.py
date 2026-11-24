"""The gesture package's vocabulary: the recogniser's states and labels, one frame's decision, and the runtime's
states. Kayra's code, moved here unchanged from state_machine.py and controller.py when Jarvis took the package in
(v1.27, D153), only so that neither file passes the 600-line limit; both import these names back.
"""

from dataclasses import dataclass

# ---------- the recogniser's states (from state_machine.py) ----------

class GestureState:
    """The states this machine can be in. Exhaustive and mutually exclusive."""

    NO_HAND = "NO_HAND"
    ACQUIRING = "ACQUIRING"            # a hand is present but not yet trusted
    TRACKING = "TRACKING"              # a hand is present, no actionable pose
    CURSOR = "CURSOR"
    LEFT_CLICK_CANDIDATE = "LEFT_CLICK_CANDIDATE"
    LEFT_CLICK_HELD = "LEFT_CLICK_HELD"
    RIGHT_CLICK_CANDIDATE = "RIGHT_CLICK_CANDIDATE"
    RIGHT_CLICK_HELD = "RIGHT_CLICK_HELD"
    DOUBLE_CLICK_HELD = "DOUBLE_CLICK_HELD"
    SCROLL_CANDIDATE = "SCROLL_CANDIDATE"
    SCROLL_ACTIVE = "SCROLL_ACTIVE"
    # THE PAUSE IS A THREE-STATE SEQUENCE, NOT A BOOLEAN. See `_pause` below for the bug that
    # made it one: a per-frame comparator on finger extension produced 206 ACTIVE->PAUSED
    # round trips in 600 frames of an ordinary cursor session.
    PAUSE_CANDIDATE = "PAUSE_CANDIDATE"   # a fist is forming; nothing has changed yet
    PAUSED = "PAUSED"                     # a fist was HELD: the user asked for nothing to happen
    RESUME_CANDIDATE = "RESUME_CANDIDATE"  # the fist is opening; still paused


ALL_STATES = (
    GestureState.NO_HAND, GestureState.ACQUIRING, GestureState.TRACKING, GestureState.CURSOR,
    GestureState.LEFT_CLICK_CANDIDATE, GestureState.LEFT_CLICK_HELD,
    GestureState.RIGHT_CLICK_CANDIDATE, GestureState.RIGHT_CLICK_HELD,
    GestureState.DOUBLE_CLICK_HELD,
    GestureState.SCROLL_CANDIDATE, GestureState.SCROLL_ACTIVE,
    GestureState.PAUSE_CANDIDATE, GestureState.PAUSED, GestureState.RESUME_CANDIDATE,
)

# The only states that mean "the user deliberately stopped gesture control". NO_HAND is NOT
# one of them and never becomes one: no hand in frame means gesture control is running and
# waiting, and reporting that as a pause tells the user they did something they did not do.
PAUSED_STATES = frozenset({GestureState.PAUSED, GestureState.RESUME_CANDIDATE})

# What the status card shows. Short, and about what the user is DOING, not about which internal
# state the machine is in — "Left click" reads; "LEFT_CLICK_HELD" does not.
STATE_LABELS = {
    GestureState.NO_HAND: "No hand",
    GestureState.ACQUIRING: "Acquiring",
    GestureState.TRACKING: "Tracking",
    GestureState.CURSOR: "Cursor",
    GestureState.LEFT_CLICK_CANDIDATE: "Cursor",
    GestureState.LEFT_CLICK_HELD: "Left click",
    GestureState.RIGHT_CLICK_CANDIDATE: "Cursor",
    GestureState.RIGHT_CLICK_HELD: "Right click",
    GestureState.DOUBLE_CLICK_HELD: "Double click",
    GestureState.SCROLL_CANDIDATE: "Tracking",
    GestureState.SCROLL_ACTIVE: "Scroll",
    # A pose that has not yet been held long enough is NOT reported as a pause. Announcing a
    # candidate would put the flap back on the screen while removing it from the state.
    GestureState.PAUSE_CANDIDATE: "Cursor",
    GestureState.PAUSED: "Paused",
    GestureState.RESUME_CANDIDATE: "Paused",
}

# States in which the pointer follows the hand.
POINTER_STATES = frozenset({
    GestureState.CURSOR,
    GestureState.LEFT_CLICK_CANDIDATE, GestureState.LEFT_CLICK_HELD,
    GestureState.RIGHT_CLICK_CANDIDATE, GestureState.RIGHT_CLICK_HELD,
    GestureState.DOUBLE_CLICK_HELD,
})


@dataclass
class GestureDecision:
    """
    Everything one frame decided. The controller executes this and nothing else.

    A value object rather than the controller reading state off the machine, so the execution
    path has exactly one input and can be replayed in a test with no camera, no MediaPipe and
    no mouse.
    """

    state: str = GestureState.NO_HAND
    label: str = "No hand"
    track_pointer: bool = False
    pointer: tuple = None               # raw normalized (x, y), or None
    hand_scale: float = 0.0

    fire_left: bool = False
    fire_right: bool = False
    fire_double: bool = False
    scroll_delta: int = 0

    stability: float = 0.0
    cursor_confidence: float = 0.0
    left_click_confidence: float = 0.0
    right_click_confidence: float = 0.0
    scroll_confidence: float = 0.0

    suppressed: str = ""                # why an otherwise-ready action did not fire
    changed: bool = False               # the state differs from the previous frame

    @property
    def acted(self) -> bool:
        return bool(self.fire_left or self.fire_right or self.fire_double or self.scroll_delta)


# ---------- the runtime's states (from controller.py) ----------

class GestureRuntimeState:
    """
    What the gesture RUNTIME is doing. Distinct from the camera's status and from the
    recogniser's gesture state, and the three are reported separately on purpose — merging
    them is how "camera failed" and "no hand in frame" become the same message.
    """

    OFF = "OFF"
    STARTING = "STARTING"
    ACTIVE = "ACTIVE"
    # RUNNING AND WAITING. There is no hand in frame — gesture control is working perfectly and
    # has nothing to act on.
    #
    # THIS IS A DIFFERENT STATE FROM `PAUSED` AND THE DISTINCTION IS THE POINT. "No hand" is a
    # fact about the world; "paused" is something the user DID. Collapsing them tells a user
    # who simply lowered their hand that they paused the system, which is both wrong and
    # unactionable — there is nothing for them to undo.
    ACTIVE_NO_HAND = "ACTIVE_NO_HAND"
    # Deliberately not acting: the user held a fist, or asked for it. NOTHING ELSE REACHES
    # THIS STATE — not a lost hand, not a noisy frame, not a low-confidence detection.
    PAUSED = "PAUSED"
    ERROR = "ERROR"


# The states in which the runtime is up and processing frames.
RUNNING_STATES = frozenset({GestureRuntimeState.ACTIVE, GestureRuntimeState.ACTIVE_NO_HAND,
                            GestureRuntimeState.PAUSED})


RUNTIME_LABELS = {
    GestureRuntimeState.OFF: "Disabled",
    GestureRuntimeState.STARTING: "Starting",
    GestureRuntimeState.ACTIVE: "Active",
    # Deliberately still "Active": from the user's point of view the feature IS active, it
    # simply cannot see a hand. The `hand` field carries that separately, and Home renders it
    # as its own row.
    GestureRuntimeState.ACTIVE_NO_HAND: "Active",
    GestureRuntimeState.PAUSED: "Paused",
    GestureRuntimeState.ERROR: "Error",
}
