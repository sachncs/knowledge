"""The ``knowledge`` command line.

Each subcommand is a :class:`Command` subclass that declares its arguments
and runs itself. Exit status: 0 success, 1 findings or pending changes that
the caller asked to fail on, 2 usage or runtime error.

::

    knowledge build  SOURCE BUNDLE [--offline | --model M] [--license SPDX]
    knowledge update SOURCE BUNDLE [--check]
    knowledge lint   BUNDLE [--format text|json|sarif] [--strict]
    knowledge status BUNDLE [--json] [--current]
    knowledge verify BUNDLE CONCEPT --by human:<id>
    knowledge deprecate BUNDLE CONCEPT [--superseded-by PATH | --purge]
    knowledge migrate BUNDLE
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, override

from knowledge.compiler import BuildResult, BundleMetadata, Change, Compiler, Outline, utc_now
from knowledge.corpus import Corpus
from knowledge.curate import Curator, Migrator
from knowledge.database import is_database, redact
from knowledge.exceptions import KnowledgeError
from knowledge.extract import CachedExtractor, Extractor, LlmExtractor, VerbatimExtractor
from knowledge.isolate import DEFAULT_LIMITS, Limits
from knowledge.ocr import BUDGET as OCR_BUDGET
from knowledge.okf import REPORTERS, Bundle, Linter, Timestamp
from knowledge.sources import MAX_DOCUMENT_BYTES, Fetcher
from knowledge.version import DEFAULT_MODEL, __version__

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_ERROR = 2


def parse_instant(text: str) -> dt.datetime:
    """Parses an RFC 3339 command-line instant.

    Args:
        text: For example ``2026-06-30T00:00:00Z``.

    Returns:
        The aware datetime.

    Raises:
        argparse.ArgumentTypeError: When the value is not a §5 timestamp.
    """
    moment = Timestamp.parse(text)
    if moment is None:
        raise argparse.ArgumentTypeError(f"{text!r} is not an RFC 3339 date-time with an offset")
    return moment


class Command:
    """A subcommand. Subclasses set ``name`` and ``help`` and override both methods."""

    name = ""
    help = ""

    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Adds the subcommand's arguments.

        Args:
            parser: The subcommand parser.
        """

    def run(self, args: argparse.Namespace) -> int:
        """Runs the subcommand.

        Args:
            args: Parsed arguments.

        Returns:
            The exit status.
        """
        raise NotImplementedError


class LintCommand(Command):
    """Checks a bundle against OKF v0.3."""

    name = "lint"
    help = "check a bundle against OKF v0.3"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("bundle", type=Path, help="bundle directory to check")
        parser.add_argument(
            "--format",
            choices=sorted(REPORTERS),
            default="text",
            help="output format: text, json (upstream validate.py shape), or sarif 2.1.0",
        )
        parser.add_argument("--strict", action="store_true", help="also fail on warnings")
        parser.add_argument("--now", type=parse_instant, help="instant for staleness checks")

    @override
    def run(self, args: argparse.Namespace) -> int:
        report = Linter(Bundle(args.bundle), args.now).run()
        print(REPORTERS[args.format]().render(report))
        return report.exit_code(strict=args.strict)


