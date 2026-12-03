"""Read a live on-device CalSets.db -- the SQLite calibration database the radio keeps at
/mnt/vendor/calibration/database/CalSets.db (recoverable from an eMMC /calibration partition
dump). This is the applied, at-rest representation: plaintext SQLite, one row per calibration.

The one non-obvious fact this module encodes, verified against a live Y175 partition dump
(982/982 overridden cals matched their owning module):

    AllCalSets.OverRiden is NOT a 0/1 "is overridden" flag. It stores the SLOT / ModID
    (2..15) of the module that overrode the calibration; 0 means stock / not overridden.

So a per-slot restore (and this reader's `overrides(slot=N)`) selects `WHERE OverRiden = N`,
and summing the column is meaningless as a count. `_id` (the CalID) is the table's PRIMARY
KEY, so every calibration has a globally unique CalID. In genuine GM data each overridden
CalID is owned by exactly one slot (the slots partition the CalID space with no overlap),
but that disjointness is an authoring convention -- the schema has no ModID column on
AllCalSets and the apply path matches only on `_id`, so it is not enforced.

Read-only: every connection is opened with SQLite's immutable/read-only URI flags, so this
module can never write to or journal a dump you point it at.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

# OverRiden sentinel for "stock / not overridden". Any other value is the owning slot.
STOCK = 0


class CalSetsDBError(ValueError):
    pass


@dataclass
class CalRow:
    cal_id: str          # AllCalSets._id -- the globally-unique EMF CalID
    name: str            # CalName
    group: str           # CalDefFileName
    cal_type: int        # CalType (0..12)
    value: object        # CalValue (SQLite-native: int/float/str/bytes/None)
    overriding_slot: int  # OverRiden: 0 = stock, 2..15 = the slot that set this value

    @property
    def is_overridden(self) -> bool:
        return self.overriding_slot != STOCK


def _connect(path: str | Path) -> sqlite3.Connection:
    p = Path(path)
    if not p.is_file():
        raise CalSetsDBError(f"no such file: {p}")
    # mode=ro + immutable=1: never create, never write, never recover a journal on a dump.
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error as e:
        raise CalSetsDBError(f"cannot open {p} as SQLite: {e}") from e
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "AllCalSets" not in tables:
        con.close()
        raise CalSetsDBError(f"{p} has no AllCalSets table -- not a CalSets.db")
    return con


def slot_summary(path: str | Path) -> dict[int, int]:
    """Map each distinct OverRiden value to its row count. Key 0 is stock/not-overridden;
    keys 2..15 are the per-slot override counts. Ordered by slot."""
    con = _connect(path)
    try:
        rows = con.execute(
            "SELECT OverRiden, COUNT(*) FROM AllCalSets GROUP BY OverRiden ORDER BY OverRiden"
        ).fetchall()
    finally:
        con.close()
    return {int(slot): int(n) for slot, n in rows}


def overrides(path: str | Path, slot: int | None = None) -> list[CalRow]:
    """Rows that were overridden (OverRiden != 0). With `slot` given, only that slot's
    rows (OverRiden == slot). Ordered by owning slot then CalID."""
    con = _connect(path)
    try:
        if slot is None:
            cur = con.execute(
                "SELECT _id, CalName, CalDefFileName, CalType, CalValue, OverRiden "
                "FROM AllCalSets WHERE OverRiden <> 0 ORDER BY OverRiden, _id"
            )
        else:
            cur = con.execute(
                "SELECT _id, CalName, CalDefFileName, CalType, CalValue, OverRiden "
                "FROM AllCalSets WHERE OverRiden = ? ORDER BY _id",
                (int(slot),),
            )
        return [CalRow(r[0], r[1], r[2], r[3], r[4], int(r[5])) for r in cur.fetchall()]
    finally:
        con.close()


def row(path: str | Path, cal_id: str) -> CalRow | None:
    """One calibration by its exact CalID, or None if absent."""
    con = _connect(path)
    try:
        r = con.execute(
            "SELECT _id, CalName, CalDefFileName, CalType, CalValue, OverRiden "
            "FROM AllCalSets WHERE _id = ?",
            (cal_id,),
        ).fetchone()
    finally:
        con.close()
    return None if r is None else CalRow(r[0], r[1], r[2], r[3], r[4], int(r[5]))


def total(path: str | Path) -> int:
    """Total calibration rows in the database."""
    con = _connect(path)
    try:
        return int(con.execute("SELECT COUNT(*) FROM AllCalSets").fetchone()[0])
    finally:
        con.close()
