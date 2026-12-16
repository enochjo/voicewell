"""Claude Code, logged in with the owner's Claude subscription: Opus asked through it, so the API key is never billed
for Opus."""

import json
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

# The latest Opus, the model that makes and judges the Benchmark's yardsticks.
_OPUS = "claude-opus-5-5"
# How long Opus is given to answer, in seconds: long enough to write the longest answer. Guessed.
_WAIT_SECONDS = 300
# How long Opus is given to fill in a form, in seconds: long enough for the longest the Benchmark asks for. Guessed.
_FORM_WAIT_SECONDS = 900
# How long Claude Code is given to say how it is logged in, in seconds: it asks nothing of Opus. Guessed.
_STATUS_SECONDS = 30


@dataclass(frozen=True)
class OpusAnswer:
    """Opus's whole answer in plain text, trimmed, or None when it gave none for any reason; and what asking used of
    the subscription, in the US `dollars` Claude Code reported, nothing when it reported none. It is never billed."""

    text: str | None
    dollars: float


@dataclass(frozen=True)
class OpusForm:
    """The form Opus filled in, as JSON it checked against the form's schema, or None when it filled in none or was
    cut off; and what asking used of the subscription, in the US `dollars` Claude Code reported. It is never billed."""

    filled_in: Any
    dollars: float


@dataclass(frozen=True)
class Ran:
    """How a command ended: its `exit_code` and everything it printed to standard output."""

    exit_code: int
    output: str


class ProcessStarter(Protocol):
    """Runs one command to its end, never raising."""

    async def ran(
        self, command: Sequence[str], given: str, environment: Mapping[str, str], folder: Path, seconds: float
    ) -> Ran | None:
        """`command` run in `folder` with only `environment`, `given` on its standard input; None when it couldn't
        start or ran past `seconds`, when it is stopped."""
        ...


class ClaudeCode:
    """Claude Code, started through `starter` with `environment` stripped of every way to bill the API, so it answers
    only through the subscription. Nothing asked or answered is logged."""

    def __init__(self, starter: ProcessStarter, environment: Mapping[str, str]) -> None:
        self._starter = starter
        # With an Anthropic key or token in its environment, Claude Code bills the API instead of the subscription.
        self._environment = {
            name: value
            for name, value in environment.items()
            if not name.startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_"))
        }

    async def through_the_subscription(self) -> bool:
        """Whether Claude Code says it is logged in through the Claude subscription; False when it can't say."""
        with tempfile.TemporaryDirectory() as empty:
            ran = await self._starter.ran(
                ("claude", "auth", "status"), "", self._environment, Path(empty), _STATUS_SECONDS
            )
        if ran is None or ran.exit_code != 0:
            return False
        try:
            status = json.loads(ran.output)
        except ValueError:
            return False
        return isinstance(status, dict) and status.get("loggedIn") is True and status.get("authMethod") == "claude.ai"

    async def opus_answer(self, instructions: str, asked: str) -> OpusAnswer:
        """Opus's answer to `asked`, following `instructions` with no tools; never fails."""
        printed, dollars = await self._asked(instructions, asked, (), _WAIT_SECONDS)
        result = printed.get("result") if printed else None
        if not isinstance(result, str):
            return OpusAnswer(None, dollars)
        return OpusAnswer(result.strip() or None, dollars)

    async def opus_form(self, instructions: str, asked: str, schema: dict[str, Any]) -> OpusForm:
        """Opus's answer to `asked`, following `instructions` with no tools, as a form filled in to the JSON Schema
        `schema`; never fails."""
        printed, dollars = await self._asked(
            instructions, asked, ("--json-schema", json.dumps(schema)), _FORM_WAIT_SECONDS
        )
        # An answer cut off at Opus's longest is no whole form, whatever it holds.
        if printed is None or printed.get("stop_reason") == "max_tokens":
            return OpusForm(None, dollars)
        return OpusForm(printed.get("structured_output"), dollars)

    async def _asked(
        self, instructions: str, asked: str, form: tuple[str, ...], seconds: float
    ) -> tuple[dict[str, Any] | None, float]:
        """What Claude Code printed of Opus's answer, None when it answered with an error, and the dollars used."""
        command = [
            *("claude", "-p", "--model", _OPUS, "--system-prompt", instructions, "--tools", ""),
            *("--output-format", "json", "--no-session-persistence", "--setting-sources", "", *form),
        ]
        # An empty folder, so no project's instructions or settings reach Opus.
        with tempfile.TemporaryDirectory() as empty:
            ran = await self._starter.ran(command, asked, self._environment, Path(empty), seconds)
        if ran is None:
            return None, 0.0
        try:
            printed = json.loads(ran.output)
        except ValueError:
            return None, 0.0
        if not isinstance(printed, dict):
            return None, 0.0
        cost = printed.get("total_cost_usd")
        dollars = float(cost) if isinstance(cost, int | float) else 0.0
        if ran.exit_code != 0 or printed.get("is_error") is True:
            return None, dollars
        return printed, dollars


__all__ = ["ClaudeCode", "Ran"]
