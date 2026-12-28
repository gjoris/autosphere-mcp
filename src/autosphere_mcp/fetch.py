"""Polite HTTP access: one request at a time, >=1 s apart, cached in memory and on disk.

Everything downloaded here is untrusted data. It is only parsed as JSON,
never executed. The disk cache stores the same text; it is read back as text.

autosphere.be's robots.txt disallows /api/ and every URL with a query string,
so only plain paths are fetched (filters are path segments such as
/nl/voertuigen/belgie/renault/page/2).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

BASE_URL = "https://www.autosphere.be"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MIN_INTERVAL_S = max(1.0, float(os.environ.get("AUTOSPHERE_MIN_INTERVAL_S", "1.1")))
CACHE_TTL_S = float(os.environ.get("AUTOSPHERE_CACHE_TTL_S", "1800"))
# How old a cached page may be when the site fails (network error, 403/429, 5xx).
STALE_MAX_S = float(os.environ.get("AUTOSPHERE_STALE_MAX_S", "86400"))
MAX_BYTES = 10 * 1024 * 1024  # a list page is ~0.8 MB
MAX_CACHE_ENTRIES = 500

_DEFAULT = object()


class FetchError(RuntimeError):
    pass


def allowed_path(path: str) -> bool:
    """True for paths robots.txt allows: no query string, nothing under /api/."""
    return path.startswith("/") and not path.startswith("//") and "?" not in path and not path.startswith("/api/")


def default_cache_dir() -> Path | None:
    """AUTOSPHERE_CACHE_DIR (empty or "off" disables), else $XDG_CACHE_HOME or ~/.cache, + /autosphere-mcp."""
    env = os.environ.get("AUTOSPHERE_CACHE_DIR")
    if env is not None:
        return None if env.strip().lower() in ("", "off", "0", "none") else Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "autosphere-mcp"


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def get(self, key: str) -> tuple[float, str] | None:
        try:
            data = json.loads(self._path(key).read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("key") != key or not isinstance(data.get("text"), str):
            return None
        t = data.get("t")
        return (float(t), data["text"]) if isinstance(t, (int, float)) else None

    def put(self, key: str, text: str, now: float) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            path = self._path(key)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": key, "t": now, "text": text}), "utf-8")
            tmp.replace(path)
        except OSError:
            pass  # a cache that cannot be written is not an error

    def prune(self, max_age_s: float, now: float) -> None:
        for f in self.root.glob("*.json"):  # a missing directory yields nothing
            try:
                if now - f.stat().st_mtime > max_age_s:
                    f.unlink()
            except OSError:
                pass


class Fetcher:
    def __init__(
        self,
        base_url: str = BASE_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        cache_dir: Path | str | None | object = _DEFAULT,
    ) -> None:
        self.base_url = base_url
        self._host = httpx.URL(base_url).host
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, str]] = {}
        root = default_cache_dir() if cache_dir is _DEFAULT else cache_dir
        self.disk = DiskCache(Path(root)) if root else None  # type: ignore[arg-type]
        if self.disk:
            self.disk.prune(STALE_MAX_S, time.time())

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "nl-BE,nl;q=0.9"},
                timeout=httpx.Timeout(60.0, connect=15.0),
                follow_redirects=True,
                max_redirects=5,
                transport=self._transport,
            )
        return self._client

    def _lookup(self, key: str) -> tuple[float, str] | None:
        hit = self._cache.get(key)
        if hit is None and self.disk:
            hit = self.disk.get(key)
            if hit:
                self._remember(key, hit)
        return hit

    def _fresh(self, key: str) -> str | None:
        hit = self._lookup(key)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            return hit[1]
        return None

    def _remember(self, key: str, hit: tuple[float, str]) -> None:
        if key not in self._cache and len(self._cache) >= MAX_CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = hit

    async def get_text(self, path: str) -> str:
        if not allowed_path(path):
            raise FetchError(f"refusing {path!r}: robots.txt disallows query strings and /api/")
        key = path
        if (hit := self._fresh(key)) is not None:
            return hit
        async with self._lock:
            if (hit := self._fresh(key)) is not None:
                return hit
            try:
                text = await self._download(path)
            except FetchError as e:
                stale = None if str(e).startswith("not found") else self._lookup(key)
                if stale and time.time() - stale[0] < STALE_MAX_S:
                    return stale[1]
                raise
            now = time.time()
            self._remember(key, (now, text))
            if self.disk:
                self.disk.put(key, text, now)
            return text

    async def _download(self, path: str) -> str:
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            resp = await self._get_client().get(path)
        except httpx.HTTPError as e:
            raise FetchError(f"network error for {path}: {e}") from None
        finally:
            self._last = time.monotonic()
        if resp.url.host != self._host:
            raise FetchError(f"refusing redirect of {path} to another host ({resp.url.host})")
        if resp.status_code == 404:
            raise FetchError(f"not found: {path}")
        if resp.status_code in (403, 429):
            raise FetchError(f"HTTP {resp.status_code} for {path}: the site is rate-limiting or blocking; wait before retrying")
        if resp.status_code != 200:
            raise FetchError(f"HTTP {resp.status_code} for {path}")
        if len(resp.content) > MAX_BYTES:
            raise FetchError(f"response too large for {path}")
        return resp.text
