"""Single cross-platform entry point: `uv run boku4 <verb>`."""

from __future__ import annotations

import argparse
import sys

# Verb -> sprint that implements it. Every recurring command becomes a verb here.
STUBS: dict[str, tuple[str, str]] = {
    "import": ("S01", "verify the ISO and import disc files into disc/"),
    "extract": ("S04", "extract text tables from the imported disc"),
    "build": ("S01", "build a patched ISO (S01: --null round-trip)"),
    "smoke": ("S03", "boot a build in PPSSPP and screenshot the first dialogue"),
    "lint": ("S07", "lint translation tables"),
    "render": ("S07", "render translated lines with the VWF mirror"),
    "reader": ("S07", "write the local side-by-side reader page"),
    "states": ("S07", "make warp savestates for every day and ending"),
    "textures": ("S12", "decode, typeset and encode textures"),
    "release": ("S16", "package a release zip"),
    "patch": ("S15", "player-facing patcher: ISO in, patched ISO/CSO/CHD out"),
}


def _stub(sprint: str):
    def run(args: argparse.Namespace) -> int:
        print(f"boku4 {args.verb}: not implemented ({sprint})", file=sys.stderr)
        return 2

    return run


def _doctor(args: argparse.Namespace) -> int:
    from boku4 import doctor

    return doctor.run(verbose=args.verbose)


def _audit(args: argparse.Namespace) -> int:
    from boku4 import audit

    if args.target == "payload":
        print("boku4 audit payload: not implemented (S15)", file=sys.stderr)
        return 2
    if not args.staged:
        print("boku4 audit: pass --staged (or the 'payload' target, S15)", file=sys.stderr)
        return 2
    return audit.run_staged()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="boku4", description=__doc__)
    sub = p.add_subparsers(dest="verb", required=True, metavar="<verb>")

    d = sub.add_parser("doctor", help="check tools, local.toml and the ISO")
    d.add_argument("-v", "--verbose", action="store_true")
    d.set_defaults(func=_doctor)

    a = sub.add_parser("audit", help="legal/size audit (pre-commit hook)")
    a.add_argument("target", nargs="?", choices=["payload"], help="payload audit (S15)")
    a.add_argument("--staged", action="store_true", help="audit the git index")
    a.set_defaults(func=_audit)

    for verb, (sprint, helptext) in STUBS.items():
        s = sub.add_parser(verb, help=f"{helptext} [{sprint}]")
        s.add_argument("rest", nargs=argparse.REMAINDER)
        s.set_defaults(func=_stub(sprint))
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
