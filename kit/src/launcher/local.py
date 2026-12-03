"""docker/cc.local, through kit/cc-local.bash, which sources it once per session.

The helper reports what cc.local set, then ends.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import BinaryIO

# The names bash can export. bash leaves others out of its report.
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class LocalOverrides:
    """What docker/cc.local set."""

    # The commands to run inside before Claude.
    local_setup: str
    # The names of the folder marketplaces to keep out.
    skip_marketplaces: tuple[str, ...]
    # kit.toml's nested_clones, and any that cc.local added.
    nested_clones: tuple[str, ...]
    # The launcher's environment, with what cc.local exported.
    env: dict[str, str]


class LocalError(Exception):
    """docker/cc.local failed. returncode is the helper's."""

    def __init__(self, returncode: int) -> None:
        super().__init__(returncode)
        self.returncode = returncode


def load_local_overrides(
    kit: str,
    cc_local: str | None,
    *,
    repo: str,
    nested_clones: Sequence[str],
    args: Sequence[str],
    env: Mapping[str, str],
) -> LocalOverrides:
    """Runs the helper, and reads its report. Raises LocalError when cc.local fails."""
    report_out, report_in = os.pipe()
    process = subprocess.Popen(
        [
            "bash",
            f"{kit}/cc-local.bash",
            str(report_in),
            cc_local or "",
            repo,
            str(len(nested_clones)),
            *nested_clones,
            *args,
        ],
        env=dict(env),
        pass_fds=(report_in,),
    )
    os.close(report_in)
    with os.fdopen(report_out, "rb") as report:
        try:
            local_setup = _field(report)
            skip_marketplaces = _fields(report, int(_field(report)))
            nested = _fields(report, int(_field(report)))
            exported = _fields(report, int(_field(report)))
        except EOFError, ValueError:
            raise LocalError(process.wait()) from None
    process.wait()
    return LocalOverrides(
        local_setup=local_setup,
        skip_marketplaces=tuple(skip_marketplaces),
        nested_clones=tuple(nested),
        env=_merge(env, exported),
    )


def _field(report: BinaryIO) -> str:
    data = bytearray()
    while (byte := report.read(1)) != b"\0":
        if not byte:
            raise EOFError
        data += byte
    return os.fsdecode(bytes(data))


def _fields(report: BinaryIO, count: int) -> list[str]:
    return [_field(report) for _ in range(count)]


def _merge(env: Mapping[str, str], exported: list[str]) -> dict[str, str]:
    """env with each variable cc.local exported, and without each one it unset."""
    reported: dict[str, str] = {}
    for item in exported:
        name, _, value = item.partition("=")
        reported[name] = value
    merged = {k: v for k, v in env.items() if k in reported or not _NAME.fullmatch(k)}
    return merged | reported
