#!/usr/bin/env python3
"""Assemble self-contained prompt documents from named Markdown sections."""

import argparse
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {
    "il": ("IllustriousXL", "illustrious-xl-reverse.md", "to_illustrious_xl.md"),
    "anima": ("Anima", "anima-reverse.md", "to_anima.md"),
    "km": ("Krea2 / Moss", "krea2-moss-reverse.md", "to_krea2_moss.md"),
}
START = re.compile(r"<!-- part ([a-z][a-z0-9.-]*) -->")
END = "<!-- /part -->"


def sections(paths: list[Path]) -> dict[str, str]:
    result = {}
    for path in paths:
        active = None
        body = []
        with path.open(encoding="utf-8", newline="\n") as stream:
            for number, line in enumerate(stream, 1):
                token = line.rstrip("\r\n")
                match = START.fullmatch(token)
                if match:
                    key = match[1]
                    if active or key in result:
                        raise ValueError(f"{path.name}:{number}: nested or duplicate part {key}")
                    active = key
                    body = []
                elif token == END:
                    if not active or not any(item.strip() for item in body):
                        raise ValueError(f"{path.name}:{number}: unmatched or empty part")
                    result[active] = "\n".join(body).strip()
                    active = None
                elif token.startswith("<!-- part ") or token.startswith("<!-- /part"):
                    raise ValueError(f"{path.name}:{number}: invalid part marker")
                elif active:
                    body.append(token)
        if active:
            raise ValueError(f"{path.name}: unclosed part {active}")
    return result


def render_all(root: Path) -> dict[str, str]:
    """Return the four release filenames and exact LF text without writing."""
    refs = root / "references"
    paths = [root / "SKILL.md", refs / "multi-round-audit.md"]
    paths.extend(refs / source for _, source, _ in TARGETS.values())
    parts = sections(paths)
    used = set()

    def assemble(title: str, keys: list[str]) -> str:
        if len(keys) != len(set(keys)):
            raise ValueError(f"Duplicate section in {title}")
        blocks = [title]
        for key in keys:
            if key not in parts:
                raise ValueError(f"{title}: missing part {key}")
            used.add(key)
            body = parts[key].splitlines()
            if key.endswith(".rules"):
                blocks.append(f"## {TARGETS[key.split('.')[0]][0]} 英文编译")
                body = ["#" + line if re.match(r"^#{2,5} ", line) else line for line in body]
            blocks.append("\n".join(line for line in body
                                    if not line.startswith("<!-- example ") and line != "<!-- il-positive -->"))
        return "\n\n".join(blocks) + "\n"

    shared = ["core.policy", "core.anchor", "audit.rounds"]
    result = {}
    for key, (label, _, filename) in TARGETS.items():
        result[filename] = assemble(
            f"# {label} 图片反推、转换与局部修词",
            ["core.modes", *shared, "core.clean", "audit.card", "core.output", f"{key}.rules", "audit.diff",
             "audit.batch", f"{key}.examples", "core.inputs", "core.anchor-input"],
        )
    result["mode3_diff_repair.md"] = assemble(
        "# Mode 3 局部修词\n\n指定目标底模后，只执行对应的英文编译章节。",
        ["audit.diff", *shared, "audit.card", *(f"{key}.rules" for key in TARGETS),
         "audit.batch", "core.diff-inputs", "core.anchor-input"],
    )
    unused = parts.keys() - used
    if unused:
        raise ValueError("Unused parts: " + ", ".join(sorted(unused)))
    return result


def mismatch(root: Path, rendered: dict[str, str]) -> list[str]:
    output = root / "dist"
    present = {p.name for p in output.iterdir() if p.is_file()} if output.exists() else set()
    errors = [f"unexpected: {name}" for name in sorted(present - rendered.keys())]
    for name, value in rendered.items():
        if name not in present:
            errors.append(f"missing: {name}")
        elif (output / name).read_bytes() != value.encode("utf-8"):
            errors.append(f"out of sync: {name}")
    return errors


def build(check: bool = False) -> int:
    rendered = render_all(ROOT)
    if check:
        differences = mismatch(ROOT, rendered)
        for message in differences:
            print(message)
        if not differences:
            print("PASS: all 4 dist files match the sources (UTF-8/LF).")
        return int(bool(differences))

    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    pending = {}
    try:
        for name, value in rendered.items():
            destination = output / name
            if destination.is_file() and destination.read_bytes() == value.encode("utf-8"):
                continue
            with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                    dir=output, prefix=f".{name}.", delete=False) as temp:
                pending[destination] = Path(temp.name)
                temp.write(value)
        for destination, staged in pending.items():
            staged.replace(destination)
    finally:
        for staged in pending.values():
            staged.unlink(missing_ok=True)
    for name, value in rendered.items():
        print(f"dist/{name}: {len(value.splitlines())} lines, {len(value.encode('utf-8'))} bytes")
    print("Built 4 standalone files (UTF-8/LF).")
    return 0


def configure_cli_output():
    """Emit UTF-8 even when redirected to a legacy Windows code page."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    configure_cli_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    sys.exit(build(parser.parse_args().check))
