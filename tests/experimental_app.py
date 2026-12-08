"""Fixture-only API process for Playwright."""

from datafinder.api import create_app
from tests.fake_encoder import FixtureEncoder

app = create_app(encoder=FixtureEncoder())