class BuildCommand(Command):
    """Compiles a source into a bundle, merging with what is already there."""

    name = "build"
    help = "compile a source document into an OKF bundle"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "source",
            help=(
                "URL or path of a Markdown, HTML, or PDF document, or a directory or "
                'quoted glob ("docs/**/*.pdf") of them; each document compiles under '
                "its own directory"
            ),
        )
        parser.add_argument(
            "bundle", type=Path, help="bundle directory; created, or merged into if it exists"
        )
        engine = parser.add_mutually_exclusive_group()
        engine.add_argument(
            "--model",
            default=os.environ.get("KNOWLEDGE_MODEL", DEFAULT_MODEL),
            help=f"litellm model id (default: $KNOWLEDGE_MODEL or {DEFAULT_MODEL})",
        )
        engine.add_argument(
            "--offline", action="store_true", help="copy sections verbatim; no model calls"
        )
        parser.add_argument("--depth", type=int, default=2, help="heading levels per concept")
        parser.add_argument("--title", help="bundle title, when the root index has none")
        parser.add_argument("--description", help="bundle description, when absent")
        parser.add_argument("--license", help="SPDX license of the bundle content, when absent")
        parser.add_argument("--source-url", help="canonical URL to record for a local source")
        parser.add_argument(
            "--source-modified", type=parse_instant, help="when the source last changed"
        )
        parser.add_argument(
            "--cache", type=Path, help="draft and OCR cache (default: BUNDLE/.knowledge/cache)"
        )
        parser.add_argument("--workers", type=int, default=4, help="concurrent model calls")
        parser.add_argument(
            "--review-every",
            type=int,
            metavar="DAYS",
            help="set stale_after this many days after each (re)generation; default: never",
        )
        parser.add_argument("--now", type=parse_instant, help="instant to record (for replays)")
        parser.add_argument(
            "--ocr",
            action="store_true",
            help="transcribe PDF pages with no text layer using the --model vision model",
        )
        parser.add_argument(
            "--ocr-budget",
            type=int,
            default=OCR_BUDGET,
            metavar="PAGES",
            help=f"most pages one run may send for OCR; 0 for no limit (default {OCR_BUDGET})",
        )
        limits = parser.add_argument_group("limits for untrusted documents")
        limits.add_argument(
            "--doc-timeout",
            type=float,
            default=DEFAULT_LIMITS.timeout,
            metavar="SECONDS",
            help="time to parse one document, and the database/store network timeout "
            f"(default {DEFAULT_LIMITS.timeout:g}; 0 with --doc-memory 0 parses in-process)",
        )
        limits.add_argument(
            "--doc-memory",
            type=int,
            default=DEFAULT_LIMITS.memory,
            metavar="MIB",
            help="memory to parse one document, enforced on Linux "
            f"(default {DEFAULT_LIMITS.memory})",
        )
        limits.add_argument(
            "--max-size",
            type=int,
            default=MAX_DOCUMENT_BYTES // 2**20,
            metavar="MIB",
            help=f"largest document read (default {MAX_DOCUMENT_BYTES // 2**20})",
        )
        parser.add_argument(
            "--strict",
            action="store_true",
            help="exit 1 if any document of the source was skipped",
        )
        parser.add_argument(
            "--report",
            type=Path,
            metavar="FILE",
            help="write a JSON report of every document's outcome (see docs: build report)",
        )
        parser.add_argument(
            "--sample",
            type=int,
            default=0,
            metavar="N",
            help="for a database, read row counts and N distinct values per column (default 0)",
        )
        parser.add_argument(
            "--storage-option",
            action="append",
            default=[],
            metavar="KEY=VALUE",
            help="fsspec option for s3://, gs://, az:// sources, e.g. endpoint_url=URL; repeatable",
        )

    def extractor(self, args: argparse.Namespace) -> Extractor:
        """Builds the extractor the flags ask for, wrapped in a cache."""
        inner: Extractor = VerbatimExtractor() if args.offline else LlmExtractor(args.model)
        cache = args.cache or args.bundle / ".knowledge" / "cache"
        return CachedExtractor(inner, cache)

    def compiler(self, args: argparse.Namespace) -> Compiler:
        """Builds a compiler from the flags."""
        now: dt.datetime | None = args.now
        return Compiler(
            self.extractor(args),
            outline=Outline(args.depth),
            clock=(lambda: now) if now is not None else utc_now,
            metadata=BundleMetadata(args.title, args.description, args.license),
            source_url=args.source_url,
            source_modified=args.source_modified,
            workers=args.workers,
            review_every=dt.timedelta(days=args.review_every) if args.review_every else None,
        )

    @override
    def run(self, args: argparse.Namespace) -> int:
        command = "check" if getattr(args, "check", False) else self.name
        compiler = self.compiler(args)
        ocr = None
        changes: list[Change] = []
        try:
            limits = Limits(args.doc_timeout, args.doc_memory)
            if args.ocr:
                from knowledge.ocr import vision_ocr

                cache = (args.cache or args.bundle / ".knowledge" / "cache") / "ocr"
                ocr = vision_ocr(args.model, cache, args.workers, args.ocr_budget)
            source = Corpus.open(
                args.source,
                Fetcher(max_bytes=args.max_size * 2**20),
                storage_options(args.storage_option),
                args.sample,
                ocr,
                limits,
            )
            changes = compiler.plan(source, args.bundle)
        except KnowledgeError as error:
            self.write_report(args, command, EXIT_ERROR, compiler, changes, None, ocr, error)
            raise
        for document in compiler.documents:
            if document.status == "skipped":
                problem = (document.detail or "").split(f"{document.relpath}: ", 1)[-1]
                print(f"skipped     {document.relpath}: {problem}", file=sys.stderr)
        if ocr is not None and ocr.pages:
            cached = getattr(ocr.transcriber, "hits", 0)
            print(
                f"ocr         {ocr.pages} page(s) transcribed, {cached} from cache", file=sys.stderr
            )
        skipped = any(document.status == "skipped" for document in compiler.documents)
        strict_failure = bool(args.strict and skipped)
        if command == "check":
            pending = [change for change in changes if change.verb != "unchanged"]
            for change in pending:
                print(change.describe())
            print(f"{len(pending)} pending change(s)")
            code = EXIT_FAIL if pending or strict_failure else EXIT_OK
            self.write_report(args, command, code, compiler, changes, None, ocr)
            return code
        result = compiler.apply(changes)
        for change in result.changes:
            if change.verb != "unchanged":
                print(change.describe())
        print(f"{result.summary()}; {len(result.files_written)} file(s) written")
        if skipped:
            print(
                f"{len(result.skipped)} document(s) skipped; their concepts were kept as they were",
                file=sys.stderr,
            )
        code = EXIT_FAIL if result.conflicts or strict_failure else EXIT_OK
        self.write_report(args, command, code, compiler, result.changes, result, ocr)
        return code

    @staticmethod
    def write_report(
        args: argparse.Namespace,
        command: str,
        code: int,
        compiler: Compiler,
        changes: list[Change],
        result: BuildResult | None,
        ocr: Any,
        error: KnowledgeError | None = None,
    ) -> None:
        """Writes the ``--report`` file, if one was asked for."""
        if args.report is None:
            return
        from knowledge import report

        counters = None
        if ocr is not None:
            cached = int(getattr(ocr.transcriber, "hits", 0))
            counters = {"pages": ocr.pages, "cached": cached, "budget": ocr.budget}
        data = report.report(
            command,
            public_location(args.source),
            code,
            compiler.documents,
            changes,
            result,
            counters,
            error,
        )
        report.write(args.report, data)


