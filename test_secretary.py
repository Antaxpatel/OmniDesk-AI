#!/usr/bin/env python3
"""
CEO Secretary Test Script
Tests the AI secretary functionality with typical executive requests
"""

import requests
import time
import json

def test_secretary_functionality():
    """Test various secretary functions"""

    base_url = "http://127.0.0.1:5000"

    # Test 1: Check if backend is running
    print("=== Testing Backend Connectivity ===")
    try:
        response = requests.get(f"{base_url}/")
        print(f"✓ Root endpoint: {response.status_code}")

        response = requests.get(f"{base_url}/models")
        print(f"✓ Models endpoint: {response.status_code}")
        models = response.json()
        print(f"  Available models: {models['models']}")

    except Exception as e:
        print(f"✗ Backend not responding: {e}")
        return False

    # Test 2: Test a secretary command
    print("\n=== Testing Secretary Command ===")
    test_commands = [
        "Check my email inbox and summarize important messages",
        "Schedule a meeting with the board tomorrow at 2 PM",
        "Research the latest trends in AI for executive briefing",
        "Create an executive summary of Q3 financial results"
    ]

    for i, command in enumerate(test_commands, 1):
        print(f"\nTest {i}: {command}")
        try:
            # Send command to execute endpoint
            data = {
                'command': command,
                'model': 'Groq',  # Use first available model
                'sid': 'test-session-123'
            }

            response = requests.post(f"{base_url}/execute", data=data)
            print(f"  Response status: {response.status_code}")
            result = response.json()
            print(f"  Result: {result.get('result', 'No result')}")

            # Wait a bit for processing
            time.sleep(2)

        except Exception as e:
            print(f"  ✗ Failed: {e}")

    print("\n=== Test Complete ===")
    return True

if __name__ == "__main__":
    test_secretary_functionality()