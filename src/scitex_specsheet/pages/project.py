"""Prepare repository reading sheets and link built pages into the library."""

import json
import os
import shutil
import tempfile
from pathlib import Path

import yaml

from .. import storage
from .excerpts import REFERENCES

PROJECT_DIR = storage.PROJECT_DIR
NOT_SOURCES = {"config.yaml", "notes.jsonl", "page", REFERENCES}


def _config(path):
    if path.is_symlink():
        raise ValueError(f"{path}: use a real config.yaml file")
    if not path.is_file():
        return {}
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(
            f"{path}: invalid YAML. Fix the syntax and try again.\n{error}"
        ) from error
    except UnicodeError as error:
        raise ValueError(
            f"{path}: save this YAML file as UTF-8 and try again."
        ) from error
    if config is None:
        return {}
    if not isinstance(config, dict):
        raise ValueError(f"{path}: expected a mapping")
    if not isinstance(config.get("source_root", "."), str):
        raise ValueError(f"{path}: source_root must be a path")
    links = config.get("links")
    if links is not None and not isinstance(links, dict):
        raise ValueError(f"{path}: links must map a name to a path")
    return config


def repository(folder):
    """Resolve a project directory, its sheet directory, or its generated page."""
    folder = Path(folder).resolve()
    if folder.parts[-3:] == (*PROJECT_DIR.parts, "page"):
        return folder.parents[2]
    if folder.parts[-2:] == PROJECT_DIR.parts:
        return folder.parents[1]
    return folder


def legacy_repository(folder):
    """Find the original project for an old automatic library entry."""
    folder = Path(folder).resolve()
    kept = folder.parent if folder.name == "page" else folder
    if kept.parent != storage.library() or not (kept / "case.json").is_file():
        return None
    source = _config(kept / "config.yaml").get("source_root")
    if not source:
        return None
    root = Path(source)
    if root.is_absolute() and root.is_dir() and storage.legacy_sheet_dir(root) == kept:
        return root.resolve()
    return None


def _kept(folder):
    kept = folder / PROJECT_DIR
    if kept.resolve() != kept:
        raise ValueError(f"{kept}: use real directories for .scitex/specsheet")
    return kept


def _sources(kept, config, folder, previous_links=()):
    """Resolve every source before creating links or changing the generated page."""
    root = (folder / config.get("source_root", ".")).resolve()
    if not root.is_relative_to(folder):
        raise ValueError(f"{kept}/config.yaml: source_root must stay inside {folder}")
    aliases = {}
    for name, path in (config.get("links") or {}).items():
        if (
            not storage.english_name(name)
            or name in NOT_SOURCES
            or name == "case.json"
            or ((kept / name).exists() and not (kept / name).is_symlink())
        ):
            raise ValueError(f"{kept}/config.yaml: {name!r} cannot be a link name")
        if not isinstance(path, str):
            raise ValueError(f"{kept}/config.yaml: {path}: expected a relative path")
        real = (root / path).resolve()
        if (
            Path(path).is_absolute()
            or not real.is_relative_to(root)
            or real.is_relative_to(folder / PROJECT_DIR / "page")
            or not real.is_file()
        ):
            raise ValueError(
                f"{kept}/config.yaml: {path}: expected a file inside {root}"
            )
        aliases[name] = real

    paths = {}
    for entry in kept.iterdir():
        if (
            entry.name in NOT_SOURCES
            or entry.name.startswith(".")
            or entry.name in aliases
        ):
            continue
        if (
            entry.is_symlink() and entry.name in previous_links
            and os.readlink(entry) == previous_links[entry.name]
        ):
            continue
        real = entry.resolve()
        if entry.is_symlink() and (
            entry.name == "case.json"
            or not real.is_relative_to(folder)
            or real.is_relative_to(folder / PROJECT_DIR / "page")
            or not real.is_file()
        ):
            raise ValueError(
                f"{entry}: use a real file or a valid link inside {folder}"
            )
        if real.is_file():
            if not storage.english_name(entry.name):
                raise ValueError(
                    f"{entry}: use an English file name and declare links in config.yaml"
                )
            paths[entry.name] = real
    return {**paths, **aliases}, aliases