def public_location(location: str) -> str:
    """The source location with any database credentials removed."""
    if is_database(location) and not location.startswith("env:"):
        try:
            return redact(location)
        except KnowledgeError:
            return location.split("://", 1)[0] + "://"
    return location


def storage_options(pairs: list[str]) -> dict[str, object]:
    """Parses ``KEY=VALUE`` flags; values that read as JSON (true, 3) are typed."""
    options: dict[str, object] = {}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key:
            raise KnowledgeError(f"--storage-option needs KEY=VALUE, got {pair!r}")
        try:
            options[key] = json.loads(value)
        except ValueError:
            options[key] = value
    return options


class UpdateCommand(BuildCommand):
    """Like build, with a dry-run mode for CI."""

    name = "update"
    help = "update a bundle from its source; --check only reports pending changes"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        super().configure(parser)
        parser.add_argument(
            "--check", action="store_true", help="write nothing; exit 1 if the bundle is stale"
        )


class StatusCommand(Command):
    """Shows what a consumer would conclude about each concept."""

    name = "status"
    help = "show trust tier, freshness, lifecycle, and attestability per concept"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("bundle", type=Path, help="bundle directory")
        parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
        parser.add_argument("--current", action="store_true", help="only current concepts")
        parser.add_argument("--now", type=parse_instant, help="instant for staleness checks")

    @override
    def run(self, args: argparse.Namespace) -> int:
        rows = Curator(args.bundle, args.now).status(current_only=args.current)
        if args.json:
            print(json.dumps([row.as_dict() for row in rows], indent=2))
            return EXIT_OK
        width = max((len(row.concept_id) for row in rows), default=7)
        print(f"{'CONCEPT':<{width}}  {'TIER':<17}  {'FRESHNESS':<9}  {'STATUS':<10}  ATTESTABLE")
        for row in rows:
            if row.current_id is None:
                moved = " -> (no current version)"
            elif row.current_id != row.concept_id:
                moved = f" -> {row.current_id}"
            else:
                moved = ""
            print(
                f"{row.concept_id:<{width}}  {row.tier:<17}  {row.freshness:<9}  "
                f"{row.status:<10}  {'yes' if row.attestable else 'no'}{moved}"
            )
        return EXIT_OK


