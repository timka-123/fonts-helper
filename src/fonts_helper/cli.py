"""Command line entry point for fonts-helper."""

from __future__ import annotations

import argparse
import logging
import sys
import time

from . import index as ix
from .classify import STYLE_TAGS, TAG_AXES
from .model import CATEGORY_LABELS


def _progress(done: int, total: int, msg: str) -> None:
    pct = (done / total * 100) if total else 100.0
    bar = "#" * int(pct // 2.5)
    sys.stderr.write(f"\r  [{bar:<40}] {pct:5.1f}%  {msg[:38]:<38}")
    sys.stderr.flush()
    if done >= total:
        sys.stderr.write("\n")


def cmd_scan(args: argparse.Namespace) -> int:
    t0 = time.time()
    print("Scanning installed fonts...", file=sys.stderr)
    idx = ix.build(progress=None if args.quiet else _progress)
    idx.save()
    print(
        f"Indexed {len(idx.families)} families "
        f"({idx.face_count} faces) in {time.time() - t0:.1f}s",
        file=sys.stderr,
    )
    print(f"Cache: {ix.cache_path()}", file=sys.stderr)

    print("\nCategories")
    for cat, n in sorted(idx.categories().items(), key=lambda kv: -kv[1]):
        if n:
            print(f"  {CATEGORY_LABELS.get(cat, cat):22s} {n:5d}")
    print("\nStyle tags")
    counts = idx.tag_counts()
    for axis, (label, ru) in TAG_AXES.items():
        rows = [(t, counts.get(t, 0)) for t, v in STYLE_TAGS.items() if v[2] == axis]
        rows = [r for r in rows if r[1]]
        if not rows:
            continue
        print(f"  {label} / {ru}")
        for tag, n in sorted(rows, key=lambda kv: -kv[1]):
            en, rulabel, _ = STYLE_TAGS[tag]
            print(f"    {en:18s} {rulabel:22s} {n:5d}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    idx = ix.load_or_build(progress=None if args.quiet else _progress)
    fams = idx.filter(
        query=args.query or "",
        categories=args.category,
        tags=args.tag,
        scripts=args.script,
        variable=args.variable,
        italic=args.italic,
    )
    if args.names_only:
        for fam in fams:
            print(fam.name)
        return 0
    print(f"{len(fams)} families match\n")
    for fam in fams:
        tags = ",".join(fam.tags)
        print(f"{fam.name[:40]:40s} {fam.category:9s} {len(fam.faces):3d}f  {tags}")
        if args.why and fam.reasons:
            for r in fam.reasons:
                print(f"    - {r}")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    from .app import run

    return run(refresh=args.refresh)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fonts-helper",
        description="Categorise, filter and preview the fonts installed on this system.",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="verbose logging")
    p.add_argument("-q", "--quiet", action="store_true", help="no progress output")
    sub = p.add_subparsers(dest="command")

    sp = sub.add_parser("scan", help="rebuild the font index and show a summary")
    sp.set_defaults(func=cmd_scan)

    sp = sub.add_parser("list", help="list and filter fonts in the terminal")
    sp.add_argument("query", nargs="?", help="substring to match in the family name")
    sp.add_argument("-c", "--category", action="append", help="filter by category")
    sp.add_argument("-t", "--tag", action="append", help="filter by style tag")
    sp.add_argument("-s", "--script", action="append", help="filter by writing system")
    sp.add_argument("--variable", action="store_true", default=None, help="variable fonts only")
    sp.add_argument("--italic", action="store_true", default=None, help="families with italics")
    sp.add_argument("--why", action="store_true", help="explain each categorisation")
    sp.add_argument("--names-only", action="store_true", help="print only family names")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("gui", help="open the desktop application (default)")
    sp.add_argument("--refresh", action="store_true", help="rescan before opening")
    sp.set_defaults(func=cmd_gui)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    if not getattr(args, "func", None):
        # Launching with no arguments opens the GUI, which is what a desktop
        # launcher does.
        args.refresh = False
        return cmd_gui(args)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