def _import(source, kept, folder):
    """Recover previous inputs into the project without replacing existing files."""
    if source.is_symlink() or (source / "case.json").is_symlink():
        raise ValueError(f"{source}: use a real source directory and case.json")
    config = _config(source / "config.yaml")
    root = Path(config.get("source_root", "."))
    if root.is_absolute() and root.resolve().is_relative_to(folder):
        config["source_root"] = os.path.relpath(root.resolve(), folder)
    kept.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=kept.parent, prefix=".import-") as staging:
        draft = Path(staging)
        for entry in source.iterdir():
            if entry.name in NOT_SOURCES or entry.name.startswith("."):
                continue
            if entry.is_symlink():
                real = entry.resolve()
                if not real.is_relative_to(folder) or not real.is_file():
                    raise ValueError(f"{entry}: expected a source file inside {folder}")
                draft.joinpath(entry.name).symlink_to(real)
            elif entry.is_file():
                shutil.copyfile(entry, draft / entry.name)
        _sources(draft, config, folder)
        kept.mkdir(exist_ok=True)
        if config:
            (draft / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        # Install case.json last, so an interrupted import can be retried.
        for entry in sorted(draft.iterdir(), key=lambda entry: entry.name == "case.json"):
            target = kept / entry.name
            if target.exists() or target.is_symlink():
                continue
            try:
                if entry.is_symlink():
                    target.symlink_to(os.path.relpath(entry.resolve(), kept))
                else:
                    target.hardlink_to(entry)
            except FileExistsError:
                # A concurrent import has already installed this entry.
                continue


def page_for(folder):
    """Locate a built project page, standalone page, or previous library page."""
    folder = Path(folder).resolve()
    project = repository(folder)
    kept = _kept(project)
    if (kept / "case.json").is_file():
        candidates = (kept / "page",)
    else:
        previous = storage.legacy_sheet_dir(project)
        candidates = (kept / "page", folder, folder / "page", previous / "page")
    for page in candidates:
        if not page.is_symlink() and (page / "index.html").is_file():
            return page
    raise ValueError(f"{folder}: no index.html (run `page build` first)")


def _index(page, target):
    if page == target or target.is_symlink() and target.resolve() == page:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.symlink_to(page, target_is_directory=True)
    except FileExistsError:
        if not target.is_symlink() or target.resolve() != page:
            raise FileExistsError(
                f"{target}: already in the library. Choose another --name."
            ) from None
    return target


def add(folder, library, name):
    """Index a built page under an English library name."""
    page = page_for(folder)
    if not storage.english_name(name):
        raise ValueError(
            f"{name!r}: choose a short name such as reading-sheet with --name"
        )
    library = Path(library).expanduser().resolve()
    if not library.is_relative_to(storage.home()):
        raise ValueError(f"{library}: choose a library under {storage.home()}")
    source = page / "src"
    index = page / "index.html"
    if source.is_symlink() or index.is_symlink():
        raise ValueError(
            f"{page}: use real files for index.html and src/, or run page build first"
        )
    if not source.is_dir() or storage.VIEWER_MARK.encode() not in index.read_bytes():
        raise ValueError(
            f"{page}: choose a built SpecSheet folder with index.html and src/, "
            "or run scitex-specsheet page build FOLDER first"
        )
    for entry in source.rglob("*"):
        if entry.is_symlink() or not storage.english_name(entry.name):
            raise ValueError(
                f"{entry}: use a real file with a name like spec.pdf, without spaces"
            )
    return _index(page, library / name)


def index_project(page):
    """List a successfully built project, retaining any older managed copy."""
    folder = repository(page)
    kept = folder / PROJECT_DIR
    if page != kept / "page":
        return
    target = storage.legacy_sheet_dir(folder)
    if target.is_dir() and not target.is_symlink():
        target = target.with_name(target.name + "-project")
    _index(page, target)


def _previous_links(path):
    if path.is_symlink():
        raise ValueError(f"{path}: use a real generated link inventory")
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: invalid generated link inventory. Restore it before rebuilding.") from error
    if not isinstance(data, dict) or not all(
        storage.english_name(name) and isinstance(target, str)
        for name, target in data.items()
    ):
        raise ValueError(f"{path}: expected a mapping of generated link names to targets")
    return data


def _stage_links(kept, inventory, previous, aliases):
    recorded = {}
    for name, path in aliases.items():
        link = kept / name
        if link.is_symlink() and link.resolve() == path:
            # A hand-maintained link satisfying the configuration can remain manual.
            if previous.get(name) == os.readlink(link):
                recorded[name] = previous[name]
            continue
        relative = os.path.relpath(path, kept)
        if link.is_symlink():
            with tempfile.TemporaryDirectory(dir=kept, prefix=".link-") as staging:
                pending = Path(staging) / name
                pending.symlink_to(relative)
                pending.replace(link)
        else:
            link.symlink_to(relative)
        recorded[name] = relative
    for name, target in previous.items():
        link = kept / name
        if name not in aliases and link.is_symlink() and os.readlink(link) == target:
            recorded[name] = target
    if recorded != previous:
        with tempfile.TemporaryDirectory(dir=inventory.parent, prefix=".links-") as staging:
            pending = Path(staging) / inventory.name
            pending.write_text(json.dumps(recorded, sort_keys=True) + "\n", encoding="utf-8")
            pending.replace(inventory)


def _clear(source):
    """Empty the generated sources, but keep the fingerprints of the last build."""
    for entry in source.iterdir():
        if entry.name == REFERENCES:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def prepare(folder, clean=False):
    """Stage repository sources in page/src or build a standalone page in place."""
    folder = legacy_repository(folder) or repository(folder)
    if folder.is_relative_to(storage.library()):
        raise ValueError(
            f"{folder}: build the original repository to update its library listing"
        )
    kept = _kept(folder)
    case = kept / "case.json"
    if case.is_symlink():
        raise ValueError(f"{case}: use a real case.json file")
    imported = None
    if not case.is_file():
        previous = storage.legacy_sheet_dir(folder)
        if not previous.is_symlink() and (previous / "case.json").is_file():
            imported = previous
            _import(imported, kept, folder)
        elif (folder / "src/case.json").is_file():
            if not (folder / ".git").exists():
                return folder
            imported = folder / "src"
            _import(imported, kept, folder)
        else:
            raise ValueError(
                f"{folder}: no case.json found. Put it in src/ or .scitex/specsheet/."
            )
    page = kept / "page"
    source = page / "src"
    if page.is_symlink() or source.is_symlink():
        raise ValueError(f"{page}: page and src must be real directories")
    inventory = page / ".source-links.json"
    previous = _previous_links(inventory)
    paths, aliases = _sources(kept, _config(kept / "config.yaml"), folder, previous)
    page.mkdir(exist_ok=True)
    _stage_links(kept, inventory, previous, aliases)
    if clean and source.exists():
        _clear(source)
    source.mkdir(parents=True, exist_ok=True)
    if imported and (imported / REFERENCES).is_file():
        # Compare the first repository build with the last standalone one.
        shutil.copyfile(imported / REFERENCES, source / REFERENCES)
    for name, path in paths.items():
        target = source / name
        if target.is_symlink():
            raise ValueError(f"{target}: source copy must not be a link")
        shutil.copyfile(path, target)
    return page


def keep_case(page):
    """Persist the stills command's edits to the repository case."""
    kept = _kept(repository(page))
    if page == kept / "page":
        shutil.copyfile(page / "src/case.json", kept / "case.json")
