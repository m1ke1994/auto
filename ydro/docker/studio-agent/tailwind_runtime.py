"""Versioned, opt-in Tailwind compiler contract for newly generated websites."""
import json
import re
from pathlib import Path

VERSION = "4.1.17"
CONTRACT_VERSION = 1
CSS_PATH = "src/tn-tailwind.css"
IMPORT = "import './tn-tailwind.css';"
COMPONENTS = ("TnContainer.vue", "TnGrid.vue", "TnDisclosure.vue")
RESERVED_FILES = {CSS_PATH, *("src/components/" + name for name in COMPONENTS)}
ENTRIES = ("src/main.js", "src/tn-page-main.js")

# Agent hints are not a security sandbox. The builder still runs offline,
# unprivileged, with no secrets and a read-only root.
DIRECTIVES = re.compile(r"@(?:import|plugin|config|source|reference|theme|utility|custom-variant|variant|tailwind|apply)\b", re.I)


def validate_generated_css(path, text):
    if path.endswith(".css"):
        styles = [text]
    elif path.endswith(".vue"):
        styles = re.findall(r"<style\b[^>]*>(.*?)</style\s*>", text, re.I | re.S)
    else:
        return
    for style in styles:
        cleaned = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
        if DIRECTIVES.search(cleaned):
            raise ValueError("Tailwind config is trusted. Use literal utility classes in Vue, normal CSS for art direction; no Tailwind directives or CSS @import.")


def enable_tailwind(bundle):
    """Only invoked for an opted-in export, after multipage entries exist."""
    result = dict(bundle)
    config = result["vite.config.js"]
    if not isinstance(config, str) or "plugins:[vue()]" not in config:
        raise ValueError("Expected trusted Vite config before Tailwind integration")
    result["vite.config.js"] = (
        "import tailwindcss from '@tailwindcss/vite';\n" +
        config.replace("plugins:[vue()]", "plugins:[vue(),tailwindcss()]", 1)
    )
    package = json.loads(result["package.json"])
    package["devDependencies"].update({"tailwindcss": VERSION, "@tailwindcss/vite": VERSION})
    result["package.json"] = json.dumps(package, indent=2)
    for name in ENTRIES:
        if name in result:
            # Unlayered artistic CSS and trusted runtime styles retain cascade
            # precedence. No global Preflight reset or important utilities.
            result[name] = IMPORT + "\n" + result[name]
    root = Path(__file__).parent
    result[CSS_PATH] = (root / "tn-tailwind.css").read_text(encoding="utf-8")
    for name in COMPONENTS:
        result["src/components/" + name] = (root / name).read_text(encoding="utf-8")
    return result
