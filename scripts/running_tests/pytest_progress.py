"""A pytest plugin of check_runs.py, beside it: says each failure in full as it happens, not at the end of the run."""

# No pytest import, or the shape check would take this for a test.

from typing import Any

_config: Any = None


def pytest_configure(config: Any) -> None:
    global _config
    _config = config


def pytest_runtest_logreport(report: Any) -> None:
    _say_failure(report)


def pytest_collectreport(report: Any) -> None:
    _say_failure(report)


def _say_failure(report: Any) -> None:
    if not report.failed:
        return
    terminal = _config.pluginmanager.getplugin("terminalreporter")
    terminal._tw.line()
    terminal.write_line(f"FAILED  {report.nodeid}")
    report.toterminal(terminal._tw)
    for heading, said in report.sections:
        terminal.write_line(f"{heading}:\n{said}")
