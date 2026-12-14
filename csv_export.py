"""Write all result fields, without replacing a destination with a partial CSV."""
import csv
import os
import tempfile
from pathlib import Path

def save_csv(path, rows):
    if not rows:
        raise ValueError('No benchmark results')
    fields = list(dict.fromkeys(k for row in rows for k in row))
    path = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8-sig', dir=path.parent, prefix='.ogtex-', suffix='.tmp', delete=False) as f:
            tmp = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
