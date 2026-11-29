"""Command-line interface: python -m casta <command>."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from casta.app import Casta
from casta.ingestion import IngestionError
from casta.models import Entry
from casta.review import ExportBlocked, ReviewError


def _fmt_entry(e: Entry, app: Casta) -> str:
    lines = [
        f"{e.entry_id}  {e.date}  [{e.status}]  ({e.review_state})",
        f"    {e.description}",
        f"    source: {e.source_file} p.{e.source_page}",
    ]
    if e.parties:
        lines.append(f"    parties: {', '.join(e.parties)}")
    if e.conflict_with:
        lines.append("    ** CONFLICT: sources disagree; review both before approving **")
        for other_id in e.conflict_with:
            o = app.store.entries[other_id]
            lines.append(f"       vs {o.entry_id}: {o.date} per {o.source_file} p.{o.source_page}: {o.description}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="casta", description="Chronology Assembly & Source-Tagging Assistant")
    p.add_argument("--data-dir", default="casta_data", help="where entries, documents and the audit log live")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("authorize", help="grant a user access to a matter (prototype: no admin check)")
    s.add_argument("--matter", required=True)
    s.add_argument("--user", required=True)

    s = sub.add_parser("ingest", help="register a document and extract candidate entries")
    s.add_argument("file")
    s.add_argument("--matter", required=True)
    s.add_argument("--user", required=True)

    s = sub.add_parser("queue", help="show entries awaiting review")
    s.add_argument("--matter", required=True)
    s.add_argument("--user", required=True)

    s = sub.add_parser("approve")
    s.add_argument("entry")
    s.add_argument("--user", required=True)
    s.add_argument("--ack-conflict", action="store_true", help="required when the entry has a conflict flag")

    s = sub.add_parser("reject")
    s.add_argument("entry")
    s.add_argument("--user", required=True)
    s.add_argument("--reason", required=True)

    s = sub.add_parser("edit")
    s.add_argument("entry")
    s.add_argument("--user", required=True)
    s.add_argument("--date")
    s.add_argument("--description")
    s.add_argument("--status")

    s = sub.add_parser("export", help="export approved entries only")
    s.add_argument("--matter", required=True)
    s.add_argument("--user", required=True)
    s.add_argument("--format", choices=["md", "json"], default="md")

    s = sub.add_parser("audit", help="print the audit log")
    s.add_argument("--matter")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=data_dir / "casta.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = Casta(data_dir)
    try:
        if args.cmd == "authorize":
            app.authorize(args.matter, args.user)
            print(f"{args.user} authorized on {args.matter}")
        elif args.cmd == "ingest":
            r = app.ingest(args.file, args.matter, args.user)
            print(f"Registered {r.filename} as {r.doc_id} using the {app.extractor.name} extractor ({r.attempts} attempt(s)).")
            print(f"{len(r.entries)} entr{'y' if len(r.entries) == 1 else 'ies'} proposed, all AI-generated and UNVERIFIED, awaiting review:")
            for e in r.entries:
                print(_fmt_entry(e, app))
            if r.dropped:
                print(f"{len(r.dropped)} candidate(s) dropped by the self-check:")
                for d in r.dropped:
                    print("   - " + "; ".join(d["errors"]))
        elif args.cmd == "queue":
            entries = app.queue(args.matter, args.user)
            print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'} awaiting review (AI-generated, unverified):")
            for e in entries:
                print(_fmt_entry(e, app))
        elif args.cmd == "approve":
            e = app.review.approve(args.entry, args.user, acknowledge_conflict=args.ack_conflict)
            print(f"{e.entry_id} approved by {args.user}")
        elif args.cmd == "reject":
            e = app.review.reject(args.entry, args.user, args.reason)
            print(f"{e.entry_id} rejected by {args.user}: {e.reject_reason}")
        elif args.cmd == "edit":
            changes = {k: getattr(args, k) for k in ("date", "description", "status") if getattr(args, k)}
            e = app.review.edit(args.entry, args.user, **changes)
            print(f"{e.entry_id} edited (still pending review)")
        elif args.cmd == "export":
            print(app.export(args.matter, args.user, args.format), end="")
        elif args.cmd == "audit":
            for row in app.store.read_audit(args.matter):
                print(json.dumps(row, sort_keys=True))
    except (IngestionError, ReviewError, ExportBlocked, PermissionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0
