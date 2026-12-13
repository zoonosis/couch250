#!/usr/bin/env python3
"""Run the couch250 test suite.

Uses pytest when it is available and falls back to the bundled minimal shim
otherwise, so the suite can be run without installing anything.
"""

from __future__ import annotations

import importlib.util
import inspect
import os
import pathlib
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
PACKAGE_ROOT = os.path.join(REPO_ROOT, "couch250")

for path in (PACKAGE_ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

try:
    import pytest  # noqa: F401

    HAVE_PYTEST = True
except ImportError:
    import pytest_shim

    pytest_shim.install()
    HAVE_PYTEST = False


class MonkeyPatch:
    """Tiny subset of the pytest monkeypatch fixture."""

    def __init__(self) -> None:
        self._undo: list = []

    def setattr(self, target, name, value) -> None:
        self._undo.append((target, name, getattr(target, name)))
        setattr(target, name, value)

    def setenv(self, name, value) -> None:
        self._undo.append((os.environ, name, os.environ.get(name)))
        os.environ[name] = value

    def delenv(self, name, raising=True) -> None:
        if name not in os.environ and raising:
            raise KeyError(name)
        self._undo.append((os.environ, name, os.environ.get(name)))
        os.environ.pop(name, None)

    def undo(self) -> None:
        for target, name, old in reversed(self._undo):
            if target is os.environ:
                if old is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = old
            else:
                setattr(target, name, old)
        self._undo = []


def collect_fixtures(module) -> dict:
    fixtures = {}
    for name in dir(module):
        candidate = getattr(module, name)
        if not callable(candidate):
            continue
        if getattr(candidate, "_is_fixture", False) or hasattr(candidate, "_pytestfixturefunction"):
            fixtures[name] = candidate
    return fixtures


class FixtureCache:
    """Caches module scoped fixtures between tests."""

    def __init__(self) -> None:
        self.values: dict = {}
        self.cleanups: list = []

    def get(self, name, fixture):
        scope = getattr(fixture, "_fixture_scope", "function")
        if scope == "module" and name in self.values:
            return self.values[name]
        value = fixture()
        if inspect.isgenerator(value):
            generator = value
            value = next(generator)
            self.cleanups.append(generator)
        if scope == "module":
            self.values[name] = value
        return value


def build_kwargs(func, fixtures: dict, cache) -> tuple:
    kwargs: dict = {}
    cleanups = []
    for name in inspect.signature(func).parameters:
        if name in kwargs:
            continue
        if name == "tmp_path":
            directory = tempfile.mkdtemp(prefix="couch250-test-")
            kwargs[name] = pathlib.Path(directory)
            cleanups.append(directory)
        elif name == "monkeypatch":
            patcher = MonkeyPatch()
            kwargs[name] = patcher
            cleanups.append(patcher)
        elif name in fixtures:
            kwargs[name] = cache.get(name, fixtures[name])
    return kwargs, cleanups


def run_cleanup(item) -> None:
    if isinstance(item, MonkeyPatch):
        item.undo()
    elif isinstance(item, str) and os.path.isdir(item):
        shutil.rmtree(item, ignore_errors=True)
    elif inspect.isgenerator(item):
        try:
            next(item)
        except StopIteration:
            pass


def load_module(path: str):
    name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_function(func, fixtures: dict, cache) -> str:
    cases = getattr(func, "_parametrize_cases", None)
    if not cases:
        cases = [{}]
    if cases and isinstance(cases[0], (list, tuple)):
        flattened = []
        for group in cases:
            flattened.extend(group)
        cases = flattened
    status = "pass"
    for case in cases:
        kwargs, cleanups = build_kwargs(func, fixtures, cache)
        kwargs.update(case)
        try:
            func(**kwargs)
        except Exception as exc:  # noqa: BLE001
            if "skip" in type(exc).__name__.lower():
                status = "skip"
                break
            traceback.print_exc()
            status = "fail"
            break
        finally:
            for item in cleanups:
                run_cleanup(item)
    return status


def main() -> int:
    files = sorted(
        os.path.join(HERE, name)
        for name in os.listdir(HERE)
        if name.startswith("test_") and name.endswith(".py")
    )
    if not files:
        print("no test files found")
        return 1

    passed = 0
    failed = 0
    skipped = 0
    for path in files:
        module = load_module(path)
        fixtures = collect_fixtures(module)
        cache = FixtureCache()
        for name in sorted(dir(module)):
            if not name.startswith("test_"):
                continue
            func = getattr(module, name)
            if not callable(func):
                continue
            if getattr(func, "_skip_reason", None) is not None:
                print("SKIP %s::%s (%s)" % (os.path.basename(path), name, func._skip_reason))
                continue
            outcome = run_function(func, fixtures, cache)
            if outcome == "pass":
                passed += 1
                print("PASS %s::%s" % (os.path.basename(path), name))
            elif outcome == "skip":
                skipped += 1
                print("SKIP %s::%s" % (os.path.basename(path), name))
            else:
                failed += 1
                print("FAIL %s::%s" % (os.path.basename(path), name))

    print("")
    print(
        "%d passed, %d failed, %d skipped (%s)"
        % (passed, failed, skipped, "pytest" if HAVE_PYTEST else "bundled runner")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
