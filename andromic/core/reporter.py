"""Carries log, status, progress and download callbacks with secret masking."""
import re

_TOKEN_PATTERNS = (
    (re.compile(r'(--accessToken\s+)([^\s"\']+)', re.IGNORECASE), r"\1***"),
    (re.compile(r'("(?:accessToken|clientToken|password|totp|secret)"\s*:\s*")([^"]+)(")', re.IGNORECASE), r"\1***\3"),
    (re.compile(r'(Bearer\s+)([A-Za-z0-9._\-]+)', re.IGNORECASE), r"\1***"),
    (re.compile(r'(eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,})'), "***"),
)


def mask_secrets(message: str) -> str:
    """Mask access tokens, passwords and JWTs before writing to logs."""
    text = str(message or "")
    for pattern, replacement in _TOKEN_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class Reporter:
    """Carries log, status and progress callbacks so the core stays UI-agnostic."""

    def __init__(self, log=None, status=None, progress=None, download=None):
        self._log = log
        self._status = status
        self._progress = progress
        self._download = download

    def log(self, message: str) -> None:
        if self._log:
            self._log(mask_secrets(message))

    def status(self, message: str) -> None:
        if self._status:
            self._status(mask_secrets(message))

    def progress(self, done: int, total: int, label: str = "") -> None:
        if self._progress:
            self._progress(done, total, label)

    def download(self, progress) -> None:
        """Real-time download progress (see ``net.DownloadProgress``)."""
        if self._download:
            self._download(progress)
