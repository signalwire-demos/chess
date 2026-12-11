import os
import sys
import tempfile
from pathlib import Path

# app.py opens its SQLite file at import; keep tests off /tmp/chess.db.
os.environ.setdefault("CHESS_DB", os.path.join(tempfile.mkdtemp(), "chess-test.db"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
