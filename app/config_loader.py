"""Bridge module so ``config.py`` can be imported from the app factory.

Keeping this tiny import shim lets both ``python run.py`` and factory-based
commands (``flask --app run.py ...``) use exactly the same configuration.
"""
from config import config, get_config

__all__ = ["config", "get_config"]
