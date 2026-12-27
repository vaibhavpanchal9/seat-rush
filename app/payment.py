"""The pretend payment. No money moves, and nobody is asked for a card.

It always works and never waits. Nothing in a request reaches it, so nobody can make it fail or slow
from outside. Tests put another function in its place.
"""


def take_payment() -> bool:
    """True if the payment went through."""
    return True
