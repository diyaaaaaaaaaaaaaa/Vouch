"""The .env file is read however Windows tools saved it."""

import codecs
import os

import pytest

from vouch.hub.config import load_env_file

TEXT = "VOUCH_TEST_FIRST=alpha\r\nVOUCH_TEST_SECOND=\"two words\"\r\nVOUCH_TEST_THIRD='three'\r\n"
NAMES = ("VOUCH_TEST_FIRST", "VOUCH_TEST_SECOND", "VOUCH_TEST_THIRD")


@pytest.fixture
def clean_environment(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    yield
    for name in NAMES:
        os.environ.pop(name, None)


@pytest.mark.parametrize("raw", [
    TEXT.encode("utf-8"),
    codecs.BOM_UTF8 + TEXT.encode("utf-8"),
    TEXT.encode("utf-16"),  # what Windows PowerShell's ">" writes
    codecs.BOM_UTF16_BE + TEXT.encode("utf-16-be"),
    TEXT.encode("utf-16-le"),  # no byte order mark
])
def test_env_file_encodings_and_quotes(tmp_path, clean_environment, raw):
    path = tmp_path / ".env"
    path.write_bytes(raw)
    load_env_file(path)
    assert [os.environ.get(name) for name in NAMES] == ["alpha", "two words", "three"]


def test_an_unreadable_env_file_does_not_show_its_contents(tmp_path):
    path = tmp_path / ".env"
    path.write_bytes(b"KEY=secret\xff")
    with pytest.raises(SystemExit) as stopped:
        load_env_file(path)
    assert "secret" not in str(stopped.value) and stopped.value.__suppress_context__
