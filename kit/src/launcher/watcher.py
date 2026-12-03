"""The session's watcher, which runs on the host while the container runs.

compose replaces the launcher, through exec, so every signal reaches compose
directly. compose keeps the launcher's process ID. The watcher checks that ID
on each pass, about every half second. When the process has ended, the
watcher ends the session.

Every tenth pass, about every 5 seconds, it also moves aside each file that
could lead git on the Mac to hooks or a config written inside, and each
hooks folder that has no read-only mount. A full search of the repo takes
too long to run on every pass. With host_git_guard false, it moves nothing.
"""

from __future__ import annotations

import signal
import time
from types import FrameType

from launcher.flags import FlagSet, is_alive
from launcher.hooks import block_hooks_folders
from launcher.output import say
from launcher.pointers import PointerScope, block_git_pointers

# The signals the watcher handles itself.
WATCHER_SIGNALS = {signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM}


class Watcher:
    def __init__(
        self,
        *,
        launcher_pid: int,
        scope: PointerScope,
        flags: FlagSet,
        host_git_guard: bool,
    ) -> None:
        self.launcher_pid = launcher_pid
        self.scope = scope
        self.host_git_guard = host_git_guard
        self.flags = flags
        self.blocked: list[str] = []
        self._stopping = False

    def run(self) -> None:
        """Watches until the session ends, then ends it."""
        # Ctrl-C belongs to the container. A hangup or TERM, such as from a
        # closed terminal, ends the watch, but the session still ends in
        # full.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGQUIT, signal.SIG_IGN)
        signal.signal(signal.SIGHUP, self._stop)
        signal.signal(signal.SIGTERM, self._stop)
        # The launcher blocked them for the fork.
        signal.pthread_sigmask(signal.SIG_UNBLOCK, WATCHER_SIGNALS)
        # An error in a pass must not skip the end of the session, or the
        # flags stay set.
        try:
            passes = 0
            while is_alive(self.launcher_pid) and not self._stopping:
                passes += 1
                if passes % 10 == 0:
                    self._block()
                time.sleep(0.5)
        finally:
            self._finish()

    def _stop(self, signum: int, frame: FrameType | None) -> None:
        self._stopping = True

    def _finish(self) -> None:
        """Waits for compose to end, then ends the session.

        It clears the flags and runs the last pointer search of the session.
        Then it names each path it moved aside during the session. A hangup
        can reach the watcher before compose ends. The wait keeps each flag
        set while the container can still write.
        """
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        while is_alive(self.launcher_pid):
            time.sleep(0.5)
        self.flags.clear()
        self._block()
        if self.blocked:
            say(
                "docker/cc: moved aside to .cc-blocked, since each could lead git on the Mac "
                "to hooks or a config written inside:",
                *(f"  {path}" for path in self.blocked),
            )

    def _block(self) -> None:
        if not self.host_git_guard:
            return
        self.blocked += block_git_pointers(self.scope)
        self.blocked += block_hooks_folders(self.scope)
