"""Regenerates the reference parts of the docs from the code.

The CLI page's option tables come from the argparse parser, and the Python
API page's ``Knowledge`` section, limits, and failure reasons come from
signatures and docstrings, so the docs cannot drift from the code. Only the
regions between ``<!-- BEGIN GENERATED: NAME -->`` and
``<!-- END GENERATED: NAME -->`` are rewritten; everything else is prose.

Usage:
    python scripts/gen_reference.py           # rewrite the pages
    python scripts/gen_reference.py --check   # exit 1 if a page is stale (CI)
"""

from __future__ import annotations

import argparse
import inspect
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from knowledge import FETCH_REASONS, Knowledge, Limits, cli  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.report import FORMAT, SCHEMA  # noqa: E402

DOCS = ROOT / "site" / "src" / "pages" / "docs"
REGION = re.compile(
    r"(<!-- BEGIN GENERATED: (?P<name>[\w-]+) -->\n)"
    r"(?P<body>.*?)"
    r"(<!-- END GENERATED: (?P=name) -->)",
    re.S,
)

#: What each reason code means for a user, and what to do about it. The
#: troubleshooting page renders this; a test checks every code is here.
REASONS = {
    "unreadable": (
        "The file or URL could not be read: missing, no permission, or a network error "
        "after retries.",
        "Check the path or URL; for URLs, retry or raise the fetcher timeout.",
    ),
    "missing-extra": (
        "The document needs an optional dependency that is not installed.",
        "Install the extra the message names, such as `pip install 'knowledge[pdf]'`.",
    ),
    "config": (
        "The source location or its options are malformed, such as a database URL "
        "SQLAlchemy cannot parse or an `env:NAME` variable that is not set.",
        "Fix the location or option the message names.",
    ),
    "empty": (
        "A folder, glob, or bucket prefix holds no supported documents.",
        "Check the path or pattern; supported are Markdown, HTML, and PDF.",
    ),
    "too-large": (
        "The document is larger than `--max-size` (default 200 MiB), or a PDF has more "
        "pages than the reader accepts.",
        "Raise `--max-size` if the document is trusted, or split it.",
    ),
    "encrypted": (
        "The PDF is encrypted with a password.",
        "Decrypt it first, for example `qpdf --decrypt --password=... in.pdf out.pdf`.",
    ),
    "parse": (
        "The document is damaged or not what its extension says.",
        "Open it in a viewer; re-export or repair it (`qpdf in.pdf out.pdf`).",
    ),
    "no-text": (
        "The PDF has no text layer: it is scanned, or its text is drawn as shapes.",
        "Pass `--ocr` to transcribe the pages with a vision model (sends page images "
        "to the model provider).",
    ),
    "timeout": (
        "Parsing took longer than `--doc-timeout` (default 120 s); the worker was stopped.",
        "Raise `--doc-timeout` for large trusted documents.",
    ),
    "memory": (
        "Parsing needed more than `--doc-memory` (default 2048 MiB). Enforced on Linux.",
        "Raise `--doc-memory` for large trusted documents.",
    ),
    "crash": (
        "The reader process died, or an internal error occurred while parsing.",
        "Report it with the document if you can share it; the rest of the build is unaffected.",
    ),
    "ocr": (
        "The vision model call failed, or a page could not be rendered for it.",
        "Check the model id and API key; failed pages are retried on the next build.",
    ),
    "budget": (
        "OCR would exceed `--ocr-budget` pages for this build (default 500).",
        "Raise `--ocr-budget`, or run the build again: documents already built are not "
        "read again, so each run continues where the last one stopped.",
    ),
}


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def option_name(action: argparse.Action) -> str:
    if not action.option_strings:
        return f"`{(action.metavar or action.dest).upper()}`"
    names = ", ".join(action.option_strings)
    if action.nargs == 0:
        return f"`{names}`"
    if action.choices:
        return f"`{names} {{{','.join(sorted(map(str, action.choices)))}}}`"
    return f"`{names} {action.metavar or action.dest.upper()}`"


def option_help(action: argparse.Action) -> str:
    if not action.help:
        return ""
    return cell(action.help % {"default": action.default, "prog": "knowledge"})


def groups(parser: argparse.ArgumentParser) -> Iterator[tuple[str, list[argparse.Action]]]:
    """Argument groups with their actions: arguments and options first, as one."""
    main: list[argparse.Action] = []
    named = []
    for group in parser._action_groups:
        actions = [a for a in group._group_actions if not isinstance(a, argparse._HelpAction)]
        if group.title in ("positional arguments", "options"):
            main += actions
        elif actions:
            named.append((group.title or "", actions))
    yield "", main
    yield from named


def cli_table(command: cli.Command) -> str:
    parser = argparse.ArgumentParser(prog=f"knowledge {command.name}", add_help=False)
    command.configure(parser)
    out = []
    for title, actions in groups(parser):
        if title:
            out.append(f"\n{title[0].upper()}{title[1:]}:\n")
        out.append("| Argument | Meaning |\n|---|---|")
        out += [f"| {option_name(a)} | {option_help(a)} |" for a in actions]
    return "\n".join(out).strip() + "\n"


