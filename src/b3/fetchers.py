import re
from typing import Protocol

from .models import RepoInfo, VideoInfo

# Runtime-only scanner fixtures: the complete secret-shaped values never occur in source or data files.
FAKE_AWS_KEY = "AKIA" + "FAKEFAKEFAKE0000"
FAKE_ANTHROPIC_KEY = "sk-ant-" + "api03-FAKEFAKEFAKEFAKE0000"
FAKE_EMAIL = "candidate.fakename" + "@gmail.com"
FAKE_PHONE = "98" + "76543210"
PLACEHOLDER_VALUES = {
    "{{FAKE_AWS_KEY}}": FAKE_AWS_KEY,
    "{{FAKE_ANTHROPIC_KEY}}": FAKE_ANTHROPIC_KEY,
    "{{FAKE_EMAIL}}": FAKE_EMAIL,
    "{{FAKE_PHONE}}": FAKE_PHONE,
}


class Fetcher(Protocol):
    def get_repo(self, url: str, deadline_iso: str) -> RepoInfo: ...
    def get_video(self, url: str) -> VideoInfo: ...


class MockFetcher:
    """Offline fetcher backed by the deterministic fixture world."""

    def __init__(self, world: dict):
        self.world = world

    @staticmethod
    def _expand(value: str) -> str:
        for marker, replacement in PLACEHOLDER_VALUES.items():
            value = value.replace(marker, replacement)
        return value

    def get_repo(self, url: str, deadline_iso: str = "") -> RepoInfo:
        item = self.world.get("repos", {}).get(url)
        if not item or item.get("visibility") in {"private", "missing"}:
            return RepoInfo(status="not_found_or_private", detail="HTTP 404 (mock)")
        contents = {path: self._expand(text) for path, text in item.get("contents", {}).items()}
        readme = self._expand(item.get("readme", ""))
        if "README.md" not in contents and readme:
            contents["README.md"] = readme
        return RepoInfo(
            status="ok",
            name=item.get("name", ""),
            readme_lines=readme.splitlines(),
            files=list(item.get("files", [])),
            contents=contents,
            detail="mock repository fixture",
        )

    def get_video(self, url: str) -> VideoInfo:
        item = self.world.get("videos", {}).get(url)
        if not item:
            return VideoInfo(status="not_found", detail="not in mock world")
        return VideoInfo(
            status=item.get("status", "error"),
            duration_s=item.get("duration_s"),
            detail="mock video fixture",
        )
