#!/usr/bin/env python3
"""Regenerate `custom_components/aws_s3_role` from a patched core tree.

The integration this repository ships is a *build artifact*. It is the
``aws_s3`` integration from ``home-assistant/core`` with ``patches/*.patch``
applied, published under its own domain so it can live next to the built-in
``aws_s3`` integration instead of replacing it. On top of the patches it gets
three things from here:

* a different ``domain`` (``aws_s3_role``) and display name,
* default AWS credentials as the *default* (the patch ships the option off so it
  stays a plain upstream feature; the fork flips the constant),
* resolved translations (``[%key:...%]`` references are resolved by hassfest at
  build time in core, and there is no hassfest here), brand assets, hand-written
  Catalan translations, the manifest metadata HACS needs and ``version``.

Never edit ``custom_components/aws_s3_role`` by hand -- run this script against
a core checkout that has the patches applied::

    scripts/sync.py --core ~/git/home-assistant-core

Pass ``--check`` to verify the checked-out output is up to date without writing
anything (used by CI).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SOURCE_DOMAIN = "aws_s3"
DOMAIN = "aws_s3_role"
NAME = "AWS S3 Role"
REPO_URL = "https://github.com/txtmode/ha-aws-s3-backup"
CODEOWNERS = ["@txtmode"]

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "custom_components" / DOMAIN
I18N = ROOT / "i18n"

# Run-time files of a core integration. `quality_scale.yaml` is deliberately
# not shipped: the quality scale describes the core integration and is not read
# for custom components.
COPY_SUFFIXES = {".py"}
COPY_NAMES = {"manifest.json", "strings.json", "icons.json", "services.yaml"}

# `[%key:component::domain::path::to::string%]` / `[%key:common::...%]`
KEY_REF = re.compile(r"\[%key:([^%]+?)%\]")

# Overlay keys: repository-owned values that must win over core's manifest.
MANIFEST_OVERLAY = {
    "domain": DOMAIN,
    "name": NAME,
    "documentation": REPO_URL,
    "issue_tracker": f"{REPO_URL}/issues",
    "codeowners": CODEOWNERS,
}
MANIFEST_DROP = {"quality_scale"}

# Forks of upstream constants, asserted to occur exactly once so that an
# upstream rename fails loudly instead of silently shipping the wrong domain.
CONST_TRANSFORMS = (
    (
        f'DOMAIN: Final = "{SOURCE_DOMAIN}"',
        f'DOMAIN: Final = "{DOMAIN}"',
    ),
    (
        "DEFAULT_USE_DEFAULT_CREDENTIALS = False",
        "DEFAULT_USE_DEFAULT_CREDENTIALS = True",
    ),
)
STRING_TRANSFORMS = (
    (f"component::{SOURCE_DOMAIN}::", f"component::{DOMAIN}::"),
)


def fail(message: str) -> None:
    """Print an error and exit."""
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def read_json(path: Path) -> dict:
    """Load a JSON file."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail(f"{path} does not exist")
    except json.JSONDecodeError as err:
        fail(f"{path} is not valid JSON: {err}")
    return {}


def dump_json(data: dict) -> bytes:
    """Serialise JSON the way the rest of the repository is formatted."""
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def lookup(tree: dict, parts: list[str], origin: str):
    """Walk `tree` along `parts`."""
    node = tree
    for part in parts:
        if not isinstance(node, dict) or part not in node:
            fail(f"unresolvable translation reference {origin}")
        node = node[part]
    return node


def apply(text: str, transforms: tuple[tuple[str, str], ...], label: str) -> str:
    """Apply replacements that must each match exactly once."""
    for old, new in transforms:
        count = text.count(old)
        if count != 1:
            fail(f"{label}: expected one {old!r}, found {count}")
        text = text.replace(old, new)
    return text


def resolve(value, component: dict, core: dict, depth: int = 0):
    """Resolve `[%key:...%]` references in a translation tree."""
    if depth > 10:
        fail("translation references are nested too deeply (a cycle?)")
    if isinstance(value, dict):
        return {k: resolve(v, component, core, depth) for k, v in value.items()}
    if not isinstance(value, str):
        return value

    def substitute(match: re.Match) -> str:
        ref = match.group(1)
        parts = ref.split("::")
        scope, parts = parts[0], parts[1:]
        if scope == "component":
            if not parts or parts[0] != DOMAIN:
                fail(f"reference to another component: {ref}")
            target = lookup(component, parts[1:], ref)
        elif scope == "common":
            target = lookup(core, ["common", *parts], ref)
        else:
            fail(f"unsupported reference scope in {ref}")
        if not isinstance(target, str):
            fail(f"reference {ref} does not point at a string")
        return str(resolve(target, component, core, depth + 1))

    return KEY_REF.sub(substitute, value)


