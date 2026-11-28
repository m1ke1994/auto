"""Load the canonical bounded page plan validator shared with the agent."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json

_PATH = Path(__file__).resolve().parents[1] / "docker" / "studio-agent" / "site_pages.py"
_SPEC = spec_from_file_location("tracknode_site_pages", _PATH)
_MODULE = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
validate_pages = _MODULE.validate_pages


def verify_built_pages(dist, pages):
    if not pages:
        return True
    try:
        if not dist or dist.is_symlink():
            return False
        path = dist / "tn-pages-contract.json"
        if path.is_symlink() or path.stat().st_size > 8192:
            return False
        if json.loads(path.read_text(encoding="utf-8")) != _MODULE.contract(pages):
            return False
        for page in _MODULE.contract(pages)["pages"]:
            entry = dist / page["file"]
            if entry.is_symlink() or not entry.is_file() or entry.stat().st_size == 0:
                return False
        return True
    except (OSError, ValueError, TypeError):
        return False