class VerifyCommand(Command):
    """Records a verification event."""

    name = "verify"
    help = "record that an actor confirmed a concept against its sources"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("bundle", type=Path, help="bundle directory")
        parser.add_argument(
            "concepts", nargs="+", metavar="CONCEPT", help="concept id, e.g. guides/install"
        )
        parser.add_argument("--by", required=True, help="actor, e.g. human:<id> (SPEC.md §7)")
        parser.add_argument(
            "--now", type=parse_instant, help="instant to record (default: the current time)"
        )

    @override
    def run(self, args: argparse.Namespace) -> int:
        curator = Curator(args.bundle, args.now)
        for concept_id in args.concepts:
            concept = curator.verify(concept_id, args.by)
            print(f"verified {concept.concept_id}: {concept.trust_tier.label}")
            generated_at = concept.generated_at
            if generated_at is not None and generated_at > curator.now:
                print(
                    f"note: generated.at ({Timestamp.format(generated_at)}) is later than now, "
                    "so this event is not current (SPEC.md section 5.3)",
                    file=sys.stderr,
                )
        return EXIT_OK


class DeprecateCommand(Command):
    """Retires a concept, or deletes it with --purge."""

    name = "deprecate"
    help = "retire a concept (status: deprecated), keeping the file"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("bundle", type=Path, help="bundle directory")
        parser.add_argument(
            "concepts", nargs="+", metavar="CONCEPT", help="concept id, e.g. guides/install"
        )
        target = parser.add_mutually_exclusive_group()
        target.add_argument("--superseded-by", help="path of the replacement concept")
        target.add_argument("--purge", action="store_true", help="delete the file instead")
        parser.add_argument(
            "--now", type=parse_instant, help="instant to log (default: the current time)"
        )

    @override
    def run(self, args: argparse.Namespace) -> int:
        curator = Curator(args.bundle, args.now)
        for concept_id in args.concepts:
            if args.purge:
                print(f"deleted {curator.purge(concept_id)}")
            else:
                concept = curator.deprecate(concept_id, args.superseded_by)
                print(f"deprecated {concept.concept_id}")
        return EXIT_OK


class MigrateCommand(Command):
    """Upgrades a knowledge 0.1 bundle to OKF v0.3."""

    name = "migrate"
    help = "upgrade a bundle written by knowledge 0.1 to OKF v0.3"

    @override
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("bundle", type=Path, help="bundle directory to upgrade in place")

    @override
    def run(self, args: argparse.Namespace) -> int:
        changed = Migrator(args.bundle).run()
        for path in changed:
            print(f"migrated {path}")
        print(f"{len(changed)} file(s) changed")
        return EXIT_OK


COMMANDS: tuple[Command, ...] = (
    BuildCommand(),
    UpdateCommand(),
    LintCommand(),
    StatusCommand(),
    VerifyCommand(),
    DeprecateCommand(),
    MigrateCommand(),
)


def parser() -> argparse.ArgumentParser:
    """Builds the argument parser with every subcommand."""
    root = argparse.ArgumentParser(
        prog="knowledge", description="Compile, lint, and curate OKF v0.3 knowledge bundles."
    )
    root.add_argument("--version", action="version", version=f"knowledge {__version__}")
    subcommands = root.add_subparsers(dest="command", required=True)
    for command in COMMANDS:
        sub = subcommands.add_parser(command.name, help=command.help)
        command.configure(sub)
        sub.set_defaults(handler=command)
    return root


def main(argv: list[str] | None = None) -> int:
    """Runs the CLI.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv``.

    Returns:
        The exit status.
    """
    args = parser().parse_args(argv)
    try:
        return int(args.handler.run(args))
    except (KnowledgeError, OSError) as error:
        print(f"knowledge: {error}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
