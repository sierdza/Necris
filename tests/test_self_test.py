"""Tests for the packaged-app self-test (`Necris.exe --self-test REPORT_FILE`)."""

import pytest
from PySide6.QtGui import QFontDatabase

import client.__main__ as entry
from client.core.storage import FAST_KDF_FOR_TESTS
from client.gui import self_test
from client.gui.self_test import OK, SELF_TEST_FLAG, run_self_test

CHECKS = (
    "qt",
    "account",
    "encryption",
    "backup",
    "pictures",
    "video",
    "sound",
    "fonts",
    "https",
    "push",
    "windows",
)


def test_self_test_passes_and_reports_every_check(qapp, tmp_path):
    report = tmp_path / "raport.txt"

    code = run_self_test(report, FAST_KDF_FOR_TESTS)

    text = report.read_text(encoding="utf-8")
    assert code == 0, text
    lines = text.splitlines()
    assert lines[-1] == OK
    assert [line.split(":")[0] for line in lines[:-1]] == [f"pass {name}" for name in CHECKS]


def test_a_broken_part_fails_the_self_test_and_names_the_part(qapp, tmp_path, monkeypatch):
    def no_certificates():
        self_test._require([], "certificate list missing")

    monkeypatch.setattr(self_test, "_https", no_certificates)
    report = tmp_path / "raport.txt"

    assert run_self_test(report, FAST_KDF_FOR_TESTS) == 1

    text = report.read_text(encoding="utf-8")
    assert text.splitlines()[-1] == "FAILED"
    assert "FAIL https" in text
    assert "certificate list missing" in text
    assert "pass windows" in text  # one broken part does not stop the other checks


def test_self_test_leaves_no_files_behind(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(self_test.tempfile, "tempdir", None)  # re-read TMPDIR
    report = tmp_path / "raport.txt"

    run_self_test(report, FAST_KDF_FOR_TESTS)

    assert [path.name for path in tmp_path.iterdir()] == ["raport.txt"]


def test_self_test_flag_runs_the_self_test_instead_of_the_app(monkeypatch):
    calls = []
    monkeypatch.setattr(self_test, "run_self_test", lambda path: calls.append(path) or 0)
    monkeypatch.setattr("client.gui.app.run", lambda argv: pytest.fail("app started"))

    assert entry.main(["necris", SELF_TEST_FLAG, "raport.txt"]) == 0
    assert [str(path) for path in calls] == ["raport.txt"]


@pytest.mark.parametrize(
    "argv",
    [["necris"], ["necris", SELF_TEST_FLAG], ["necris", "--inna-opcja", "x"]],
)
def test_without_the_self_test_flag_the_app_starts(monkeypatch, argv):
    started = []
    monkeypatch.setattr("client.gui.app.run", lambda argv: started.append(argv) or 0)
    monkeypatch.setattr(self_test, "run_self_test", lambda path: pytest.fail("self-test ran"))

    assert entry.main(argv) == 0
    assert started == [argv]


def test_no_fonts_fail_the_self_test(qapp, tmp_path, monkeypatch):
    """Stage 5 on Windows without a screen: Qt found no fonts and drew letters as empty boxes."""
    monkeypatch.setattr(QFontDatabase, "families", staticmethod(lambda *args: []))
    report = tmp_path / "raport.txt"

    assert run_self_test(report, FAST_KDF_FOR_TESTS) == 1
    assert "no fonts found" in report.read_text(encoding="utf-8")


def test_a_film_the_packed_app_cannot_play_fails_the_self_test(qapp, tmp_path, monkeypatch):
    """Without the FFmpeg plugin in the .exe, films would silently stay ordinary files."""
    monkeypatch.setattr(
        "client.gui.media_samples.SAMPLE_MP4", b"\x00\x00\x00\x20ftypisom" + b"\x00" * 52
    )
    report = tmp_path / "raport.txt"

    assert run_self_test(report, FAST_KDF_FOR_TESTS) == 1

    text = report.read_text(encoding="utf-8")
    assert "FAIL video" in text
    assert "video cannot be played" in text
    assert "pass sound" in text
