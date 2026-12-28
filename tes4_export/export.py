"""
TES4 Export — Pure binary dump of Oblivion ESM/ESP files to KEY=VALUE text.

Reads TES4 binary files directly (no xEdit dependency) and outputs one text
file per record group. No transformations are applied — this is a faithful
representation of the TES4 data.

Usage:
    python -m tes4_export.export <input_file> [--outdir export/<name>] [--types STAT NPC_ ...]
    python -m tes4_export.export "C:/path/to/Oblivion.esm"
    python -m tes4_export.export "C:/path/to/Knights.esp" --types WEAP ARMO
"""

import argparse
import mmap
import struct
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import text_encoding

from .record_types.actors import (
    export_BSGN,
    export_CLAS,
    export_CONT,
    export_CREA,
    export_CSTY,
    export_EYES,
    export_FACT,
    export_HAIR,
    export_IDLE,
    export_NPC_,
    export_RACE,
    export_SKIL,
)
from .record_types.dialog_misc import (
    export_CLMT,
    export_DIAL,
    export_EFSH,
    export_GLOB,
    export_GMST,
    export_INFO,
    export_LSCR,
    export_LVLC,
    export_LVLI,
    export_LVSP,
    export_PACK,
    export_QUST,
    export_SCPT,
    export_SOUN,
    export_WATR,
    export_WTHR,
)
from .record_types.equipment import (
    export_ALCH,
    export_AMMO,
    export_APPA,
    export_ARMO,
    export_BOOK,
    export_CLOT,
    export_ENCH,
    export_INGR,
    export_MGEF,
    export_SGST,
    export_SPEL,
    export_WEAP,
)

# --- Record type dispatch table ---
from .record_types.items import (
    export_ACTI,
    export_ANIO,
    export_DOOR,
    export_FLOR,
    export_FURN,
    export_GRAS,
    export_KEYM,
    export_LIGH,
    export_MISC,
    export_SBSP,
    export_SLGM,
    export_STAT,
    export_TREE,
)
from .record_types.world import (
    export_ACHR,
    export_ACRE,
    export_CELL,
    export_LAND,
    export_LTEX,
    export_PGRD,
    export_REFR,
    export_REGN,
    export_ROAD,
    export_WRLD,
)
from . import export_falloutnv, nvse_events_falloutnv
from .tes4_reader import (
    Record,
    _read_record,
    RECORD_HEADER_SIZE,
    detect_header_size,
    get_formid_str,
    get_string,
    get_subrecord,
    read_file,
    text_sample,
)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.worker_budget import worker_count
from asset_convert.sources import asset_refs

EXPORT_DISPATCH = {
    # Items / Objects
    "STAT": export_STAT, "ACTI": export_ACTI, "MISC": export_MISC,
    "KEYM": export_KEYM, "DOOR": export_DOOR, "FLOR": export_FLOR,
    "FURN": export_FURN, "GRAS": export_GRAS, "TREE": export_TREE,
    "LIGH": export_LIGH, "SLGM": export_SLGM, "ANIO": export_ANIO,
    "SBSP": export_SBSP,
    # Equipment / Magic
    "WEAP": export_WEAP, "ARMO": export_ARMO, "CLOT": export_CLOT,
    "AMMO": export_AMMO, "BOOK": export_BOOK, "ENCH": export_ENCH,
    "SPEL": export_SPEL, "ALCH": export_ALCH, "INGR": export_INGR,
    "MGEF": export_MGEF, "SGST": export_SGST, "APPA": export_APPA,
    # Actors
    "NPC_": export_NPC_, "CREA": export_CREA, "CONT": export_CONT,
    "FACT": export_FACT, "RACE": export_RACE, "CLAS": export_CLAS,
    "EYES": export_EYES, "HAIR": export_HAIR, "BSGN": export_BSGN,
    "SKIL": export_SKIL, "CSTY": export_CSTY, "IDLE": export_IDLE,
    # World / Placement
    "CELL": export_CELL, "WRLD": export_WRLD, "REFR": export_REFR,
    "ACHR": export_ACHR, "ACRE": export_ACRE, "LAND": export_LAND,
    "LTEX": export_LTEX, "REGN": export_REGN, "ROAD": export_ROAD,
    "PGRD": export_PGRD,
    # Dialog / Quest / Misc
    "DIAL": export_DIAL, "INFO": export_INFO, "QUST": export_QUST,
    "PACK": export_PACK, "SCPT": export_SCPT, "GLOB": export_GLOB,
    "GMST": export_GMST, "SOUN": export_SOUN, "CLMT": export_CLMT,
    "WATR": export_WATR, "EFSH": export_EFSH, "LSCR": export_LSCR,
    "LVLI": export_LVLI, "LVLC": export_LVLC, "LVSP": export_LVSP,
    "WTHR": export_WTHR,
}

