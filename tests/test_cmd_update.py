"""Tests for cmd_update.run()."""
from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest

from merakisync.cli.cmd_update import run


def _mock_urlopen(script_bytes: bytes = b"#!/bin/sh\n") -> MagicMock:
    """Return a mock suitable for use as urllib.request.urlopen's return value.

    urlopen is used as a context manager, so __enter__ must return the response
    object whose .read() yields the script bytes.
    """
    mock_response = MagicMock()
    mock_response.__enter__.return_value.read.return_value = script_bytes
    return mock_response


def _mock_subprocess(returncode: int = 0) -> MagicMock:
    """Return a mock CompletedProcess with the given return code."""
    result = MagicMock()
    result.returncode = returncode
    return result


class TestRunUpdate:
    # ------------------------------------------------------------------
    # Non-frozen guard
    # ------------------------------------------------------------------

    def test_non_frozen_binary_exits(self):
        # sys.frozen doesn't exist in a normal Python process (PyInstaller sets
        # it).  create=True lets patch.object add the attribute temporarily.
        with patch.object(sys, "frozen", False, create=True):
            with pytest.raises(SystemExit) as exc_info:
                run()
        assert exc_info.value.code == 1

    # ------------------------------------------------------------------
    # Download failure
    # ------------------------------------------------------------------

    def test_download_failure_exits(self):
        with patch.object(sys, "frozen", True, create=True):
            with patch("urllib.request.urlopen", side_effect=OSError("no network")):
                with pytest.raises(SystemExit) as exc_info:
                    run()
        assert exc_info.value.code == 1

    # ------------------------------------------------------------------
    # Install script failure
    # ------------------------------------------------------------------

    def test_install_script_nonzero_exits_with_that_code(self):
        with patch.object(sys, "frozen", True, create=True):
            with patch("urllib.request.urlopen", return_value=_mock_urlopen()):
                with patch("merakisync.cli.cmd_update.subprocess.run",
                           return_value=_mock_subprocess(returncode=2)):
                    with patch("tempfile.mkstemp", return_value=(5, "/tmp/fake.sh")):
                        with patch("os.write"), patch("os.close"), patch("os.unlink"):
                            with pytest.raises(SystemExit) as exc_info:
                                run()
        assert exc_info.value.code == 2

    # ------------------------------------------------------------------
    # Happy path
    # ------------------------------------------------------------------

    def test_happy_path_execs_migrate(self):
        # After a successful install, run() should replace the current process
        # via os.execv with the same binary path and the "migrate" argument.
        with patch.object(sys, "frozen", True, create=True):
            with patch.object(sys, "executable", "/fake/merakisync"):
                with patch("urllib.request.urlopen", return_value=_mock_urlopen()):
                    with patch("merakisync.cli.cmd_update.subprocess.run",
                               return_value=_mock_subprocess(returncode=0)):
                        with patch("tempfile.mkstemp", return_value=(5, "/tmp/fake.sh")):
                            with patch("os.write"), patch("os.close"), patch("os.unlink"):
                                with patch("os.execv") as mock_execv:
                                    run()

        mock_execv.assert_called_once_with(
            "/fake/merakisync",
            ["/fake/merakisync", "migrate"],
        )

    def test_install_dir_passed_to_script(self):
        # The install script must be called with --install-dir set to the
        # directory containing the current binary.
        with patch.object(sys, "frozen", True, create=True):
            with patch.object(sys, "executable", "/usr/local/bin/merakisync"):
                with patch("urllib.request.urlopen", return_value=_mock_urlopen()):
                    with patch("merakisync.cli.cmd_update.subprocess.run",
                               return_value=_mock_subprocess()) as mock_run:
                        with patch("tempfile.mkstemp", return_value=(5, "/tmp/fake.sh")):
                            with patch("os.write"), patch("os.close"), patch("os.unlink"):
                                with patch("os.execv"):
                                    run()

        call_args = mock_run.call_args.args[0]  # the argv list
        assert "--install-dir" in call_args
        assert "/usr/local/bin" in call_args

    # ------------------------------------------------------------------
    # os.execv failure
    # ------------------------------------------------------------------

    def test_execv_failure_exits(self):
        with patch.object(sys, "frozen", True, create=True):
            with patch("urllib.request.urlopen", return_value=_mock_urlopen()):
                with patch("merakisync.cli.cmd_update.subprocess.run",
                           return_value=_mock_subprocess(returncode=0)):
                    with patch("tempfile.mkstemp", return_value=(5, "/tmp/fake.sh")):
                        with patch("os.write"), patch("os.close"), patch("os.unlink"):
                            with patch("os.execv", side_effect=OSError("permission denied")):
                                with pytest.raises(SystemExit) as exc_info:
                                    run()
        assert exc_info.value.code == 1
