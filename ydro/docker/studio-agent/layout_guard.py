"""Deterministic structural CSS, applied to exports and legacy build inputs.

Keep CSS in a reserved file, not in agent-controlled style.css. The contract
does not hide overflow, reduce audit thresholds, or change content/assets.
"""
from pathlib import Path

CSS_PATH = "src/tn-layout.css"
IMPORT = "import './tn-layout.css';"
ENTRIES = ("src/main.js", "src/tn-page-main.js")
CONTRACT = "public/tn-commercial-contract.json"


def entry_with_guard(source):
    # Remove prior exact import before appending, so repeated builds are stable.
    lines = [line for line in source.splitlines() if line.strip() != IMPORT]
    return "\n".join(lines).rstrip() + "\n" + IMPORT + "\n"


def normalize_bundle(files):
    """Update an in-memory trusted export; preserve generated source bytes."""
    if CONTRACT not in files:
        return files
    if ENTRIES[0] not in files:
        raise ValueError("Commercial source missing trusted entrypoint")
    result = dict(files)
    binary = isinstance(files[ENTRIES[0]], bytes)
    css = Path(__file__).with_name("tn-layout.css").read_bytes()
    result[CSS_PATH] = css if binary else css.decode("utf-8")
    for name in ENTRIES:
        if name not in files:
            continue
        old = files[name]
        text = old.decode("utf-8-sig") if isinstance(old, bytes) else old
        new = entry_with_guard(text)
        result[name] = new.encode("utf-8") if isinstance(old, bytes) else new
    return result


def normalize_directory(root):
    root = Path(root)
    if not (root / CONTRACT).is_file():
        return False
    paths = [root / p for p in (*ENTRIES, CSS_PATH)]
    if (root / "src").is_symlink() or any(p.is_symlink() for p in paths):
        raise ValueError("Unsafe layout entry")
    files = {CONTRACT: b"{}"}
    for name in ENTRIES:
        path = root / name
        if path.is_file():
            files[name] = path.read_bytes()
    result = normalize_bundle(files)
    for name in (*ENTRIES, CSS_PATH):
        if name in result:
            path = root / name
            if not path.is_file() or path.read_bytes() != result[name]:
                path.write_bytes(result[name])
    return True
