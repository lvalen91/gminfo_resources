"""Import the verified Y175B/Y181B calibration workbook. Requires openpyxl at import time."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data" / "reader_evidence.json.gz"
LEVELS = ("Read traced", "Code reference", "Component table / import", "File consumer",
          "Key reference only", "No downstream reader resolved")


def load_workbook_data(path):
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)

    def records(sheet):
        rows = iter(book[sheet].values)
        columns = next(rows)
        for values in rows:
            yield dict(zip(columns, values))

    def select(row, fields):
        return {key: row[column] for key, column in fields.items() if row[column] is not None}

    entries = {}
    by_name = {}
    for row in records("Calibrations"):
        cid, name = row["CalID"], row["Calibration"]
        if cid in entries or name in by_name:
            raise ValueError(f"Duplicate calibration: {name}")
        by_name[name] = cid
        entries[cid] = select(row, {"name": "Calibration", "group": "Definition group",
            "level": "Best evidence", "domain": "Declared domain", "units": "Units",
            "minimum": "Numeric minimum", "maximum": "Numeric maximum", "resolution": "Resolution",
            "usage": "Platform usage", "enum_id": "Enum ID"})
        domain = entries[cid]["domain"]
        entries[cid]["domain"] = domain.replace("in Field ranges", "in fields (--sites)").replace(
            "in Enum values · ", "in enums (--sites) · ")
        if row["Type"] in ("Boolean", "Integer", "Float", "Enumeration"):
            entries[cid]["reference_values"] = select(row, {"y175b_bench": "Y175B bench value",
                                                            "factory": "Factory value"})
        entries[cid]["sites"] = []
    for row in records("Reader evidence"):
        cid = by_name[row["Calibration"]]
        if cid != row["CalID"]:
            raise ValueError(f"Reader CalID mismatch: {cid}")
        entries[cid]["sites"].append(select(row, {"level": "Evidence level", "component": "Component",
            "host": "Package or runtime host", "kind": "Evidence", "artifact": "OS artifact", "method": "Calling method or role",
            "location": "File location / offset", "access": "Access path and immediate use",
            "outcome": "Reader-specific outcome"}))
    for row in records("Key audit"):
        entry = entries[by_name[row["Calibration"]]]
        if row["Current best evidence"] != entry["level"] or "boundary" in entry:
            raise ValueError(f"Conflicting audit: {entry['name']}")
        if row.get("Follow-up finding"):
            entry["finding"] = row["Follow-up finding"]
        boundary = row["Traced access boundary"]
        entry["boundary"] = {"GHS transfer · see Peer firmware": "GHS transfer",
                             "See Reader evidence for individual consumers": "Application or service read"}.get(boundary, boundary)
    for row in records("Peer firmware"):
        entry = entries[by_name[row["Calibration"]]]
        peer = select(row, {"module": "Release module", "kind": "Evidence kind", "slot": "GHS slot",
            "location": "File offset · ELF or VIP part", "minimum": "Host minimum", "maximum": "Host maximum",
            "acceptance": "Ordinary host acceptance", "effect": "Peer effect or finding",
            "instructions": "Host instruction VAs"})
        entry.setdefault("peers", []).append(peer)
    enums = {}
    for row in records("Enum values"):
        enums.setdefault(row["Enum ID"], {})[str(row["Code"])] = row["Label"]
    for row in records("Field ranges"):
        entry = entries[row["CalID"]]
        if entry["name"] != row["Calibration"]:
            raise ValueError(f"Field CalID mismatch: {row['Calibration']}")
        entry.setdefault("fields", []).append(select(row, {"name": "Field or index", "type": "Type",
            "minimum": "Minimum", "maximum": "Maximum", "units": "Units", "resolution": "Resolution",
            "enum_id": "Enum ID", "encoding": "Encoding", "max_length": "Maximum length"}))
    book.close()
    for e in entries.values():
        best = min((LEVELS.index(s["level"]) for s in e["sites"]), default=len(LEVELS)-1)
        if e["level"] != LEVELS[best] or "boundary" not in e:
            raise ValueError(f"Inconsistent reader evidence: {e['name']}")
    if len(entries) != 2574 or sum(len(e["sites"]) for e in entries.values()) != 4069:
        raise ValueError("Expected 2,574 calibration IDs and 4,069 reader evidence rows")
    return {"source": {"aaos": "Y181B W231E-Y181.3.2-SIHM22B-499.3", "database": "Y175B",
            "hostos": "85098662", "workbook_sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
            "counts": dict(Counter(e["level"] for e in entries.values())), "entries": entries, "enums": enums}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = json.dumps(load_workbook_data(args.workbook), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode()
    if args.check:
        if not OUT.exists() or gzip.decompress(OUT.read_bytes()) != raw:
            parser.exit(1, "Reader evidence differs from the workbook.\n")
    else:
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(dir=OUT.parent, delete=False) as temp:
            temp.write(gzip.compress(raw, mtime=0))
        Path(temp.name).chmod(0o644)
        Path(temp.name).replace(OUT)
    print("Verified 2,574 IDs and 4,069 reader evidence rows.")


if __name__ == "__main__":
    main()