def deep_merge(base: dict, overlay: dict) -> dict:
    """Return `base` with `overlay` merged on top of it, recursively."""
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def bump(version: str) -> str:
    """Increment the patch component of a `MAJOR.MINOR.PATCH` version."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match:
        fail(f"cannot bump version {version!r}, expected MAJOR.MINOR.PATCH")
    major, minor, patch = (int(group) for group in match.groups())
    return f"{major}.{minor}.{patch + 1}"


def current_version() -> str:
    """Return the version currently checked in, if there is one."""
    path = DEST / "manifest.json"
    if not path.is_file():
        return "1.0.0"
    return read_json(path).get("version") or "1.0.0"


def build(core_root: Path, version: str) -> dict[str, bytes]:
    """Return the component files that should be on disk, as name -> bytes."""
    component = core_root / "homeassistant" / "components" / SOURCE_DOMAIN
    if not component.is_dir():
        fail(f"{component} does not exist (is --core a home-assistant/core checkout?)")

    files: dict[str, bytes] = {}
    for path in sorted(component.iterdir()):
        if path.is_dir():
            continue
        if path.suffix in COPY_SUFFIXES or path.name in COPY_NAMES:
            files[path.name] = path.read_bytes()

    for required in ("manifest.json", "strings.json", "const.py"):
        if required not in files:
            fail(f"{component} has no {required}")

    # Fork transforms: our own domain and our own default.
    files["const.py"] = apply(
        files["const.py"].decode(), CONST_TRANSFORMS, "const.py"
    ).encode()
    strings_text = files["strings.json"].decode()
    for old, new in STRING_TRANSFORMS:
        strings_text = strings_text.replace(old, new)

    # Manifest: repository-owned values, an explicit version, and no quality
    # scale (that describes the core integration, not this build of it).
    manifest = read_json(component / "manifest.json")
    for key in MANIFEST_DROP:
        manifest.pop(key, None)
    manifest.update(MANIFEST_OVERLAY)
    manifest["version"] = version
    # hassfest: a custom integration must not pin a package Home Assistant
    # depends on, or installing it fights core's own version
    manifest["requirements"] = [
        requirement.replace("==", ">=")
        for requirement in manifest.get("requirements", [])
    ]
    # hassfest: domain, name, then alphabetical
    ordered = {"domain": manifest.pop("domain"), "name": manifest.pop("name")}
    ordered.update(sorted(manifest.items()))
    files["manifest.json"] = dump_json(ordered)

    # Translations: core resolves `[%key:...%]` at build time, so do it here.
    strings = json.loads(strings_text)
    core_strings = read_json(core_root / "homeassistant" / "strings.json")
    english = resolve(strings, strings, core_strings)
    translations = {"en": english}
    for path in sorted(I18N.glob("*.json")) if I18N.is_dir() else ():
        translations[path.stem] = deep_merge(english, read_json(path))
    for language, data in translations.items():
        files[f"translations/{language}.json"] = dump_json(data)

    return files


def diff(files: dict[str, bytes]) -> list[tuple[str, str]]:
    """Compare the desired tree with what is on disk: [(action, name), ...]."""
    changes: list[tuple[str, str]] = []
    for name, content in files.items():
        path = DEST / name
        if not path.is_file():
            changes.append(("new", name))
        elif path.read_bytes() != content:
            changes.append(("update", name))
    for path in sorted(DEST.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(DEST).as_posix()
        if name in files:
            continue
        if path.suffix in COPY_SUFFIXES or path.name in COPY_NAMES or name.startswith(
            "translations/"
        ):
            if "__pycache__" not in name:
                changes.append(("delete", name))
    return changes


def write(files: dict[str, bytes]) -> None:
    """Write the desired tree, removing files that are no longer generated."""
    for name, content in files.items():
        path = DEST / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    keep = set(files)
    for path in sorted(DEST.rglob("*")):
        if not path.is_file() or "__pycache__" in path.as_posix():
            continue
        name = path.relative_to(DEST).as_posix()
        if name in keep:
            continue
        if path.suffix in COPY_SUFFIXES or path.name in COPY_NAMES or name.startswith(
            "translations/"
        ):
            path.unlink()


def main() -> None:
    """Regenerate the shipped component."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--core",
        required=True,
        type=Path,
        help="path to a home-assistant/core checkout with the patches applied",
    )
    parser.add_argument(
        "--version",
        help="explicit version for the manifest (default: bump the patch number)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit non-zero if the checked-in files are stale",
    )
    args = parser.parse_args()

    files = build(args.core, args.version or current_version())
    changes = diff(files)
    if not changes:
        print("up to date")
        return

    for action, name in changes:
        print(f"{action:6} {name}")
    if args.check:
        raise SystemExit(1)

    version = args.version
    if version is None:
        previous = current_version()
        version = bump(previous)
        files = build(args.core, version)
        print(f"version {previous} -> {version}")

    write(files)
    print(f"wrote {len(files)} files to {DEST.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
