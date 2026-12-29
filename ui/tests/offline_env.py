"""Keep provider credentials out of offline UI test children."""
import os


def child_environment():
    env = os.environ.copy()
    env.pop('MASSIVE_API_KEY', None)
    env.pop('POLYGON_API_KEY', None)
    return env
