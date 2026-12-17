import os

# The existing tests cover every feature, including the ones the MVP demo hides.
os.environ.setdefault("ISHARA_FULL", "1")
# No network in tests: the hazard lookup uses the stored copy.
os.environ.setdefault("ISHARA_LIVE_TOOLS", "0")