# Types that can't be meaningfully exported (skipped with note)
SKIP_TYPES = set()  # All types now exported

_WORKER_COUNT = worker_count()


def format_record(rec: Record, hdr_size: int = RECORD_HEADER_SIZE) -> str:
    """Format one record as a ---RECORD_BEGIN---...---RECORD_END--- block.

    A 24-byte header marks an FO3/FNV source, whose type exporter is
    followed by that game's extra fields.

    See: docs/commentary/tes4_export_falloutnv.md#a-shared-signature-is-not-a-shared-field
    """
    lines = ["---RECORD_BEGIN---"]
    lines.append(f"Signature={export_falloutnv.exported_signature(rec.type)}")
    lines.append(f"FormID={get_formid_str(rec.form_id)}")

    # EditorID in header for quick reference
    edid_sub = get_subrecord(rec, "EDID")
    if edid_sub:
        from .record_types.common import escape_value
        lines.append(f"EditorID={escape_value(get_string(edid_sub))}")

    lines.append(f"RecordFlags={rec.flags}")

    # Hierarchy context
    if rec.parent_wrld:
        lines.append(f"ParentWRLD={get_formid_str(rec.parent_wrld)}")
    if rec.parent_cell:
        lines.append(f"ParentCELL={get_formid_str(rec.parent_cell)}")
    if rec.parent_dial:
        lines.append(f"ParentDIAL={get_formid_str(rec.parent_dial)}")

    # Type-specific fields
    export_fn = EXPORT_DISPATCH.get(rec.type)
    if export_fn is None and hdr_size != RECORD_HEADER_SIZE:
        export_fn = export_falloutnv.base_exporter(rec.type)
    if export_fn:
        type_lines = export_fn(rec)
        drop = ("EditorID=",)
        if hdr_size != RECORD_HEADER_SIZE:
            drop += export_falloutnv.superseded_keys(rec)
        type_lines = [l for l in type_lines if not l.startswith(drop)]
        lines.extend(type_lines)
        if hdr_size != RECORD_HEADER_SIZE:
            lines.extend(export_falloutnv.export_lines(rec))
    else:
        # Unknown type - dump subrecord signatures and sizes
        lines.append(f"# Unknown record type: {rec.type}")
        for sub in rec.subrecords:
            if sub.type != "EDID":
                lines.append(f"{sub.type}.Size={len(sub.data)}")

    lines.append("---RECORD_END---")
    return "\n".join(lines)


def export_records_for_type(records: list, hdr_size: int = RECORD_HEADER_SIZE) -> str:
    """Export all records of a given type to a text string."""
    blocks = []
    for rec in records:
        blocks.append(format_record(rec, hdr_size))
    return "\n\n".join(blocks) + "\n"


def export_file(all_records: list, output_dir: str, type_filter: set = None,
                source_path: str = None, own_index: int = None):
    """
    Export parsed TES4 records to text format.

    Every record physically present in the file is exported. A record whose
    FormID carries a master's load-order index is an OVERRIDE of that master's
    record, and is just as much a part of this plugin as a new record — a
    translation plugin is almost entirely overrides. Filtering by load-order
    prefix would drop them (and the import relies on getting them: the master
    index survives remapping, so an override still points at the converted
    master's record rather than duplicating it).

    Args:
        all_records: List of Record objects from read_file()
        output_dir: Directory for output files
        type_filter: If set, only export these record types
        own_index: This file's own load-order index (= its master count), used
                   only to report how many records are overrides.
        source_path: Path to the source ESM/ESP binary. When given, formatting
                     runs across a process pool whose workers re-read each
                     record from their own mmap of the file — all_records may
                     then come from read_file(..., parse_subs=False). When
                     None, records must be fully parsed and are formatted
                     serially in-process.
    """

    # Group records by type
    by_type = defaultdict(list)
    for rec in all_records:
        sig = export_falloutnv.exported_signature(rec.type)
        if not type_filter or sig in type_filter:
            by_type[sig].append(rec)

    # Report counts, splitting new records from overrides of a master.
    total = sum(len(recs) for recs in by_type.values())
    print(f"  Exporting {total} records across {len(by_type)} types")
    for sig in sorted(by_type.keys()):
        recs = by_type[sig]
        overrides = (0 if own_index is None else
                     sum(1 for r in recs
                         if (r.form_id >> 24) & 0xFF != own_index))
        note = f" ({overrides} overrides)" if overrides else ""
        skip = " (SKIP)" if sig in SKIP_TYPES else ""
        print(f"    {sig}: {len(recs)}{note}{skip}")

    os.makedirs(output_dir, exist_ok=True)
    export_falloutnv.remove_aliased_files(output_dir)

    t_start = time.time()
    if source_path:
        refs = _export_per_type_parallel(by_type, output_dir, source_path)
    else:
        refs = _export_per_type_serial(by_type, output_dir, _source_header_size(source_path))
    asset_refs.write(output_dir, refs)
    nvse_events_falloutnv.rewrite(output_dir, by_type)
    print(f"  Asset paths named: {len(refs)}")

    t_end = time.time()
    print(f"  Export formatting/write took {t_end-t_start:.2f}s")


