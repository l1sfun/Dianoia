"""Research Preview portability adapter.

Only the original study's JSON file I/O and SHA-256 helpers are required.
The frozen symbolic solver and study scripts are unchanged.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read(path):
    return json.loads(Path(path).read_text())

def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
