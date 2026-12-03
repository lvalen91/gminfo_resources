#!/usr/bin/env python3
"""caltool -- command-line interface for the GM CalOvride calibration toolkit.

Agent/LLM-friendly: every subcommand that emits data defaults to JSON on stdout, and
every subcommand that takes an edit takes it as plain arguments -- no interactive
prompts, nothing is required that can't be scripted.

Signature/live-hardware acceptance is explicitly OUT OF SCOPE (see caltool/container.py
and docs/CALIBRATION_CUSTOMIZATION_GUIDE.md). This tool produces
correctly-formatted, correctly-digested calibration payloads; getting a modified one
accepted by real hardware is a separate, already-documented, live-bench procedure.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from dataclasses import asdict
from pathlib import Path

from caltool import caldef, calovride, calsetsdb, container, readers


# Canonical JSON shape for an Override lives in caltool.calovride (to_jsonable/
# from_jsonable) -- shared with the web API so there's one place that knows how to
# round-trip every type, including the structured ones.
_entry_to_json = calovride.to_jsonable
_entry_from_json = calovride.from_jsonable


def cmd_ingest(args):
    raw = Path(args.file).read_bytes()
    c = container.parse_any(raw)
    if c is not None:
        xml = c.inner_xml
        meta = {"slot": c.slot, "alpha_code": c.alpha_code, "part_number": c.part_number, "digest_ok": c.digest_ok}
        if not c.digest_ok:
            print("warning: this container's stored payload digest does NOT match its actual content "
                  "-- it was tampered with or corrupted after signing; treat its values with suspicion",
                  file=sys.stderr)
    else:
        xml = raw
        meta = {"slot": None, "alpha_code": None, "part_number": None, "digest_ok": None}
    entries = calovride.parse(xml)
    out = {"meta": meta, "entry_count": len(entries), "entries": [_entry_to_json(e) for e in entries]}
    print(json.dumps(out, indent=2))


def cmd_explain(args):
    e = caldef.lookup_by_id(args.name)
    if e is None:
        # UPDATE_INDICATOR exists in CalSets.db without a CalDef.
        if readers.level(args.name) and not args.group:
            if args.brief:
                print(args.name, readers.display(args.name), sep="\n")
            else:
                print(json.dumps({"cal_id": args.name, "reader_evidence": readers.lookup(args.name, details=args.sites)}, indent=2))
            return
        e = caldef.lookup_in_group(args.name, args.group) if args.group else caldef.lookup(args.name)
    if args.group and e.group != args.group:
        raise caldef.CalDefError(f"{args.name!r} does not belong to {args.group!r}")
    if args.brief:
        print(e.name)
        print(readers.display(e.cal_id) or "No bundled Y175B/Y181B audit result.")
        legacy = caldef.known_effect(e.name, e.group)
        if legacy:
            for rule in legacy["rules"][:2]:
                print(f"Y175 {rule['level']} · {rule['feature']}: {rule['effect']} (when {rule['expr']})")
            if len(legacy["rules"]) > 2:
                print(f"{len(legacy['rules']) - 2} additional Y175 rules in the JSON result.")
            if legacy["value_effect"]:
                print("Y175 value effect:", legacy["value_effect"])
        return
    out = asdict(e)
    out["reader_evidence"] = readers.lookup(e.cal_id, details=args.sites)
    out["safety_restricted"] = caldef.is_safety_restricted(e)
    if out["safety_restricted"]:
        out["safety_warning"] = caldef.SAFETY_WARNING.format(name=e.name, group=e.group)
    if e.type_ == "Enumeration" and e.enum_id:
        out["enum_labels"] = caldef._load_enum_labels().get(e.enum_id, {})
    # Kept under its own key: everything above is GM's CalDef text, this is the
    # calibration-map research (null when it has traced nothing for this name).
    out["known_effect"] = caldef.known_effect(e.name, e.group)
    print(json.dumps(out, indent=2))


def cmd_search(args):
    results = caldef.search(args.substring)
    print(json.dumps([{"name": e.name, "group": e.group, "type": e.type_, "default": e.default_value,
                        "reader_status": readers.level(e.cal_id),
                        "known_effect_status": caldef.known_effect_summary(e.name, e.group)}
                       for e in results], indent=2))


def cmd_groups(args):
    print(json.dumps(caldef.groups(), indent=2))


def cmd_group(args):
    known = caldef.groups()
    if args.name not in known:
        print(f"warning: {args.name!r} is not a known group name (case-sensitive) -- "
              f"this will print an empty list; run 'caltool groups' to see valid names", file=sys.stderr)
    entries = caldef.entries_in_group(args.name)
    print(json.dumps([{"name": e.name, "type": e.type_, "default": e.default_value,
                        "description": e.description,
                        "reader_status": readers.level(e.cal_id),
                        "known_effect_status": caldef.known_effect_summary(e.name, e.group)}
                       for e in entries], indent=2))


def _resolve_existing_entry(entries: list, name: str):
    """Find the entry in an already-ingested list whose CalID is literally `name`, OR
    whose CalDef resolves (by its OWN CalID, looked up in reverse) to a CalDef named
    `name`. Reverse resolution is what lets this work correctly even when `name` is
    ambiguous as a forward lookup (154 real CalDef names collide across two groups) --
    the entry already in the file has a known-correct CalID, so there's nothing to
    disambiguate. Returns (entry, CalDefEntry|None) or (None, None) if not found."""
    for e in entries:
        if e.cal_id == name:
            return e, caldef.lookup_by_id(e.cal_id)
        de = caldef.lookup_by_id(e.cal_id)
        if de and de.name == name:
            return e, de
    return None, None


def cmd_set(args):
    entries_json = json.loads(Path(args.file).read_text())
    entries = [_entry_from_json(d) for d in entries_json["entries"]]
    entry, de = _resolve_existing_entry(entries, args.name)
    if entry is None:
        print(f"error: {args.name!r} not present in {args.file} -- use 'add' to introduce a new CalID", file=sys.stderr)
        sys.exit(1)
    if de:
        caldef.require_safety_ack(de, args.i_understand_the_safety_risk)
        calovride.validate_value(de.type_, args.value)
    else:
        calovride.validate_value(entry.type_, args.value)
    entry.value = args.value
    entries_json["entries"] = [_entry_to_json(e) for e in entries]
    entries_json["entry_count"] = len(entries)
    Path(args.file).write_text(json.dumps(entries_json, indent=2))
    print(f"set {args.name} = {args.value!r} in {args.file}")


def cmd_add(args):
    de = caldef.lookup(args.name)
    caldef.require_safety_ack(de, args.i_understand_the_safety_risk)
    calovride.validate_value(de.type_, args.value)
    entries_json = json.loads(Path(args.file).read_text()) if Path(args.file).exists() else \
        {"meta": {"slot": None, "alpha_code": None, "part_number": None}, "entries": []}
    entries = [_entry_from_json(d) for d in entries_json["entries"]]
    if any(e.cal_id == de.cal_id for e in entries):
        print(f"error: {args.name!r} already present -- use 'set' to change it", file=sys.stderr)
        sys.exit(1)
    entries.append(calovride.Override(de.cal_id, de.version, de.type_, args.value))
    entries_json["entries"] = [_entry_to_json(e) for e in entries]
    entries_json["entry_count"] = len(entries)
    Path(args.file).write_text(json.dumps(entries_json, indent=2))
    print(f"added {args.name} ({de.group}) = {args.value!r} to {args.file}")


def cmd_pack(args):
    entries_json = json.loads(Path(args.file).read_text())
    entries = [_entry_from_json(d) for d in entries_json["entries"]]
    xml = calovride.serialize(entries)
    if args.xml_only:
        Path(args.out).write_bytes(xml)
        print(f"wrote CalOvride XML ({len(xml)} bytes) to {args.out}")
        return
    if not args.template:
        print("error: --template <genuine container file> is required to supply the header "
              "(this tool never fabricates a signature) unless --xml-only is given", file=sys.stderr)
        sys.exit(1)
    template_raw = Path(args.template).read_bytes()
    c = container.parse_any(template_raw)
    if c is None:
        print(f"error: {args.template} is not a recognized calibration module "
              f"(CSM container, gzip-wrapped or unwrapped, or an applied-override .cmod)", file=sys.stderr)
        sys.exit(1)
    meta = entries_json.get("meta", {})
    if meta.get("slot") is not None and meta["slot"] != c.slot:
        print(f"warning: this JSON's entries came from slot {meta['slot']}, but --template is slot "
              f"{c.slot} -- packing {meta['slot']}-slot content under a {c.slot}-slot header", file=sys.stderr)
    out = c.repack(xml)
    Path(args.out).write_bytes(out)
    if c.kind == "applied":
        print(f"wrote applied-override .cmod ({len(out)} bytes) to {args.out} -- 14-byte header "
              f"(slot/DLS/part) carried forward; this form has no digest or signature")
    else:
        ok = container.verify_digest(container.reseal(c.header, xml))
        print(f"wrote CSM container ({len(out)} bytes) to {args.out} -- digest {'OK' if ok else 'FAILED'}; "
              f"signature is UNCHANGED/STALE from the template, as always (see module docstring)")


def cmd_calsetsdb(args):
    from dataclasses import asdict as _asdict
    summary = calsetsdb.slot_summary(args.db)
    if args.slot is None and not args.calid:
        out = {
            "total": calsetsdb.total(args.db),
            "stock": summary.get(calsetsdb.STOCK, 0),
            "overridden_by_slot": {str(k): v for k, v in summary.items() if k != calsetsdb.STOCK},
            "note": "OverRiden is the owning slot (ModID 2-15); 0 = stock, not a boolean flag",
        }
    elif args.calid:
        r = calsetsdb.row(args.db, args.calid)
        out = None if r is None else {**_asdict(r), "reader_evidence": readers.lookup(args.calid)}
    else:
        out = [_asdict(r) for r in calsetsdb.overrides(args.db, args.slot)]
    print(json.dumps(out, indent=2, default=lambda o: o.decode("latin-1") if isinstance(o, bytes) else str(o)))


def main():
    # allow_abbrev=False matters here specifically: without it, a typo'd/truncated
    # "--i" or "--i-u" silently satisfies the full --i-understand-the-safety-risk flag,
    # defeating the one piece of friction the safety gate is supposed to add.
    p = argparse.ArgumentParser(prog="caltool", description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ingest", help="parse a CSM container, applied .cmod, or .calovride file to JSON", allow_abbrev=False)
    s.add_argument("file")
    s.set_defaults(func=cmd_ingest)

    s = sub.add_parser("explain", help="show definition, readers and effects by name or CalID", allow_abbrev=False)
    s.add_argument("name")
    s.add_argument("--group", help="CalDef group for an ambiguous name")
    detail = s.add_mutually_exclusive_group()
    detail.add_argument("--brief", action="store_true", help="print a short reader and effect summary")
    detail.add_argument("--sites", action="store_true", help="include read sites, field limits and enum codes")
    s.set_defaults(func=cmd_explain)

    s = sub.add_parser("search", help="search CalDef names by substring", allow_abbrev=False)
    s.add_argument("substring")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("groups", help="list all known CalDef groups", allow_abbrev=False)
    s.set_defaults(func=cmd_groups)

    s = sub.add_parser("group", help="list all CalDef entries in one group", allow_abbrev=False)
    s.add_argument("name")
    s.set_defaults(func=cmd_group)

    s = sub.add_parser("set", help="change an existing entry's value in an ingested JSON file, in place", allow_abbrev=False)
    s.add_argument("file")
    s.add_argument("name", help="CalDef name or literal CalID")
    s.add_argument("value")
    s.add_argument("--i-understand-the-safety-risk", action="store_true",
                    help="required to edit an entry from an elevated-caution chime/safety CalDef group "
                         "(see caltool.caldef.SAFETY_RESTRICTED_GROUPS and CALIBRATION_CUSTOMIZATION_GUIDE.md §3)")
    s.set_defaults(func=cmd_set)

    s = sub.add_parser("add", help="add a CalID absent from the JSON file (scalar types only via CLI)", allow_abbrev=False)
    s.add_argument("file")
    s.add_argument("name", help="CalDef name (looked up for its CalID/type/version)")
    s.add_argument("value")
    s.add_argument("--i-understand-the-safety-risk", action="store_true",
                    help="required to add an entry from an elevated-caution chime/safety CalDef group "
                         "(see caltool.caldef.SAFETY_RESTRICTED_GROUPS and CALIBRATION_CUSTOMIZATION_GUIDE.md §3)")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("pack", help="serialize an ingested JSON file back to XML or a full container", allow_abbrev=False)
    s.add_argument("file")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--xml-only", action="store_true", help="write only the CalOvride XML, no container/header")
    s.add_argument("--template", help="a genuine module file to borrow the header from -- a CSM container "
                                       "or an applied-override .cmod (required unless --xml-only). The packed "
                                       "output takes the template's form.")
    s.set_defaults(func=cmd_pack)

    s = sub.add_parser("calsetsdb", help="read a live on-device CalSets.db (OverRiden = owning slot)", allow_abbrev=False)
    s.add_argument("db", help="path to a CalSets.db (e.g. from an eMMC /calibration partition dump)")
    s.add_argument("--slot", type=int, default=None, help="list only this slot's overridden rows (2-15)")
    s.add_argument("--calid", help="look up one calibration by exact CalID")
    s.set_defaults(func=cmd_calsetsdb)

    args = p.parse_args()
    try:
        args.func(args)
    except (calovride.CalOvrideError, caldef.CalDefError, caldef.SafetyGateError,
            container.ContainerError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"error: not valid JSON -- {e}", file=sys.stderr)
        sys.exit(1)
    except (KeyError, TypeError) as e:
        print(f"error: malformed entries JSON (expected keys cal_id/version/type/value on every "
              f"entry) -- {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    except UnicodeDecodeError as e:
        print(f"error: not a text/JSON file where one was expected -- {e}", file=sys.stderr)
        sys.exit(1)
    except (FileNotFoundError, IsADirectoryError, PermissionError) as e:
        print(f"error: {e.strerror} -- {e.filename}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
