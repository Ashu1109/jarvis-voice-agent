"""
Semantic Caching Middleware for MCP Tool Execution

Implements Redis-based caching with semantic similarity detection
to reduce MCP tool execution latency from ~2000ms to ~5ms for cache hits.
"""

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np
import redis.asyncio as redis
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("jarvis.cache")


@dataclass
class CacheEntry:
    """Represents a cached tool result."""
    tool_name: str
    arguments: Dict[str, Any]
    result: Any
    timestamp: float
    embedding: Optional[np.ndarray] = None


class SemanticCache:
    """
    Redis-based semantic cache for MCP tool results.
    
    Features:
    - Exact match caching (tool_name + args hash)
    - Semantic similarity detection for related queries
    - TTL-based freshness management
    - Temporal proximity awareness
    """
    
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        ttl_seconds: int = 300,
        similarity_threshold: float = 0.85,
        embedding_model: str = "all-MiniLM-L6-v2"
    ):
        self.redis_url = redis_url
        self.ttl_seconds = ttl_seconds
        self.similarity_threshold = similarity_threshold
        self.embedding_model_name = embedding_model
        
        self._redis: Optional[redis.Redis] = None
        self._embedding_model: Optional[SentenceTransformer] = None
        self._recent_queries: Dict[str, Tuple[float, np.ndarray]] = {}  # For temporal proximity
        
    async def initialize(self) -> None:
        """Initialize Redis connection and embedding model."""
        try:
            self._redis = redis.from_url(self.redis_url, decode_responses=False)
            await self._redis.ping()
            logger.info(f"Connected to Redis at {self.redis_url}")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}. Running without cache.")
            self._redis = None
            
        # Load embedding model in a thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        try:
            self._embedding_model = await loop.run_in_executor(
                None, SentenceTransformer, self.embedding_model_name
            )
            logger.info(f"Loaded embedding model: {self.embedding_model_name}")
        except Exception as e:
            logger.warning(f"Failed to load embedding model: {e}. Semantic matching disabled.")
            self._embedding_model = None
    
    async def close(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            
    def _generate_cache_key(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Generate a unique cache key from tool name and arguments."""
        args_str = json.dumps(arguments, sort_keys=True)
        hash_input = f"{tool_name}:{args_str}"
        return f"mcp:tool:{hashlib.sha256(hash_input.encode()).hexdigest()[:16]}"
    
    def _generate_embedding(self, text: str) -> Optional[np.ndarray]:
        """Generate embedding for semantic similarity matching."""
        if self._embedding_model is None:
            return None
        try:
            return self._embedding_model.encode(text, convert_to_numpy=True)
        except Exception as e:
            logger.warning(f"Embedding generation failed: {e}")
            return None
    
    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        """Calculate cosine similarity between two embeddings."""
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    
    async def get(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        user_query: Optional[str] = None
    ) -> Optional[Any]:
        """
        Retrieve cached result if available and fresh.
        
        Args:
            tool_name: Name of the MCP tool
            arguments: Tool arguments
            user_query: Optional user query for semantic matching
            
        Returns:
            Cached result if found and valid, None otherwise
        """
        if self._redis is None:
            return None
            
        cache_key = self._generate_cache_key(tool_name, arguments)
        
        try:
            # Try exact match first
            cached_data = await self._redis.get(cache_key)
            if cached_data:
                entry = json.loads(cached_data)
                age = time.time() - entry["timestamp"]
                if age < self.ttl_seconds:
                    logger.info(f"Cache HIT (exact): {tool_name} (age: {age:.1f}s)")
                    return entry["result"]
                else:
                    logger.debug(f"Cache STALE: {tool_name} (age: {age:.1f}s)")
                    
            # Try semantic matching if user query provided
            if user_query and self._embedding_model:
                result = await self._try_semantic_match(tool_name, user_query)
                if result is not None:
                    return result
                    
        except Exception as e:
            logger.warning(f"Cache get failed: {e}")
            
        return None
    
    async def _try_semantic_match(
        self,
        tool_name: str,
        user_query: str
    ) -> Optional[Any]:
        """
        Try to find a semantically similar recent query.
        
        Example: "What's the weather?" followed by "How about the temperature?"
        should return the cached weather result.
        """
        current_embedding = self._generate_embedding(user_query)
        if current_embedding is None:
            return None
            
        current_time = time.time()
        
        # Check recent queries for semantic similarity
        for query_key, (timestamp, embedding) in list(self._recent_queries.items()):
            # Only consider queries within temporal proximity (10 seconds)
            if current_time - timestamp > 10:
                del self._recent_queries[query_key]
                continue
                
            similarity = self._cosine_similarity(current_embedding, embedding)
            if similarity >= self.similarity_threshold:
                # Found semantically similar query, try to get its result
                cache_key = f"mcp:semantic:{query_key}"
                try:
                    cached_data = await self._redis.get(cache_key)
                    if cached_data:
                        entry = json.loads(cached_data)
                        logger.info(f"Cache HIT (semantic): similarity={similarity:.3f}")
                        return entry["result"]
                except Exception:
                    pass
                    
        # Store current query embedding for future semantic matching
        query_hash = hashlib.sha256(user_query.encode()).hexdigest()[:16]
        self._recent_queries[query_hash] = (current_time, current_embedding)
        
        return None
    
    async def set(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        result: Any,
        user_query: Optional[str] = None
    ) -> None:
        """
        Cache a tool result.
        
        Args:
            tool_name: Name of the MCP tool
            arguments: Tool arguments
            result: Tool execution result
            user_query: Optional user query for semantic indexing
        """
        if self._redis is None:
            return
            
        cache_key = self._generate_cache_key(tool_name, arguments)
        
        entry = {
            "tool_name": tool_name,
            "arguments": arguments,
            "result": result,
            "timestamp": time.time()
        }
        
        try:
            # Store exact match cache
            await self._redis.setex(
                cache_key,
                self.ttl_seconds,
                json.dumps(entry)
            )
            logger.debug(f"Cache SET: {tool_name} -> {cache_key}")
            
            # Store semantic index if query provided
            if user_query:
                query_hash = hashlib.sha256(user_query.encode()).hexdigest()[:16]
                semantic_key = f"mcp:semantic:{query_hash}"
                await self._redis.setex(
                    semantic_key,
                    self.ttl_seconds,
                    json.dumps(entry)
                )
                
        except Exception as e:
            logger.warning(f"Cache set failed: {e}")
    
    async def invalidate(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> None:
        """
        Invalidate cached result(s).
        
        Args:
            tool_name: Name of the tool to invalidate
            arguments: Optional specific arguments to invalidate (all if None)
        """
        if self._redis is None:
            return
            
        try:
            if arguments:
                cache_key = self._generate_cache_key(tool_name, arguments)
                await self._redis.delete(cache_key)
                logger.debug(f"Cache INVALIDATE: {cache_key}")
            else:
                # Invalidate all cached results for this tool
                pattern = f"mcp:tool:*"
                async for key in self._redis.scan_iter(match=pattern):
                    cached_data = await self._redis.get(key)
                    if cached_data:
                        entry = json.loads(cached_data)
                        if entry.get("tool_name") == tool_name:
                            await self._redis.delete(key)
                            logger.debug(f"Cache INVALIDATE: {key}")
        except Exception as e:
            logger.warning(f"Cache invalidate failed: {e}")
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        if self._redis is None:
            return {"status": "disconnected"}
            
        try:
            info = await self._redis.info("stats")
            keys = await self._redis.dbsize()
            return {
                "status": "connected",
                "total_keys": keys,
                "hits": info.get("keyspace_hits", 0),
                "misses": info.get("keyspace_misses", 0),
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}


# Global cache instance
semantic_cache = SemanticCache()
