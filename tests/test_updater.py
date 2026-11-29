
import pytest

from core import updater
from core.updater import (
    ReleaseInfo,
    UpdateError,
    _safe_github_url,
    check_for_update,
    download_update,
    is_newer_version,
)


class FakeResponse:
    def __init__(self, data=None, text="", status_code=200):
        self.data = data
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.data


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.requested_url = None

    def get(self, url, **kwargs):
        self.requested_url = url
        return self.response


def make_release(version="1.2.0", digest=True):
    installer_name = f"CraftLauncher-Setup-{version}.exe"

    installer = {
        "name": installer_name,
        "browser_download_url": (
            "https://github.com/miguelaz-mx/CraftLauncher/"
            f"releases/download/v{version}/{installer_name}"
        ),
    }

    if digest:
        installer["digest"] = "sha256:" + ("a" * 64)

    return {
        "tag_name": f"v{version}",
        "name": f"CraftLauncher {version}",
        "body": "Correcciones y mejoras.",
        "draft": False,
        "prerelease": False,
        "assets": [installer],
    }


def test_newer_version_detected():
    assert is_newer_version("1.2.0", "1.1.2")


def test_same_version_not_newer():
    assert not is_newer_version("1.1.2", "1.1.2")


def test_older_version_not_newer():
    assert not is_newer_version("1.0.0", "1.1.2")


def test_version_comparison_handles_different_lengths():
    assert is_newer_version("1.2.0", "1.2")
    assert not is_newer_version("1.2", "1.2.0")


def test_invalid_version_is_rejected():
    with pytest.raises(UpdateError):
        is_newer_version("latest", "1.1.2")


def test_update_found():
    session = FakeSession(FakeResponse(make_release()))

    release = check_for_update(session)

    assert isinstance(release, ReleaseInfo)
    assert release.version == "1.2.0"
    assert release.tag == "v1.2.0"
    assert release.name == "CraftLauncher 1.2.0"
    assert release.notes == "Correcciones y mejoras."
    assert release.installer_name == "CraftLauncher-Setup-1.2.0.exe"
    assert release.sha256 == "a" * 64


def test_no_update_available():
    session = FakeSession(FakeResponse(make_release("1.1.2")))

    assert check_for_update(session) is None


def test_prerelease_is_rejected():
    data = make_release()
    data["prerelease"] = True

    session = FakeSession(FakeResponse(data))

    with pytest.raises(UpdateError):
        check_for_update(session)


def test_draft_release_is_rejected():
    data = make_release()
    data["draft"] = True

    session = FakeSession(FakeResponse(data))

    with pytest.raises(UpdateError):
        check_for_update(session)


def test_missing_installer_is_rejected():
    data = make_release()
    data["assets"] = []

    session = FakeSession(FakeResponse(data))

    with pytest.raises(UpdateError):
        check_for_update(session)


def test_missing_sha256_is_rejected(monkeypatch):
    data = make_release(digest=False)

    monkeypatch.setattr(updater, "LAUNCHER_VERSION", "1.1.2")

    session = FakeSession(FakeResponse(data))

    with pytest.raises(UpdateError):
        check_for_update(session)


def test_invalid_sha256_is_rejected():
    data = make_release()
    data["assets"][0]["digest"] = "sha256:incorrect"

    session = FakeSession(FakeResponse(data))

    with pytest.raises(UpdateError):
        check_for_update(session)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/example/file.exe",
        "https://example.com/file.exe",
        "https://github.com.evil.com/file.exe",
        "file:///tmp/file.exe",
    ],
)
def test_untrusted_urls_are_rejected(url):
    assert not _safe_github_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/example/file.exe",
        "https://objects.githubusercontent.com/file.exe",
        "https://release-assets.githubusercontent.com/file.exe",
    ],
)
def test_trusted_urls_are_accepted(url):
    assert _safe_github_url(url)


def test_download_rejected_outside_windows(monkeypatch):
    monkeypatch.setattr(updater.sys, "platform", "linux")

    release = ReleaseInfo(
        version="1.2.0",
        tag="v1.2.0",
        name="CraftLauncher 1.2.0",
        notes="Test",
        installer_url="https://github.com/example/file.exe",
        installer_name="CraftLauncher-Setup-1.2.0.exe",
        sha256="a" * 64,
    )

    with pytest.raises(UpdateError, match="Windows"):
        download_update(release)
