"""
Pytest configuration and root fixtures.
Sets fallback environment variables so tests run cleanly in any environment
without requiring actual API keys to be configured beforehand.
"""
import os
import pytest

# Ensure GEMINI_API_KEY is set in os.environ BEFORE any app/config imports occur
os.environ.setdefault("GEMINI_API_KEY", "test-key-for-unit-tests")
os.environ.setdefault("ENVIRONMENT", "test")
