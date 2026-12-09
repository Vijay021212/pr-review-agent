import csv
import io
import json


def export_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def export_json(rows: list[dict]) -> str:
    return json.dumps(rows)


def export_tsv(rows: list[dict]) -> str:
    lines = ["\t".join(rows[0])]
    lines += ["\t".join(str(value) for value in row.values()) for row in rows]
    return "\n".join(lines)


EXPORTERS = {"csv": export_csv, "json": export_json}


def export(rows: list[dict], kind: str) -> str:
    return EXPORTERS[kind](rows)
