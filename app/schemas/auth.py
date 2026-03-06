"""
Auth API schemas re-exported from shared.schemas.auth.

This keeps a single source of truth during refactor while allowing
code to depend on app.schemas.*.
"""

from shared.schemas.auth import *  # noqa: F401,F403

