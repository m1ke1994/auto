"""Recover existing source without an AI request, network or new assets."""
import argparse
import json
from pathlib import Path
import zipfile

from block_edit import read_archive, apply_hero_film
from media import MediaLibrary
from models3d import ModelLibrary
from repair_input import restore
from site_store import SiteStore
from layout_guard import normalize_bundle

RUNTIME_FILES = {
    "src/cinematic-motion.js": "cinematic-motion.js",
    "src/components/CinemaModel.vue": "CinemaModel.vue",
}


def recover_checkpoint(source, output, profile):
    """Only complete, strictly validated checkpoints can become build inputs."""
    store = SiteStore(MediaLibrary(""), ModelLibrary())
    info = restore(store, source, allow_checkpoint=True)
    if info.get("checkpoint") is not True or info.get("profile") != profile:
        raise ValueError("Expected checkpoint matching the original profile.")
    store.profile = profile
    issues = store.source_issues(profile)
    if issues:
        raise ValueError("Incomplete checkpoint: " + " | ".join(issues)[:2000])
    store.set_review(
        "Offline structural recovery of saved source. AI review, build, browser "
        "behavior and artistic quality remain unverified.",
        origin="automated_structural",
    )
    store.export(output, info["model"], profile)


def refresh_runtime(source, output, profile):
    """Replace only the trusted camera runtime, not generated content or assets."""
    files = read_archive(source)
    meta = json.loads(files["tracknode-agent.json"])
    if meta.get("profile") != profile or profile != "cinema":
        raise ValueError("Runtime recovery expects a cinema source export.")
    for name, local in RUNTIME_FILES.items():
        if name not in files:
            raise ValueError("Missing original trusted runtime: " + name)
        files[name] = Path(__file__).with_name(local).read_bytes()
    write_archive(files,output)


SCENE_RUNTIME_FILES = {
    'src/components/SceneCarousel.vue': 'SceneCarousel.vue',
    'src/components/SceneStory.vue': 'SceneStory.vue',
}


def refresh_hero(source, output, profile):
    """Recompile only the existing film and trusted runtime, offline."""
    files=read_archive(source)
    meta=json.loads(files["tracknode-agent.json"])
    if profile!="cinema" or meta.get("profile")!=profile or not meta.get("hero_film"):
        raise ValueError("Hero recovery expects an existing cinema film export.")
    result=apply_hero_film(files)
    for name, local in SCENE_RUNTIME_FILES.items():
        if name in result:
            result[name]=Path(__file__).with_name(local).read_bytes()
    write_archive(normalize_bundle(result),output)


def fast_hero_refresh(source, output, profile):
    files=read_archive(source)
    meta=json.loads(files["tracknode-agent.json"])
    if profile!="cinema" or meta.get("profile")!=profile or not meta.get("hero_film"):
        return False
    result=normalize_bundle(apply_hero_film(files))
    # Metadata alone is not a reason to run another expensive browser audit.
    if not any(result.get(k)!=files.get(k) for k in set(result)|set(files) if k!="tracknode-agent.json"):
        return False
    write_archive(result,output)
    return True


def write_archive(files,output):
    with output.open("xb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("checkpoint", "camera", "hero", "fast-hero"))
    parser.add_argument("profile", choices=("standard", "premium", "cinema"))
    args = parser.parse_args()
    source = Path("/recovery-source.zip")
    output = Path("/output/tracknode-agent-site.zip")
    temporary = output.with_name("offline-recovered-source.tmp")
    try:
        if output.exists() or temporary.exists():
            raise ValueError("Recovery target already exists.")
        if args.mode=="fast-hero":
            if not fast_hero_refresh(source,temporary,args.profile):
                print("FAST_REPAIR_SKIPPED: trusted Hero already current or not applicable",flush=True)
                return 3
        else:
            {"checkpoint":recover_checkpoint,"camera":refresh_runtime,"hero":refresh_hero}[args.mode](source,temporary,args.profile)
        # Single owner per run directory. Publish only a complete archive.
        temporary.rename(output)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        print("OFFLINE_RECOVERY_REJECTED: " + type(exc).__name__, flush=True)
        return 2
    print("OFFLINE_SOURCE_RECOVERY_OK: " + args.mode + "; build and browser audit required", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