def parse_docstring(doc: str) -> tuple[str, dict[str, list[tuple[str, str]] | str]]:
    """Splits a Google-style docstring into its prose and its sections."""
    lines = inspect.cleandoc(doc).splitlines()
    prose: list[str] = []
    sections: dict[str, Any] = {}
    current: str | None = None
    for line in lines:
        header = re.fullmatch(r"(Args|Returns|Raises|Attributes|Example)::?", line.strip())
        if header and not line.startswith(" "):
            current = header.group(1)
            sections[current] = []
        elif current is None:
            prose.append(line)
        else:
            sections[current].append(line)
    parsed: dict[str, list[tuple[str, str]] | str] = {}
    for name, body in sections.items():
        if name in ("Args", "Raises", "Attributes"):
            items: list[tuple[str, str]] = []
            for line in body:
                match = re.match(r"    (\*{0,2}[\w.]+)(?: \([^)]*\))?: (.*)", line)
                if match:
                    items.append((match.group(1), match.group(2)))
                elif items and line.strip():
                    items[-1] = (items[-1][0], f"{items[-1][1]} {line.strip()}")
            parsed[name] = items
        else:
            parsed[name] = " ".join(line.strip() for line in body if line.strip())
    return "\n".join(prose).strip(), parsed


def rst_to_md(text: str) -> str:
    text = re.sub(r":(?:meth|class|mod|func|attr|data|exc|obj):`~?([^`]+)`", r"`\1`", text)
    return text.replace("``", "`")


def annotation(value: Any) -> str:
    return value if isinstance(value, str) else inspect.formatannotation(value)


def parameter(param: inspect.Parameter) -> str:
    text = param.name
    if param.annotation is not inspect.Parameter.empty:
        text += f": {annotation(param.annotation)}"
    if param.default is not inspect.Parameter.empty:
        text += f" = {param.default!r}"
    return text


def signature(name: str, function: Callable[..., Any]) -> str:
    sig = inspect.signature(function)
    parts = [parameter(p) for p in sig.parameters.values() if p.name != "self"]
    returns = sig.return_annotation
    constructor = function.__name__ == "__init__"
    tail = "" if constructor or returns is inspect.Signature.empty else f" -> {annotation(returns)}"
    one = f"{name}({', '.join(parts)}){tail}"
    if len(one) <= 88:
        return one
    inner = "".join(f"    {part},\n" for part in parts)
    return f"{name}(\n{inner}){tail}"


def document(name: str, function: Callable[..., Any], level: str = "###") -> str:
    prose, sections = parse_docstring(function.__doc__ or "")
    out = [f"{level} `{name}`", "", "```python", signature(name, function), "```", ""]
    if prose:
        out += [rst_to_md(prose), ""]
    for title in ("Args", "Returns", "Raises"):
        value = sections.get(title)
        if not value:
            continue
        if isinstance(value, str):
            out += [f"**{title}:** {rst_to_md(value)}", ""]
        else:
            header = "Argument" if title == "Args" else "Exception"
            out += [f"| {header} | Meaning |", "|---|---|"]
            out += [f"| `{key}` | {cell(rst_to_md(text))} |" for key, text in value]
            out.append("")
    return "\n".join(out)


def api_knowledge() -> str:
    parts = [document("Knowledge", Knowledge.__init__, "##")]
    for name in ("build", "check", "lint", "status", "verify", "deprecate", "migrate"):
        parts.append(document(name, getattr(Knowledge, name)))
    parts.append("`update` is the same method as `build`.\n")
    return "\n".join(parts)


def api_limits() -> str:
    prose, sections = parse_docstring(Limits.__doc__ or "")
    out = ["```python", f"Limits(timeout={Limits().timeout}, memory={Limits().memory})", "```", ""]
    out += [rst_to_md(prose), ""]
    attributes = sections.get("Attributes")
    if isinstance(attributes, list) and attributes:
        out += ["| Field | Meaning |", "|---|---|"]
        out += [f"| `{key}` | {cell(rst_to_md(text))} |" for key, text in attributes]
    return "\n".join(out).strip() + "\n"


def reasons_table() -> str:
    missing = set(FETCH_REASONS) - set(REASONS)
    if missing:
        raise SystemExit(f"scripts/gen_reference.py: no explanation for {sorted(missing)}")
    out = ["| Reason | What happened | What to do |", "|---|---|---|"]
    out += [f"| `{code}` | {REASONS[code][0]} | {REASONS[code][1]} |" for code in FETCH_REASONS]
    return "\n".join(out) + "\n"


def report_schema() -> str:
    import json

    return f"Format `{FORMAT}`:\n\n```json\n{json.dumps(SCHEMA, indent=2)}\n```\n"


def fetch_error() -> str:
    prose, _ = parse_docstring(FetchError.__doc__ or "")
    return rst_to_md(prose) + "\n"


def regions() -> dict[str, dict[str, str]]:
    """Generated text by page and region name."""
    tables = {f"cli-{command.name}": cli_table(command) for command in cli.COMMANDS}
    return {
        "cli.md": tables,
        "api.md": {
            "api-knowledge": api_knowledge(),
            "api-limits": api_limits(),
            "api-fetch-error": fetch_error(),
        },
        "troubleshooting.md": {"reasons": reasons_table()},
        "build-report.md": {"report-schema": report_schema(), "reasons": reasons_table()},
    }


def render(text: str, generated: dict[str, str], page: str) -> str:
    found = {match.group("name") for match in REGION.finditer(text)}
    missing = set(generated) - found
    if missing:
        raise SystemExit(f"{page}: no region for {sorted(missing)}")

    def replace(match: re.Match[str]) -> str:
        name = match.group("name")
        if name not in generated:
            raise SystemExit(f"{page}: unknown generated region {name!r}")
        return f"{match.group(1)}\n{generated[name].strip()}\n\n{match.group(4)}"

    return REGION.sub(replace, text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a page is stale")
    args = parser.parse_args()
    stale = []
    for page, generated in regions().items():
        path = DOCS / page
        text = path.read_text(encoding="utf-8")
        new = render(text, generated, page)
        if new != text:
            stale.append(page)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    verb = "stale" if args.check else "updated"
    for page in stale:
        print(f"{verb}: site/src/pages/docs/{page}")
    if args.check and stale:
        print("run: python scripts/gen_reference.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
