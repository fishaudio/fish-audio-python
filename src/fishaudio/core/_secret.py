"""A credential that does not show itself in a repr."""

from typing import TypeVar, cast

T = TypeVar("T")


class Secret(str):
    """A ``str`` holding an API key, a token or a signing secret.

    Error trackers that record the local variables of a traceback (Sentry, for
    one) and ``traceback`` with ``capture_locals`` show each variable, and each
    value of a dict, by its repr. The SDK keeps its credentials in this type, so
    they show as ``'[redacted]'`` there. Everything else is a plain ``str``:
    ``str()``, f-strings, comparison and encoding give the value, and httpx
    sends it unchanged.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "'[redacted]'"


def secret(value: T) -> T:
    """``value`` as a ``Secret``, if it is a str; else unchanged, for the
    caller's own check of its type to report. A str subclass keeps its
    characters: ``str.__str__`` is not the ``__str__`` of an ``Enum`` member."""
    return cast("T", Secret(str.__str__(value))) if isinstance(value, str) else value
