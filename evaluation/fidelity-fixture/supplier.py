import json
import os
import tempfile
from pathlib import Path
from threading import Lock


_writer_lock = Lock()


def append_receipt(path, receipt):
    path = Path(path)
    with _writer_lock:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        rows.append(receipt)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            json.dump(rows, stream)
            next_path = stream.name
        os.replace(next_path, path)
