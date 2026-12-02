"""Check (or write) the SHA256SUMS of a vendored palstack-guide-kit copy.

    python check_vendored.py <dir>           exit 1, naming each file, if the copy was edited, has extras or lost one
    python check_vendored.py --write <dir>   write SHA256SUMS (scripts/vendor.sh does this)

Never edit a vendored copy: change tools/palstack-guide-kit in the monorepo and vendor again.
"""
import hashlib
import sys
from pathlib import Path

SUMS = "SHA256SUMS"


def _files(root: Path):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and p.name != SUMS and "__pycache__" not in p.parts)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(root: Path) -> None:
    (root / SUMS).write_text("".join(f"{_digest(root / f)}  {f}\n" for f in _files(root)))


def problems(root: Path) -> list:
    sums = root / SUMS
    if not sums.exists():
        return [f"{SUMS} is missing"]
    want = {}
    for line in sums.read_text().splitlines():
        if line.strip():
            digest, name = line.split("  ", 1)
            want[name] = digest
    have = set(_files(root))
    out = [f"changed by hand: {f}" for f in sorted(want) if f in have and _digest(root / f) != want[f]]
    out += [f"missing: {f}" for f in sorted(set(want) - have)]
    out += [f"not part of the kit: {f}" for f in sorted(have - set(want))]
    return out


def main(argv) -> int:
    if len(argv) == 3 and argv[1] == "--write":
        write(Path(argv[2]))
        return 0
    if len(argv) != 2:
        print(__doc__)
        return 2
    found = problems(Path(argv[1]))
    for p in found:
        print(f"palstack-guide-kit: {p}")
    if found:
        print("Change the kit in tools/palstack-guide-kit and vendor it again (README: Updating).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
