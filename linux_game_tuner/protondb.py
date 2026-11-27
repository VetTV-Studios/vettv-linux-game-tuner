"""ProtonDB summary client with a local JSON disk cache and offline fallback."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

SUMMARY_URL = "https://www.protondb.com/api/v1/reports/summaries/{appid}.json"
USER_AGENT = "VetTV-LinuxGameTuner/0.1 (+https://vettv.studio; local prototype)"

Tier = Literal["platinum", "gold", "silver", "bronze", "borked", "native", "pending", "unknown"]
VALID_TIERS = {"platinum", "gold", "silver", "bronze", "borked", "native", "pending", "unknown"}

Fetcher = Callable[[str], tuple[int, str]]


@dataclass
class ProtonDBSummary:
    appid: str
    tier: str
    trending_tier: str | None = None
    best_reported_tier: str | None = None
    provisional_tier: str | None = None
    confidence: str | None = None
    score: float | None = None
    total: int | None = None
    source: str = "live"  # live, cache, offline-fallback, none, native
    cached_at: str | None = None
    http_status: int | None = None
    error: str | None = None
    url: str = ""

    @property
    def effective_tier(self) -> str:
        if self.tier == "pending" and self.provisional_tier:
            return self.provisional_tier
        return self.tier or "unknown"

    def to_dict(self) -> dict:
        return {
            "appid": self.appid,
            "tier": self.tier,
            "trending_tier": self.trending_tier,
            "best_reported_tier": self.best_reported_tier,
            "provisional_tier": self.provisional_tier,
            "confidence": self.confidence,
            "score": self.score,
            "total": self.total,
            "source": self.source,
            "cached_at": self.cached_at,
            "http_status": self.http_status,
            "error": self.error,
            "url": self.url,
        }


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_tier(value: object, default: str = "unknown") -> str:
    if not isinstance(value, str):
        return default
    lowered = value.strip().lower()
    return lowered if lowered in VALID_TIERS else default


def parse_summary_payload(appid: str, payload: dict, *, source: str, cached_at: str | None, status: int) -> ProtonDBSummary:
    tier = normalize_tier(payload.get("tier"), "unknown")
    provisional = normalize_tier(payload.get("provisionalTier"), "") or None
    if provisional == "unknown":
        provisional = None
    return ProtonDBSummary(
        appid=str(appid),
        tier=tier,
        trending_tier=normalize_tier(payload.get("trendingTier"), "") or None,
        best_reported_tier=normalize_tier(payload.get("bestReportedTier"), "") or None,
        provisional_tier=provisional,
        confidence=str(payload["confidence"]) if payload.get("confidence") is not None else None,
        score=float(payload["score"]) if payload.get("score") is not None else None,
        total=int(payload["total"]) if payload.get("total") is not None else None,
        source=source,
        cached_at=cached_at,
        http_status=status,
        url=SUMMARY_URL.format(appid=appid),
    )


def default_fetcher(url: str, timeout: float = 8.0) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return int(response.status), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return int(exc.code), body


class ProtonDBClient:
    def __init__(
        self,
        cache_dir: Path,
        *,
        fetcher: Fetcher | None = None,
        ttl_seconds: int = 86_400,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.fetcher = fetcher or default_fetcher
        self.ttl_seconds = ttl_seconds

    def cache_path(self, appid: str) -> Path:
        safe = "".join(ch for ch in str(appid) if ch.isdigit()) or "unknown"
        return self.cache_dir / f"{safe}.json"

    def _read_cache(self, appid: str) -> dict | None:
        path = self.cache_path(appid)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def _write_cache(self, appid: str, record: dict) -> None:
        path = self.cache_path(appid)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    def get(
        self,
        appid: str,
        *,
        offline: bool = False,
        native: bool = False,
        force_refresh: bool = False,
    ) -> ProtonDBSummary:
        if native and not appid:
            return ProtonDBSummary(appid="", tier="native", source="native")
        if not appid:
            return ProtonDBSummary(appid="", tier="unknown", source="none", error="no Steam appid")

        url = SUMMARY_URL.format(appid=appid)
        cached = self._read_cache(appid)

        if offline:
            if cached and cached.get("summary"):
                summary = parse_summary_payload(
                    appid,
                    cached["summary"],
                    source="offline-fallback",
                    cached_at=cached.get("cached_at"),
                    status=int(cached.get("http_status") or 200),
                )
                if native:
                    summary.tier = "native"
                    summary.source = "native+cache"
                return summary
            if native:
                return ProtonDBSummary(appid=str(appid), tier="native", source="native", url=url)
            return ProtonDBSummary(
                appid=str(appid),
                tier="unknown",
                source="offline-fallback",
                error="cache miss while offline",
                url=url,
            )

        if cached and not force_refresh and not _cache_expired(cached, self.ttl_seconds):
            if cached.get("summary"):
                summary = parse_summary_payload(
                    appid,
                    cached["summary"],
                    source="cache",
                    cached_at=cached.get("cached_at"),
                    status=int(cached.get("http_status") or 200),
                )
                if native:
                    summary.tier = "native"
                    summary.source = "native+cache"
                return summary

        try:
            status, body = self.fetcher(url)
        except Exception as exc:  # network down — fall back to cache
            if cached and cached.get("summary"):
                summary = parse_summary_payload(
                    appid,
                    cached["summary"],
                    source="offline-fallback",
                    cached_at=cached.get("cached_at"),
                    status=int(cached.get("http_status") or 0),
                )
                summary.error = f"fetch failed: {exc}"
                return summary
            return ProtonDBSummary(
                appid=str(appid),
                tier="native" if native else "unknown",
                source="offline-fallback" if not native else "native",
                error=f"fetch failed: {exc}",
                url=url,
            )

        if status == 200:
            try:
                payload = json.loads(body)
            except json.JSONDecodeError as exc:
                if cached and cached.get("summary"):
                    summary = parse_summary_payload(
                        appid, cached["summary"], source="offline-fallback",
                        cached_at=cached.get("cached_at"), status=int(cached.get("http_status") or 0),
                    )
                    summary.error = f"invalid JSON: {exc}"
                    return summary
                return ProtonDBSummary(appid=str(appid), tier="unknown", source="live", error="invalid JSON", http_status=status, url=url)
            if not isinstance(payload, dict):
                return ProtonDBSummary(appid=str(appid), tier="unknown", source="live", error="unexpected JSON", http_status=status, url=url)
            record = {"cached_at": _now(), "http_status": 200, "summary": payload, "url": url}
            self._write_cache(appid, record)
            summary = parse_summary_payload(appid, payload, source="live", cached_at=record["cached_at"], status=200)
            if native:
                summary.tier = "native"
                summary.source = "native+live"
            return summary

        if status == 404:
            payload = {"tier": "unknown", "total": 0, "confidence": None}
            record = {"cached_at": _now(), "http_status": 404, "summary": payload, "url": url}
            self._write_cache(appid, record)
            if native:
                return ProtonDBSummary(appid=str(appid), tier="native", source="native", http_status=404, url=url, total=0)
            return ProtonDBSummary(appid=str(appid), tier="unknown", source="live", http_status=404, url=url, total=0, error="no ProtonDB reports")

        if cached and cached.get("summary"):
            summary = parse_summary_payload(
                appid, cached["summary"], source="offline-fallback",
                cached_at=cached.get("cached_at"), status=int(cached.get("http_status") or 0),
            )
            summary.error = f"HTTP {status}"
            return summary
        return ProtonDBSummary(
            appid=str(appid),
            tier="unknown",
            source="live",
            http_status=status,
            error=f"HTTP {status}",
            url=url,
        )


def _cache_expired(record: dict, ttl_seconds: int) -> bool:
    if ttl_seconds <= 0:
        return False
    stamp = record.get("cached_at")
    if not isinstance(stamp, str):
        return True
    try:
        cached = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    age = (datetime.now(timezone.utc) - cached).total_seconds()
    return age > ttl_seconds
