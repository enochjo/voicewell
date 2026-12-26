import pytest
from results import told


def pytest_configure(config: pytest.Config) -> None:
    config.pluginmanager.register(_Failures(config))


class _Failures:
    def __init__(self, config: pytest.Config) -> None:
        self._config = config

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.failed:
            told(report.nodeid, why_failed=_why(report))
        elif report.when == "call" and report.passed:
            told(report.nodeid, why_failed=None)
        self._say(report)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        told(report.nodeid, why_failed=_why(report) if report.failed else None)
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


def _why(report: pytest.TestReport | pytest.CollectReport) -> str:
    said = [line.strip() for line in report.longreprtext.splitlines() if line.strip()]
    errors = [line.removeprefix("E").strip() for line in said if line.startswith("E  ")]
    return next(iter([*errors, *reversed(said)]), "it didn't say")
