"""This test fails on purpose, to see that its commit does not go live (entry 44 of the log)."""


def test_broken_on_purpose():
    assert "this commit" == "live"
