"""Pytest test fixtures for PrepAI (Django)."""

import pytest
from django.test import Client

from core.models import User


@pytest.fixture
def test_user(db):
    """Create a sample user."""
    return User.objects.create_user(
        email="testuser@example.com",
        password="password123",
        full_name="Test Candidate",
        target_role="Software Engineer",
    )


@pytest.fixture
def auth_client(test_user):
    """Authenticated Django test client (separate from anonymous client)."""
    auth = Client()
    auth.force_login(test_user)
    return auth
