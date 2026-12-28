"""One pending, single-use resource per worker. No browser objects or seed values here."""

from contextlib import ExitStack
from dataclasses import dataclass, field


@dataclass
class Pending:
    item: object
    resource: object
    stats: dict
    cleanup: ExitStack
    error: Exception | None = None


@dataclass
class Worker:
    name: str
    pending: Pending | None = None
    started: int = 0
    active: dict = field(default_factory=dict)
    error: Exception | None = None
    stopped: bool = False

    def stage(self, item, factory):
        if self.stopped or item is None or self.pending is not None:
            raise RuntimeError("Unexpected reader scheduling")
        stats = {}
        try:
            with ExitStack() as cleanup:
                resource = factory(cleanup, item, stats)
                self.pending = Pending(item, resource, stats, cleanup.pop_all())
        except Exception as error:
            # The next item's preparation must not invalidate the current read.
            self.pending = Pending(item, None, stats, ExitStack(), error)

    def take(self, item, owner):
        pending = self.pending
        if self.stopped or pending is None or pending.item is not item:
            raise RuntimeError("Reader belongs to a different item")
        owner.enter_context(pending.cleanup)
        self.pending = None
        self.error = pending.error
        return pending.resource, pending.stats

    def check_setup(self):
        if self.error is not None:
            error, self.error = self.error, None
            raise error

    def close(self):
        self.stopped = True
        if self.pending is not None:
            pending, self.pending = self.pending, None
            pending.cleanup.close()
            if pending.error is not None:
                raise pending.error
        self.check_setup()
