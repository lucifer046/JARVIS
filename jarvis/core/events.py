"""Events and the voice state.

Bus: every part of Jarvis publishes events here; every UI/CLI listener gets them in order.
VoiceState: works out the ONE state Jarvis is in (idle, listening, thinking …) from simple facts,
and numbers every change (`rev`) so a UI can ignore anything older than what it already shows.
"""

import asyncio
import time

PROTOCOL_VERSION = 1

# What the overlay, bar and web UI show. Same names as Auren's mascot states.
STATES = ("off", "starting", "idle", "listening", "thinking", "working", "speaking", "confirm", "error", "stopping")


class Bus:
    """Fan-out of events to listeners. Runs on the asyncio loop; never blocks the publisher."""

    def __init__(self) -> None:
        """Start with no listeners."""
        self._queues: set[asyncio.Queue] = set()

    def subscribe(self, size: int = 256) -> asyncio.Queue:
        """Add a listener. Returns its queue; read events from it with `await queue.get()`."""
        queue: asyncio.Queue = asyncio.Queue(size)
        self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        """Remove a listener (safe to call twice)."""
        self._queues.discard(queue)

    @property
    def listeners(self) -> int:
        """How many listeners are connected right now."""
        return len(self._queues)

    def publish(self, event: str, **data) -> dict:
        """Send an event to every listener. Adds the protocol version and a timestamp. Returns the event."""
        message = {"v": PROTOCOL_VERSION, "event": event, "at": round(time.time(), 3), **data}
        for queue in self._queues:
            if queue.full():  # a slow listener loses its oldest event, never blocks Jarvis
                queue.get_nowait()
            queue.put_nowait(message)
        return message


def resolve(facts: dict) -> tuple[str, str]:
    """Facts -> (state, reason). Pure: the same facts always give the same state.

    Order is the priority: shutting down beats everything, then errors, then a question
    waiting for yes/no, then what the current turn is doing, then the microphone.
    """
    if facts.get("stopping"):
        return "stopping", "shutting down"
    if not facts.get("running"):
        return "off", "not running"
    if facts.get("starting"):
        return "starting", "starting up"
    if facts.get("error"):
        return "error", str(facts["error"])
    if facts.get("confirm"):
        return "confirm", "waiting for yes or no"
    turn = facts.get("turn")
    if turn in ("thinking", "working", "speaking"):
        return turn, f"turn is {turn}"
    if facts.get("mic_open"):
        return "listening", "microphone open"
    return "idle", "ready"


class VoiceState:
    """Holds the facts, resolves the state, and publishes `state` events on every change."""

    FACTS = ("running", "starting", "stopping", "error", "confirm", "turn", "mic_open")

    def __init__(self, bus: Bus) -> None:
        """Start with no facts known (state 'off', revision 0)."""
        self.bus = bus
        self.facts: dict = {name: None for name in self.FACTS}
        self.state, self.reason = resolve(self.facts)
        self.rev = 0

    def update(self, **facts) -> bool:
        """Change some facts. Returns True (and publishes) only if the state itself changed."""
        unknown = set(facts) - set(self.FACTS)
        if unknown:
            raise KeyError(f"unknown voice-state facts: {sorted(unknown)}")
        self.facts.update(facts)
        state, reason = resolve(self.facts)
        if state == self.state:
            return False
        previous, self.state, self.reason = self.state, state, reason
        self.rev += 1
        self.bus.publish("state", rev=self.rev, state=state, previous=previous, reason=reason)
        return True

    def snapshot(self) -> dict:
        """The current state, revision, reason and known facts, for a UI that just connected."""
        return {"rev": self.rev, "state": self.state, "reason": self.reason,
                "facts": {k: v for k, v in self.facts.items() if v is not None}}
