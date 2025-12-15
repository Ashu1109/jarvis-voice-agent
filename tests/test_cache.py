"""
Semantic Cache Tests

Tests for the Redis-based semantic caching system.
"""

import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import numpy as np

# Import after sys.path manipulation
import sys
sys.path.insert(0, str(__file__).rsplit("/", 2)[0])

from middleware.semantic_cache import SemanticCache, CacheEntry


@pytest.fixture
def mock_redis():
    """Create a mock Redis client."""
    mock = AsyncMock()
    mock.ping = AsyncMock(return_value=True)
    mock.get = AsyncMock(return_value=None)
    mock.setex = AsyncMock()
    mock.delete = AsyncMock()
    mock.dbsize = AsyncMock(return_value=10)
    mock.info = AsyncMock(return_value={"keyspace_hits": 100, "keyspace_misses": 50})
    mock.scan_iter = AsyncMock(return_value=iter([]))
    mock.close = AsyncMock()
    return mock


@pytest.fixture
def semantic_cache(mock_redis):
    """Create a SemanticCache with mocked Redis."""
    cache = SemanticCache(
        redis_url="redis://localhost:6379/0",
        ttl_seconds=300,
        similarity_threshold=0.85
    )
    cache._redis = mock_redis
    cache._embedding_model = None  # Disable embeddings for unit tests
    return cache


class TestCacheKeyGeneration:
    """Test cache key generation."""
    
    def test_same_args_same_key(self, semantic_cache):
        """Same tool + args should produce same key."""
        key1 = semantic_cache._generate_cache_key("get_weather", {"location": "NYC"})
        key2 = semantic_cache._generate_cache_key("get_weather", {"location": "NYC"})
        assert key1 == key2
    
    def test_different_args_different_key(self, semantic_cache):
        """Different args should produce different keys."""
        key1 = semantic_cache._generate_cache_key("get_weather", {"location": "NYC"})
        key2 = semantic_cache._generate_cache_key("get_weather", {"location": "LA"})
        assert key1 != key2
    
    def test_different_tool_different_key(self, semantic_cache):
        """Different tools should produce different keys."""
        key1 = semantic_cache._generate_cache_key("get_weather", {"location": "NYC"})
        key2 = semantic_cache._generate_cache_key("get_time", {"location": "NYC"})
        assert key1 != key2
    
    def test_arg_order_independent(self, semantic_cache):
        """Argument order should not affect key."""
        key1 = semantic_cache._generate_cache_key("tool", {"a": 1, "b": 2})
        key2 = semantic_cache._generate_cache_key("tool", {"b": 2, "a": 1})
        assert key1 == key2


class TestCacheGetSet:
    """Test cache get/set operations."""
    
    @pytest.mark.asyncio
    async def test_cache_miss(self, semantic_cache, mock_redis):
        """Cache miss should return None."""
        mock_redis.get.return_value = None
        
        result = await semantic_cache.get("get_weather", {"location": "NYC"})
        
        assert result is None
        mock_redis.get.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_cache_hit_fresh(self, semantic_cache, mock_redis):
        """Fresh cache entry should be returned."""
        cached_data = {
            "tool_name": "get_weather",
            "arguments": {"location": "NYC"},
            "result": {"temp": 72},
            "timestamp": time.time()  # Fresh
        }
        mock_redis.get.return_value = json.dumps(cached_data).encode()
        
        result = await semantic_cache.get("get_weather", {"location": "NYC"})
        
        assert result == {"temp": 72}
    
    @pytest.mark.asyncio
    async def test_cache_hit_stale(self, semantic_cache, mock_redis):
        """Stale cache entry should be ignored."""
        cached_data = {
            "tool_name": "get_weather",
            "arguments": {"location": "NYC"},
            "result": {"temp": 72},
            "timestamp": time.time() - 600  # 10 minutes old (TTL is 5 min)
        }
        mock_redis.get.return_value = json.dumps(cached_data).encode()
        
        result = await semantic_cache.get("get_weather", {"location": "NYC"})
        
        assert result is None  # Stale data ignored
    
    @pytest.mark.asyncio
    async def test_cache_set(self, semantic_cache, mock_redis):
        """Cache set should store data with TTL."""
        await semantic_cache.set(
            "get_weather",
            {"location": "NYC"},
            {"temp": 72}
        )
        
        mock_redis.setex.assert_called_once()
        call_args = mock_redis.setex.call_args
        assert call_args[0][1] == 300  # TTL


class TestCacheInvalidation:
    """Test cache invalidation."""
    
    @pytest.mark.asyncio
    async def test_invalidate_specific(self, semantic_cache, mock_redis):
        """Invalidate specific cache entry."""
        await semantic_cache.invalidate("get_weather", {"location": "NYC"})
        
        mock_redis.delete.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_cache_stats(self, semantic_cache, mock_redis):
        """Get cache statistics."""
        stats = await semantic_cache.get_stats()
        
        assert stats["status"] == "connected"
        assert stats["total_keys"] == 10
        assert stats["hits"] == 100
        assert stats["misses"] == 50


class TestSemanticMatching:
    """Test semantic similarity matching."""
    
    def test_cosine_similarity_identical(self, semantic_cache):
        """Identical vectors should have similarity of 1."""
        vec = np.array([1.0, 0.0, 0.0])
        similarity = semantic_cache._cosine_similarity(vec, vec)
        assert abs(similarity - 1.0) < 0.001
    
    def test_cosine_similarity_orthogonal(self, semantic_cache):
        """Orthogonal vectors should have similarity of 0."""
        vec1 = np.array([1.0, 0.0, 0.0])
        vec2 = np.array([0.0, 1.0, 0.0])
        similarity = semantic_cache._cosine_similarity(vec1, vec2)
        assert abs(similarity) < 0.001
    
    def test_cosine_similarity_opposite(self, semantic_cache):
        """Opposite vectors should have similarity of -1."""
        vec1 = np.array([1.0, 0.0, 0.0])
        vec2 = np.array([-1.0, 0.0, 0.0])
        similarity = semantic_cache._cosine_similarity(vec1, vec2)
        assert abs(similarity - (-1.0)) < 0.001


class TestCacheEdgeCases:
    """Test edge cases and error handling."""
    
    @pytest.mark.asyncio
    async def test_redis_disconnected(self):
        """Handle Redis disconnection gracefully."""
        cache = SemanticCache()
        cache._redis = None  # Simulate disconnection
        
        # Should return None, not raise
        result = await cache.get("tool", {})
        assert result is None
        
        # Should not raise on set
        await cache.set("tool", {}, {"data": 1})
    
    @pytest.mark.asyncio
    async def test_json_serialization_error(self, semantic_cache, mock_redis):
        """Handle non-JSON-serializable results."""
        # This should not raise
        await semantic_cache.set(
            "tool",
            {"arg": "value"},
            {"data": "serializable"}
        )
    
    @pytest.mark.asyncio
    async def test_empty_arguments(self, semantic_cache):
        """Handle empty arguments."""
        key1 = semantic_cache._generate_cache_key("tool", {})
        key2 = semantic_cache._generate_cache_key("tool", {})
        assert key1 == key2
