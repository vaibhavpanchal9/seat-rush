"""One rule for every test run: a skipped test makes the run red.

A skipped test has checked nothing, but the run would still look green. Nothing here has a reason to
be skipped: the tests run inside the image, with Postgres and Redis beside them.
"""


def skipped(reporter):
    """How many tests, or whole test files, were skipped in this run."""
    return len(reporter.stats.get("skipped", []))


def pytest_sessionfinish(session, exitstatus):
    """At the end of a run that was green so far: red, if anything was skipped."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if exitstatus == 0 and skipped(reporter):
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter):
    """One line that says why such a run is red."""
    count = skipped(terminalreporter)
    if count:
        reason = f"{count} skipped. No test may be skipped, so this run is red"
        terminalreporter.write_sep("=", reason, red=True, bold=True)
