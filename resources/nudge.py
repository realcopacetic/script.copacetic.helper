# author: realcopacetic

"""
Run by load_profile beside the load. Kodi stops its event server on the way and waits
up to 1 s for it to look up from its port; a packet, which it drops, makes it look.
"""

import socket
import sys
import time

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as wire:
    # The services stop first, one after another, so this goes on for 3 s.
    for _ in range(60):
        wire.sendto(b"-", ("127.0.0.1", int(sys.argv[1])))
        time.sleep(0.05)
