"""Minimal pytest stand-in so the test suite can run without pytest installed.

Only the features used by this test suite are implemented: ``pytest.raises``,
``pytest.mark.parametrize``, ``pytest.skip`` and ``pytest.fail``.
"""

from __future__ import annotations

import functools
import sys
from typing import Any, Callable, List


class Skipped(Exception):
    """Raised to skip a test."""


class Failed(Exception):
    """Raised to fail a test."""


class _RaisesContext:
    def __init__(self, expected, match=None):
        self.expected = expected
        self.match = match
        self.value = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raise AssertionError("DID NOT RAISE %s" % (self.expected,))
        if not issubclass(exc_type, self.expected):
            return False
        self.value = exc
        if self.match is not None:
            import re

            if not re.search(self.match, str(exc)):
                raise AssertionError("pattern %r not found in %r" % (self.match, str(exc)))
        return True


def raises(expected, match=None):
    return _RaisesContext(expected, match)


def fail(message: str = "") -> None:
    raise Failed(message)


def skip(reason: str = "") -> None:
    raise Skipped(reason)


def importorskip(name: str, *args, **kwargs):
    try:
        return __import__(name, *args, **kwargs)
    except ImportError as exc:
        raise Skipped("could not import %s: %s" % (name, exc)) from exc


def fixture(func: Callable = None, **kwargs):
    def decorator(inner: Callable) -> Callable:
        inner._is_fixture = True
        inner._fixture_scope = kwargs.get("scope", "function")
        return inner

    if func is None:
        return decorator
    return decorator(func)


class _Mark:
    @staticmethod
    def parametrize(argnames: str, argvalues: List[Any]):
        names = [name.strip() for name in argnames.split(",")]

        def decorator(func: Callable) -> Callable:
            cases = []
            for values in argvalues:
                if len(names) == 1:
                    values = (values,)
                cases.append(dict(zip(names, values)))
            existing = getattr(func, "_parametrize_cases", [])
            func._parametrize_cases = existing + cases
            return func

        return decorator

    @staticmethod
    def skipif(condition: bool, reason: str = ""):
        def decorator(func: Callable) -> Callable:
            if condition:
                func._skip_reason = reason
            return func

        return decorator


mark = _Mark()


def install() -> None:
    """Register this module as ``pytest`` when the real one is missing."""

    sys.modules.setdefault("pytest", sys.modules[__name__])
