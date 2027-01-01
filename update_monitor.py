#!/usr/bin/env python3
"""update_monitor.py - entry point. The implementation lives in the umon/ package:

  umon/monitors/    what is watched (apt, dnf, system reboot, github, docker)
  umon/notifiers/   how the user is told (pushover)
  umon/storage/     database backends behind one interface (SQLite by default)
  umon/service.py   runs monitors, stores findings, notifies
  umon/app.py       builds the above from the config file
  umon/cli.py       command-line commands

Run from this folder, or install by copying this file and the umon/ folder
into the same directory (e.g. /usr/local/bin/).
"""

import sys

from umon.cli import main

if __name__ == "__main__":
    sys.exit(main())
