"""Start Jarvis. Just type:  python run.py

Works with any Python 3.13/3.14. On the first run (or when the libraries change) it sets up .venv,
installs the libraries, then restarts itself inside .venv and hands over to main.py.
Other commands:  python run.py doctor | paths | version
"""

import sys

import setup

setup.ensure_venv()

import main  # noqa: E402  (only importable once we are inside .venv)

sys.exit(main.main())
