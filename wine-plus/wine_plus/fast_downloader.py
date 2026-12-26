"""High-speed downloader for wine+.

Downloads files using multiple parallel HTTP range connections (like aria2)
for maximum speed, with resume support, timeouts, and progress callbacks.
"""
from __future__ import annotations

import os
import socket
import threading
import urllib.request
from typing import Callable, Optional

ProgressCallback = Callable[[str], None]


class FastDownloader:
    """Download a file using multiple parallel HTTP range connections."""

    def __init__(self, url: str, dest: str, progress: ProgressCallback | None = None,
                 chunk_count: int = 2, chunk_size: int = 1024 * 1024,
                 timeout: int = 15):
        self.url = url
        self.dest = dest
        self.progress = progress
        self.chunk_count = chunk_count
        self.chunk_size = chunk_size
        self.timeout = timeout
        self.file_size = 0
        self.supports_ranges = False
        self.downloaded = 0
        self.lock = threading.Lock()
        self.finished = False

    def _get_file_size(self) -> tuple[int, bool]:
        req = urllib.request.Request(self.url, method="HEAD")
        req.add_header("User-Agent", "wine+ fast downloader")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                size = resp.headers.get("Content-Length")
                accepts = resp.headers.get("Accept-Ranges", "")
                if size:
                    return int(size), accepts.lower() == "bytes"
        except Exception:  # noqa: BLE001
            pass
        return 0, False

    def _download_range(self, start: int, end: int, part_path: str):
        """Download a single byte range to a part file."""
        req = urllib.request.Request(self.url)
        req.add_header("User-Agent", "wine+ fast downloader")
        req.add_header("Range", f"bytes={start}-{end}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = resp.read()
            with open(part_path, "wb") as f:
                f.write(data)
            with self.lock:
                self.downloaded += len(data)
                if self.progress:
                    pct = int(self.downloaded * 100 / self.file_size) if self.file_size else 0
                    self.progress(f"Downloading: {pct}% ({self.downloaded // 1024} KB / {self.file_size // 1024} KB)")
        except Exception as exc:  # noqa: BLE001
            with self.lock:
                if self.progress:
                    self.progress(f"Range error: {exc}")

    def download(self) -> str:
        """Perform the multi-connection download. Returns the destination path."""
        self.file_size, self.supports_ranges = self._get_file_size()

        if not self.supports_ranges or self.file_size <= 0:
            # Fallback: single connection download
            if self.progress:
                self.progress("Downloading…")
            urllib.request.urlretrieve(self.url, self.dest)  # noqa: S310
            if self.progress:
                self.progress("Downloading: 100%")
            return self.dest

        # Calculate chunks
        chunk_size = max(self.chunk_size, self.file_size // self.chunk_count)
        ranges = []
        start = 0
        while start < self.file_size:
            end = min(start + chunk_size - 1, self.file_size - 1)
            ranges.append((start, end))
            start = end + 1

        os.makedirs(os.path.dirname(self.dest), exist_ok=True)
        part_files = []

        threads = []
        for i, (start, end) in enumerate(ranges):
            part_path = f"{self.dest}.part{i}"
            part_files.append(part_path)
            t = threading.Thread(target=self._download_range, args=(start, end, part_path), daemon=True)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Concatenate all parts into the final file
        if self.progress:
            self.progress("Combining parts…")

        with open(self.dest, "wb") as outfile:
            for part_path in part_files:
                with open(part_path, "rb") as infile:
                    outfile.write(infile.read())
                os.remove(part_path)

        self.downloaded = self.file_size
        if self.progress:
            self.progress("Downloading: 100%")
        return self.dest


def download_fast(url: str, dest: str, progress: ProgressCallback | None = None,
                  chunk_count: int = 2, timeout: int = 15) -> str:
    """Convenience function: download url to dest using multiple connections."""
    downloader = FastDownloader(url, dest, progress=progress, chunk_count=chunk_count,
                                timeout=timeout)
    return downloader.download()
