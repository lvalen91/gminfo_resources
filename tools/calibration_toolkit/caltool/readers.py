"""Read-only calibration evidence for the Y175B database and Y181B AAOS build."""
import copy
import gzip
import json
import re
import zlib
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "reader_evidence.json.gz"


# Exact IDs from the November 2026 trials. Shared notes describe combined edits.
_PROJECTION = "Both projection flags off: CarPlay and Android Auto disappeared from the UI. Cold-cycle persistence was untested."
_GOOGLE = "Three visibility flags and navigation off: icons stayed visible and packages stayed enabled. Provider readback was unverified."
_BENCH = {
    "__-Jk4IQIEeWHkIX-EVZFdA": "4 → 2 caused display tearing on the bench panel. The change was rolled back.",
    "_6jigAG6rEeSIp5iyPWbHnw": "3 → 0 changed the theme. Live readback confirmed 0.",
    "_ysOddU1AEeO3UM5MzM17kw": "Off removed SXM from the UI through one cold cycle. The SXM process still ran.",
    "_vZTHQMZZEeOEzdA9o_rOxw": _PROJECTION,
    "_1pZzYMZZEeOEzdA9o_rOxw": _PROJECTION,
    "_oPGeYK1sEeSuYpxMzAN8ig": _GOOGLE,
    "_Mes-0Dz6EeaGEeA8k3J6-w": "Recorder visibility on: the transfer succeeded. No recorder entry appeared.",
    "_sIt3cGkUEeSgh9VY6ZvAyA": "Porch view on: the transfer succeeded. The launcher also checks display resolution.",
    "_vzMekQTMEeuhM_xpS7qcsA": _GOOGLE,
    "_7p18cQTMEeuhM_xpS7qcsA": _GOOGLE,
    "__jFe4QTMEeuhM_xpS7qcsA": _GOOGLE,
}


@lru_cache(maxsize=1)
def _catalog():
    try:
        with gzip.open(DATA, "rt", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and all(isinstance(data.get(k), dict) for k in ("source", "entries", "enums")):
            return data
    except (OSError, EOFError, ValueError, zlib.error):
        pass
    return {"source": {}, "entries": {}, "enums": {}}


def level(cal_id):
    row = _catalog()["entries"].get(cal_id)
    return row["level"] if row else None


def _effects(row):
    if row["boundary"] == "VIP/PAL response only":
        return ["VIP/PAL reads the requested CalID and returns its converted bytes. Requester behavior is unverified."]
    # Prefer verified downstream outcomes over getter mechanics and fallback values.
    ranked = {}
    components = {}
    for site in row["sites"]:
        if site["level"] != "Read traced":
            continue
        use = site.get("outcome") or site.get("access", "")
        priority = 0 if site.get("outcome") else 1
        if site["kind"] == "Managed read" and not site.get("outcome"):
            _, _, use = use.partition(" — ")
            priority = 3
        if use.startswith("GHSCalibrations request slot") or "Recovery synchronization fetches" in use:
            use = "Forwards the value to GHS."
            priority = 2
        if site["kind"] == "Managed data flow" and row["name"] == "GIS864_USBProgrammingEnabled":
            use = "On handles USB mount/unmount events. Off ignores them. The updater reads this flag at initialization."
        if site["kind"] == "Managed data flow" and row["name"] == "ValetMaskMenu":
            use = "Reads valet-mode signal availability. Missing value defaults to false."
        if site["kind"] == "Managed data flow" and row["name"] == "ENABLE_FADE":
            use = "A nonzero value adds the fade/balance screen to the audio menu."
        if site["kind"] == "Normal or recovery protocol" and "VIP/PAL" in use:
            use = "Returns the requested value in the VIP/PAL response."
            priority = 2
        if use:
            components.setdefault(use, set()).add(site["component"])
            ranked[use] = min(priority, ranked.get(use, priority))
    return [", ".join(sorted(components[use])) + ": " + use for use in sorted(ranked, key=ranked.get)]


def lookup(cal_id, *, details=False):
    """Return independent results. Full sites and structured domains are opt-in."""
    catalog = _catalog()
    row = catalog["entries"].get(cal_id)
    if row is None:
        return None
    sites = row["sites"]
    readers = sorted({s["component"] for s in sites if s["level"] == "Read traced"})
    result = {k: v for k, v in row.items() if k not in ("sites", "fields", "enum_id")}
    result.update(cal_id=cal_id, aaos=catalog["source"]["aaos"], readers=readers,
                  effects=_effects(row), site_count=len(sites))
    candidates = sorted({s["component"] for s in sites if s["level"] != "Read traced"} - set(readers))
    if cal_id in _BENCH:
        result["bench_observation"] = {"effect": _BENCH[cal_id], "source": "docs/DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md; docs/CALIBRATION_CUSTOMIZATION_GUIDE.md §1",
                                       "trial": "2026-11-16/17"}
    if candidates:
        result["other_references"] = candidates
    if details:
        result["sites"] = sites
        if "fields" in row:
            result["fields"] = row["fields"]
        ids = {f.get("enum_id") for f in row.get("fields", [])} | {row.get("enum_id")}
        result["enums"] = {i: catalog["enums"][i] for i in sorted(ids - {None})}
    return copy.deepcopy(result)


def display(cal_id):
    """Short inspector text. Details and call sites are available from CLI explain."""
    audit = lookup(cal_id)
    if audit is None:
        return None
    lines = ["Y181B AAOS · " + audit["level"]]
    if audit.get("finding"):
        lines.append(audit["finding"])
    if audit["readers"]:
        names = audit["readers"]
        extra = f" (+{len(names) - 4} more)" if len(names) > 4 else ""
        lines.append("Readers: " + ", ".join(names[:4]) + extra)
    elif audit.get("other_references"):
        lines.append("References: " + ", ".join(audit["other_references"]))
    values = audit.get("reference_values", {})
    if "factory" in values and values.get("y175b_bench") != values["factory"]:
        lines.append(f"Factory {values['factory']} → Y175B bench {values['y175b_bench']}")
    for peer in audit.get("peers", []):
        if peer.get("acceptance"):
            modes = re.findall(r"(\d+) to (\d+)x(\d+)", peer["effect"])
            if modes and audit["name"] == "SCREEN_RESOLUTION":
                accepted = [f"{code} = {width}×{height}" for code, width, height in modes
                            if int(peer["minimum"]) <= int(code) <= int(peer["maximum"])]
                lines.append("GHS accepts " + ", ".join(accepted) + ".")
            elif audit["name"] == "RVS_ON_HYSTERESIS" and "multiplies the value by 32" in peer["effect"]:
                lines.append(f"GM range {audit['minimum']}–{audit['maximum']}. "
                             f"GHS accepts {peer['minimum']}–{peer['maximum']} and multiplies by 32.")
            else:
                lines.extend(["GHS acceptance: " + peer["acceptance"], "GHS effect: " + peer["effect"]])
        else:
            lines.append("VIP firmware: diagnostic name only.")
    has_receiver = any(p.get("acceptance") for p in audit.get("peers", []))
    if "bench_observation" in audit:
        lines.append("Bench trial: " + audit["bench_observation"]["effect"])
    if audit["effects"] and not has_receiver:
        lines.append(audit["effects"][0])
    elif audit["readers"] and not has_receiver:
        lines.append("Downstream effect unverified.")
    return "\n".join(lines)
