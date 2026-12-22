"""Tests for observability enhancements."""

from __future__ import annotations

from rugmunchbot.observability import (
    record_error,
    record_job,
    record_rag_index,
    record_webhook_delivery,
    record_webhook_event,
)


class TestWebhookDeliveryRecording:
    """Tests for record_webhook_delivery - verify no exceptions and return value."""

    def test_record_successful_delivery(self):
        # Record delivery - should not raise and returns None
        result = record_webhook_delivery(success=True, attempts=1, latency_ms=50.0)
        assert result is None

    def test_record_failed_delivery(self):
        result = record_webhook_delivery(success=False, attempts=3, latency_ms=100.0)
        assert result is None

    def test_record_delivery_with_high_attempts(self):
        result = record_webhook_delivery(success=False, attempts=10, latency_ms=500.0)
        # Attempts should be capped at 5 internally
        assert result is None


class TestRagIndexRecording:
    """Tests for record_rag_index - verify no exceptions and return value."""

    def test_record_successful_index(self):
        result = record_rag_index(success=True, source="scan_v1", latency_ms=25.0)
        assert result is None

    def test_record_failed_index(self):
        result = record_rag_index(success=False, source="news", latency_ms=100.0)
        assert result is None

    def test_record_index_various_sources(self):
        for source in ["scan_v1", "scan_v2", "sentinel", "news", "deepscan"]:
            result = record_rag_index(success=True, source=source, latency_ms=50.0)
            assert result is None


class TestExistingObservability:
    """Tests for existing observability functions - verify no exceptions and return value."""

    def test_record_webhook_event(self):
        result = record_webhook_event("price_change")
        assert result is None

    def test_record_job(self):
        result = record_job("test_job")
        assert result is None

    def test_record_error(self):
        result = record_error("test_error", "Something went wrong")
        assert result is None
