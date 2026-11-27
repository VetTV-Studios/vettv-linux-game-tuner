"""ProtonDB cache, live parse, and graceful offline fallback."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from linux_game_tuner.protondb import ProtonDBClient, ProtonDBSummary, parse_summary_payload


PLATINUM = {
    "bestReportedTier": "platinum",
    "confidence": "strong",
    "score": 0.91,
    "tier": "platinum",
    "total": 1234,
    "trendingTier": "gold",
}


class ProtonDBTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lgt-pdb-")
        self.cache = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_parse_summary_and_pending_fallback(self) -> None:
        summary = parse_summary_payload("1", PLATINUM, source="live", cached_at="t", status=200)
        self.assertEqual(summary.tier, "platinum")
        self.assertEqual(summary.trending_tier, "gold")
        self.assertEqual(summary.total, 1234)
        pending = parse_summary_payload(
            "2",
            {"tier": "pending", "provisionalTier": "silver", "confidence": "inadequate", "total": 2},
            source="live",
            cached_at="t",
            status=200,
        )
        self.assertEqual(pending.tier, "pending")
        self.assertEqual(pending.effective_tier, "silver")

    def test_live_fetch_is_cached(self) -> None:
        calls = {"n": 0}

        def fetcher(url: str) -> tuple[int, str]:
            calls["n"] += 1
            self.assertIn("/summaries/292030.json", url)
            return 200, json.dumps(PLATINUM)

        client = ProtonDBClient(self.cache, fetcher=fetcher, ttl_seconds=86_400)
        first = client.get("292030")
        second = client.get("292030")
        self.assertEqual(first.tier, "platinum")
        self.assertEqual(first.source, "live")
        self.assertEqual(second.source, "cache")
        self.assertEqual(calls["n"], 1)
        self.assertTrue((self.cache / "292030.json").is_file())

    def test_offline_fallback_uses_cache(self) -> None:
        def fetcher(url: str) -> tuple[int, str]:
            return 200, json.dumps(PLATINUM)

        client = ProtonDBClient(self.cache, fetcher=fetcher)
        client.get("292030")

        def boom(url: str) -> tuple[int, str]:
            raise RuntimeError("network down")

        client.fetcher = boom
        offline = client.get("292030", offline=True)
        self.assertEqual(offline.tier, "platinum")
        self.assertEqual(offline.source, "offline-fallback")
        # Also when a live fetch fails.
        failed = client.get("292030", force_refresh=True)
        self.assertEqual(failed.tier, "platinum")
        self.assertEqual(failed.source, "offline-fallback")
        self.assertIn("network down", failed.error or "")

    def test_offline_cache_miss_is_unknown(self) -> None:
        client = ProtonDBClient(self.cache, fetcher=lambda url: (_ for _ in ()).throw(RuntimeError("no")))
        summary = client.get("999", offline=True)
        self.assertEqual(summary.tier, "unknown")
        self.assertEqual(summary.source, "offline-fallback")

    def test_404_is_unknown_and_cached(self) -> None:
        def fetcher(url: str) -> tuple[int, str]:
            return 404, "<html>not found</html>"

        client = ProtonDBClient(self.cache, fetcher=fetcher)
        summary = client.get("1")
        self.assertEqual(summary.tier, "unknown")
        self.assertEqual(summary.http_status, 404)
        # Cached 404 should not refetch within TTL.
        client.fetcher = lambda url: (_ for _ in ()).throw(RuntimeError("should not run"))
        cached = client.get("1")
        self.assertEqual(cached.source, "cache")

    def test_native_flag(self) -> None:
        client = ProtonDBClient(self.cache, fetcher=lambda url: (200, json.dumps(PLATINUM)))
        summary = client.get("620", native=True)
        self.assertEqual(summary.tier, "native")


if __name__ == "__main__":
    unittest.main()
