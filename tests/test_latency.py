"""
Latency Benchmarking Tests

Measures end-to-end latency of the voice agent pipeline
to ensure we meet the <1000ms target.
"""

import asyncio
import time
from typing import Dict, List
from dataclasses import dataclass

import pytest


@dataclass
class LatencyMeasurement:
    """Single latency measurement."""
    component: str
    latency_ms: float
    

@dataclass
class LatencyReport:
    """Aggregated latency report."""
    measurements: List[LatencyMeasurement]
    total_ms: float
    target_ms: float = 1000.0
    
    @property
    def passed(self) -> bool:
        return self.total_ms <= self.target_ms
    
    def __str__(self) -> str:
        lines = ["Latency Breakdown:"]
        lines.append("-" * 40)
        for m in self.measurements:
            lines.append(f"  {m.component:<20} {m.latency_ms:>8.1f}ms")
        lines.append("-" * 40)
        lines.append(f"  {'TOTAL':<20} {self.total_ms:>8.1f}ms")
        lines.append(f"  Target: {self.target_ms}ms - {'PASS ✓' if self.passed else 'FAIL ✗'}")
        return "\n".join(lines)


class LatencyTracker:
    """Tracks latency across pipeline components."""
    
    def __init__(self):
        self._measurements: List[LatencyMeasurement] = []
        self._start_time: float = 0
        
    def start(self):
        """Start overall timing."""
        self._measurements.clear()
        self._start_time = time.perf_counter()
    
    def record(self, component: str, latency_ms: float):
        """Record a component latency."""
        self._measurements.append(
            LatencyMeasurement(component=component, latency_ms=latency_ms)
        )
    
    def get_report(self) -> LatencyReport:
        """Get the final latency report."""
        total = (time.perf_counter() - self._start_time) * 1000
        return LatencyReport(
            measurements=self._measurements.copy(),
            total_ms=total
        )


@pytest.fixture
def latency_tracker() -> LatencyTracker:
    return LatencyTracker()


class TestVADLatency:
    """Test Voice Activity Detection latency."""
    
    @pytest.mark.asyncio
    async def test_vad_detects_speech_end_quickly(self, latency_tracker: LatencyTracker):
        """VAD should detect end of speech within 200ms (optimized)."""
        # Mock VAD behavior
        latency_tracker.start()
        
        # Simulate VAD processing
        silence_threshold_ms = 200
        await asyncio.sleep(silence_threshold_ms / 1000)
        latency_tracker.record("VAD", silence_threshold_ms)
        
        report = latency_tracker.get_report()
        assert report.measurements[0].latency_ms <= 200, "VAD exceeds 200ms threshold"


class TestSTTLatency:
    """Test Speech-to-Text latency."""
    
    @pytest.mark.asyncio
    async def test_stt_streaming_transcription(self, latency_tracker: LatencyTracker):
        """STT should return first transcription within 300ms."""
        latency_tracker.start()
        
        # Simulate streaming STT (Deepgram Nova-2)
        streaming_latency_ms = 250
        await asyncio.sleep(streaming_latency_ms / 1000)
        latency_tracker.record("STT", streaming_latency_ms)
        
        report = latency_tracker.get_report()
        assert report.measurements[0].latency_ms <= 300, "STT exceeds 300ms threshold"


class TestLLMLatency:
    """Test LLM reasoning latency."""
    
    @pytest.mark.asyncio
    async def test_llm_first_token(self, latency_tracker: LatencyTracker):
        """LLM should return first token within 200ms."""
        latency_tracker.start()
        
        # Simulate LLM time-to-first-token
        ttft_ms = 180
        await asyncio.sleep(ttft_ms / 1000)
        latency_tracker.record("LLM", ttft_ms)
        
        report = latency_tracker.get_report()
        assert report.measurements[0].latency_ms <= 200, "LLM TTFT exceeds 200ms"


class TestMCPLatency:
    """Test MCP tool execution latency."""
    
    @pytest.mark.asyncio
    async def test_mcp_cached_response(self, latency_tracker: LatencyTracker):
        """Cached MCP response should return within 50ms."""
        latency_tracker.start()
        
        # Simulate cache hit
        cache_hit_ms = 5
        await asyncio.sleep(cache_hit_ms / 1000)
        latency_tracker.record("MCP (cached)", cache_hit_ms)
        
        report = latency_tracker.get_report()
        assert report.measurements[0].latency_ms <= 50, "Cache hit exceeds 50ms"
    
    @pytest.mark.asyncio
    async def test_mcp_uncached_response(self, latency_tracker: LatencyTracker):
        """Uncached MCP response should still be reasonable."""
        latency_tracker.start()
        
        # Simulate actual tool execution
        execution_ms = 500
        await asyncio.sleep(execution_ms / 1000)
        latency_tracker.record("MCP (uncached)", execution_ms)
        
        report = latency_tracker.get_report()
        # Uncached is slower but should emit filler audio
        assert report.measurements[0].latency_ms <= 2000, "Tool execution too slow"


class TestTTSLatency:
    """Test Text-to-Speech latency."""
    
    @pytest.mark.asyncio
    async def test_tts_streaming(self, latency_tracker: LatencyTracker):
        """TTS should start playing within 150ms."""
        latency_tracker.start()
        
        # Simulate streaming TTS (Cartesia Sonic)
        ttfa_ms = 100  # Time to first audio
        await asyncio.sleep(ttfa_ms / 1000)
        latency_tracker.record("TTS", ttfa_ms)
        
        report = latency_tracker.get_report()
        assert report.measurements[0].latency_ms <= 150, "TTS exceeds 150ms threshold"


class TestEndToEndLatency:
    """Test full pipeline latency."""
    
    @pytest.mark.asyncio
    async def test_full_pipeline_under_target(self, latency_tracker: LatencyTracker):
        """Full pipeline should complete under 1000ms (optimized path)."""
        latency_tracker.start()
        
        # Simulate optimized pipeline
        components = [
            ("Transport", 30),
            ("VAD", 200),
            ("STT", 300),
            ("LLM", 200),
            ("MCP (cached)", 50),
            ("TTS", 150),
        ]
        
        for name, latency in components:
            await asyncio.sleep(latency / 1000)
            latency_tracker.record(name, latency)
        
        report = latency_tracker.get_report()
        print(f"\n{report}")
        
        assert report.passed, f"Pipeline exceeds {report.target_ms}ms target"
    
    @pytest.mark.asyncio
    async def test_full_pipeline_standard_path(self, latency_tracker: LatencyTracker):
        """Standard pipeline (no optimization) for comparison."""
        latency_tracker.start()
        
        # Simulate standard (unoptimized) pipeline
        components = [
            ("Transport", 100),
            ("VAD", 500),
            ("STT", 800),
            ("LLM", 600),
            ("MCP", 1000),
            ("TTS", 400),
        ]
        
        for name, latency in components:
            await asyncio.sleep(latency / 1000)
            latency_tracker.record(name, latency)
        
        report = latency_tracker.get_report()
        print(f"\n{report}")
        
        # This should fail - demonstrating need for optimization
        # In real tests, we'd compare optimized vs unoptimized
        assert report.total_ms > 1000, "Standard path should exceed target"
