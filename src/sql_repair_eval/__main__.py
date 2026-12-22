import sys

from . import k1, pilot


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["k1"]:
        return k1.main(args)
    return pilot.main(args)


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"{type(exc).__name__}: {exc}") from None
