"""A pytest plugin of check_runs.py, beside it: says each failure in full as it happens, not at the end of the run."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.pluginmanager.register(_Failures(config))


class _Failures:
    def __init__(self, config: pytest.Config) -> None:
        self._config = config

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self._say(report)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        self._say(report)

    def _say(self, report: pytest.TestReport | pytest.CollectReport) -> None:
        if not report.failed:
            return
        terminal = self._config.get_terminal_writer()
        terminal.line()
        terminal.line(f"FAILED  {report.nodeid}")
        report.toterminal(terminal)
        for heading, said in report.sections:
            terminal.line(f"{heading}:\n{said}")
