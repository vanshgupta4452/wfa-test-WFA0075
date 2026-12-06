from pathlib import Path

DEADLINE_ISO = "2026-12-06T23:59:59+05:30"
ALLOWED_VIDEO_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "loom.com", "www.loom.com", "drive.google.com",
}
MAX_VIDEO_SECONDS = 300
REQUIRED_FILES = [
    "README.md", "STEP_SPEC.md", "touchpoints.csv", "touchpoints.md",
    "data/generate.py", ".env.example",
]
REQUIRED_DIRS = ["docs/", "src/", "tests/", "results/"]
FAKE_EMAIL_DOMAINS = {
    "example.com", "example.org", "example.net", "localhost",
    "users.noreply.github.com",
}
ROOT = Path(__file__).resolve().parents[2]
