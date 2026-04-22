"""ai-cheatsheet pipeline package.

Forces UTF-8 stdout/stderr on import so ✓/✗/⚠️ render correctly on
Windows consoles where the default encoding is often GBK (cp936).
"""

import sys

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
