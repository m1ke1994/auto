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


def read_built_page_plan(dist):
    """Recover the page plan from one immutable build, not the current Project.

    None means unavailable or inconsistent; [] means a verified single-page
    layout (including legacy single-page builds without a page contract).
    This is metadata validation, not a substitute for the artifact digest or
    the browser audit.
    """
    if dist is None:
        return None
    try:
        dist = Path(dist)
        if dist.is_symlink() or not dist.is_dir():
            return None
        index = dist / "index.html"
        if index.is_symlink() or not index.is_file() or index.stat().st_size == 0:
            return None
        path = dist / "tn-pages-contract.json"
        if path.is_symlink():
            return None
        html_files = {entry.name for entry in dist.iterdir()
                      if entry.suffix.lower() == ".html"}
        if not path.exists():
            return [] if html_files == {"index.html"} else None
        if not path.is_file() or path.stat().st_size > 8192:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
            return None
        rows = data.get("pages")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
            return None
        pages = validate_pages([{"slug": p["slug"], "title": p["title"]} for p in rows[1:]])
        expected = _MODULE.contract(pages)
        if data != expected or html_files != {p["file"] for p in expected["pages"]}:
            return None
        if not verify_built_pages(dist, pages):
            return None
        return pages
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        return None