def _type_filepath(sig: str, output_dir: str) -> str:
    suffix = "_SKIP" if sig in SKIP_TYPES else ""
    return os.path.join(output_dir, f"{sig}{suffix}.txt")


def _source_header_size(source_path: str) -> int:
    """The record header size of a source binary, or the TES4 default without one."""
    if not source_path or not os.path.exists(source_path):
        return RECORD_HEADER_SIZE
    with open(source_path, "rb") as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            return detect_header_size(mm)
        finally:
            mm.close()


def _export_per_type_serial(by_type: dict, output_dir: str,
                            hdr_size: int = RECORD_HEADER_SIZE) -> set:
    """Format fully-parsed records in-process (fallback / test path); return the asset paths they name."""
    refs = set()
    for sig, records in by_type.items():
        filepath = _type_filepath(sig, output_dir)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(export_records_for_type(records, hdr_size))
        print(f"    Wrote {filepath} ({len(records)} records)")
        refs |= asset_refs.collect(records, text_encoding.decode)
    return refs


# --- Parallel formatting -----------------------------------------------------
# Formatting is pure-Python CPU work that holds the GIL, so threads pin one

# Target uncompressed bytes of source data per format job. Small enough that
# LAND/REFR spread over every core, big enough to amortise IPC.
_FORMAT_CHUNK_BYTES = 8 * 1024 * 1024
_FORMAT_CHUNK_RECORDS = 4000

# Per-worker-process mmap of the source file (initialized lazily).
_worker_mm = None
_worker_path = None

def _format_chunk_worker(args: tuple) -> tuple:
    """Format one chunk of records; returns (joined text blocks, asset paths they name).

    args = (source_path, code page, entries) with entries a list of
    (offset, parent_wrld, parent_cell, parent_dial, is_vwd).
    """
    global _worker_mm, _worker_path
    source_path, codec, entries = args
    text_encoding.use(codec)
    if _worker_path != source_path:
        if _worker_mm is not None:
            _worker_mm.close()
        with open(source_path, "rb") as f:
            # mmap keeps its own handle; safe after the with-block closes f.
            _worker_mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        _worker_path = source_path
    mm = _worker_mm
    n = len(mm)
    hdr_size = detect_header_size(mm)
    if hdr_size != RECORD_HEADER_SIZE:
        export_falloutnv.prepare_source(mm, n, hdr_size, source_path)

    blocks = []
    refs = set()
    for off, pw, pc, pd, vwd in entries:
        rec = _read_record(mm, off, n, hdr_size=hdr_size)
        rec.parent_wrld = pw
        rec.parent_cell = pc
        rec.parent_dial = pd
        rec.is_vwd = vwd
        blocks.append(format_record(rec, hdr_size))
        refs |= asset_refs.record_keys(rec, text_encoding.decode)
    return "\n\n".join(blocks), refs


def _export_per_type_parallel(by_type: dict, output_dir: str, source_path: str) -> set:
    """Write per-type files, formatting across a process pool; return the asset paths the records name.

    Jobs are emitted in per-type order and ProcessPoolExecutor.map preserves
    that order, so each output file's record order matches the serial path
    exactly; results stream to disk as they arrive.
    """
    jobs = []
    job_sigs = []
    codec = text_encoding.current()
    for sig, records in by_type.items():
        entries = []
        chunk_bytes = 0
        for rec in records:
            entries.append((rec.offset, rec.parent_wrld, rec.parent_cell,
                            rec.parent_dial, rec.is_vwd))
            chunk_bytes += rec.data_size
            if (chunk_bytes >= _FORMAT_CHUNK_BYTES
                    or len(entries) >= _FORMAT_CHUNK_RECORDS):
                jobs.append((source_path, codec, entries))
                job_sigs.append(sig)
                entries = []
                chunk_bytes = 0
        if entries:
            jobs.append((source_path, codec, entries))
            job_sigs.append(sig)

    workers = min(_WORKER_COUNT, max(1, len(jobs)))
    if workers <= 1:
        return _write_format_results(by_type, output_dir, job_sigs, map(_format_chunk_worker, jobs))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return _write_format_results(by_type, output_dir, job_sigs, ex.map(_format_chunk_worker, jobs))


