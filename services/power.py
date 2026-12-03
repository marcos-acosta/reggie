import threading

AWAKE = threading.Event()
"""Set while the display is on, so background work can pause while it's off."""
AWAKE.set()
