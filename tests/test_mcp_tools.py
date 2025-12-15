#!/usr/bin/env python3
"""
Test script for Jarvis MCP Server tools.
Run from within the jarvis-voice-agent directory.
"""

import asyncio
import json
import sys

# Add parent to path
sys.path.insert(0, '.')

async def test_tools():
    """Test the MCP server tools directly."""
    from mcp_server.server import (
        _get_weather, 
        _get_time, 
        _search, 
        _get_calendar,
        _set_reminder,
        _get_system_status,
        list_tools
    )
    
    print("=" * 60)
    print("Testing Jarvis MCP Server Tools")
    print("=" * 60)
    
    # Test 1: List available tools
    print("\n📋 Available Tools:")
    tools = await list_tools()
    for tool in tools:
        print(f"  • {tool.name}: {tool.description}")
    
    # Test 2: Get Weather
    print("\n🌤️  Testing get_weather:")
    weather = await _get_weather({"location": "New York", "units": "celsius"})
    print(f"  Result: {json.dumps(weather, indent=2)}")
    
    # Test 3: Get Time
    print("\n⏰ Testing get_time:")
    time = await _get_time({"timezone": "UTC"})
    print(f"  Result: {json.dumps(time, indent=2)}")
    
    # Test 4: Search
    print("\n🔍 Testing search:")
    search_result = await _search({"query": "Python programming", "max_results": 3})
    print(f"  Query: {search_result['query']}")
    print(f"  Results: {len(search_result['results'])} items")
    
    # Test 5: Get Calendar
    print("\n📅 Testing get_calendar:")
    calendar = await _get_calendar({"days": 7})
    print(f"  Period: {calendar['period']}")
    print(f"  Events: {calendar['event_count']}")
    
    # Test 6: Set Reminder
    print("\n⏲️  Testing set_reminder:")
    reminder = await _set_reminder({"message": "Test reminder", "time": "2024-12-15T10:00:00"})
    print(f"  Success: {reminder['success']}")
    print(f"  Reminder ID: {reminder['reminder_id']}")
    
    # Test 7: System Status
    print("\n💻 Testing get_system_status:")
    status = await _get_system_status({})
    print(f"  Status: {status['status']}")
    print(f"  Tools Available: {status['tools_available']}")
    
    print("\n" + "=" * 60)
    print("✅ All tools tested successfully!")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(test_tools())
