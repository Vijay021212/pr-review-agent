from pathlib import Path


def files_to_check(paths: list[Path]) -> list[Path]:
    return [path for path in paths if path.suffix == ".py"]
