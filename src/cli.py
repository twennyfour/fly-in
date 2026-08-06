import sys


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m src <map_file>", file=sys.stderr)
        return 1
    map_path: str = argv[0]
    print(f"map: {map_path}")
    return 0