def _write_format_results(by_type: dict, output_dir: str, job_sigs: list,
                          results) -> set:
    """Stream ordered chunk texts into per-type files; return the union of their asset paths."""
    cur_sig = None
    cur_file = None
    first_chunk = True

    def _close_current():
        if cur_file is not None:
            cur_file.write("\n")
            cur_file.close()
            print(f"    Wrote {_type_filepath(cur_sig, output_dir)} "
                  f"({len(by_type[cur_sig])} records)")

    refs = set()
    for sig, (text, chunk_refs) in zip(job_sigs, results):
        refs |= chunk_refs
        if sig != cur_sig:
            _close_current()
            cur_sig = sig
            cur_file = open(_type_filepath(sig, output_dir), "w",
                            encoding="utf-8")
            first_chunk = True
        if not first_chunk:
            cur_file.write("\n\n")
        cur_file.write(text)
        first_chunk = False
    _close_current()
    return refs


def use_source_codec(source_path: str, records: list) -> str:
    """Pick `source_path`'s code page from its `records`; decode in it from now on."""
    codec = text_encoding.choose(text_sample(source_path, records))
    text_encoding.use(codec)
    print(f"  Text code page: {codec}")
    return codec


def export_header(header: Record, output_dir: str):
    """Write the TES4 file header info."""
    filepath = os.path.join(output_dir, "_HEADER.txt")
    lines = []
    hedr = get_subrecord(header, "HEDR")
    if hedr and len(hedr.data) >= 12:
        lines.append(f"HEDR.Version={struct.unpack_from('<f', hedr.data, 0)[0]}")
        lines.append(f"HEDR.NumRecords={struct.unpack_from('<I', hedr.data, 4)[0]}")
        lines.append(f"HEDR.NextObjectID={struct.unpack_from('<I', hedr.data, 8)[0]}")

    cnam = get_subrecord(header, "CNAM")
    if cnam:
        lines.append(f"CNAM.Author={get_string(cnam)}")

    snam = get_subrecord(header, "SNAM")
    if snam:
        lines.append(f"SNAM.Description={get_string(snam)}")

    # Master files
    masts = [s for s in header.subrecords if s.type == "MAST"]
    for i, mast in enumerate(masts):
        lines.append(f"Master[{i}]={get_string(mast)}")

    lines.append(f"Flags={header.flags}")
    lines.append(f"{text_encoding.HEADER_KEY}={text_encoding.current()}")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"    Wrote {filepath}")


def main():
    parser = argparse.ArgumentParser(
        description="TES4 Export — Pure binary dump of Oblivion ESM/ESP to text"
    )
    parser.add_argument("input", help="Path to TES4 ESM/ESP file")
    parser.add_argument("--outdir", "-o", help="Output directory (default: export/<filename>/)")
    parser.add_argument("--types", "-t", nargs="+", help="Only export these record types")
    parser.add_argument("--list-types", action="store_true",
                        help="Just list record types and counts, don't export")

    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"Error: File not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    basename = os.path.basename(args.input)

    if args.outdir:
        output_dir = args.outdir
    else:
        output_dir = os.path.join("export", basename)

    type_filter = set(args.types) if args.types else None

    if args.list_types:
        header, all_records = read_file(args.input, parse_subs=False)
        by_type = defaultdict(int)
        for rec in all_records:
            by_type[rec.type] += 1
        print(f"Record types in {basename}:")
        for sig in sorted(by_type.keys()):
            handler = "✓" if sig in EXPORT_DISPATCH else "?"
            print(f"  {handler} {sig}: {by_type[sig]}")
        print(f"\nTotal: {len(all_records)} records, {len(by_type)} types")
        print(f"Handled: {sum(1 for s in by_type if s in EXPORT_DISPATCH)}/{len(by_type)} types")
        return

    # Full export. Subrecord parsing is skipped here — the format workers
    # re-read record data from their own mmap of the input file.
    print(f"Reading {basename}...")
    t0 = time.time()
    header, all_records = read_file(args.input, parse_subs=False)
    t1 = time.time()
    print(f"  Scanned {len(all_records)} records in {t1-t0:.2f}s")

    os.makedirs(output_dir, exist_ok=True)
    use_source_codec(args.input, all_records)
    export_header(header, output_dir)
    export_file(all_records, output_dir, type_filter,
                source_path=args.input,
                own_index=sum(1 for s in header.subrecords if s.type == "MAST"))


if __name__ == "__main__":
    main()
