import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATA_DIR", _tmp)
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("SCHEDULER_ENABLED", "false")
