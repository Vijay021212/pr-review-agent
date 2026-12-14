from pathlib import Path

GENERATED = ".generated."


def files_to_check(paths: list[Path]) -> list[Path]:
    return [
        path
        for path in paths
        if path.suffix == ".py" and GENERATED not in path.name
    ]
