import os
import tempfile
from pathlib import Path

os.environ.setdefault("PRINT_CHECK_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
