"""Measures whether a bundle helps an agent answer questions about its source.

The question set (``eval/pyguide/questions.yaml``) was written from the source
before any bundle existed, and every answer cites verbatim evidence. Each
:class:`Condition` gives the answering model a different context:

* ``none``: no context, the model's own knowledge.
* ``raw``: the whole source document.
* ``bundle:<dir>``: the bundle used as an agent would: the model reads the
  index of concept titles and descriptions, picks up to three concepts, and
  answers from those files only.

Three scores per answer:

* ``judge``: a model grades the answer against the reference (correct = 1,
  partial = 0.5, wrong = 0).
* ``terms``: fraction of the question's ``must_include`` terms present.
Context size counts what the model read: for bundles, the index used for
routing plus the opened concepts.

* ``routing`` (bundle conditions only): whether the agent opened a concept
  that holds the evidence. The gold concepts come from the source outline:
  the planned concepts whose section text contains an evidence quote. No
  model is involved.

Model replies are cached by prompt hash in ``--cache``, so a committed cache
reproduces a run without API calls.

Usage::

    python scripts/evaluate_qa.py --questions eval/pyguide/questions.yaml \\
        --source eval/pyguide/source.md \\
        --condition none --condition raw \\
        --condition bundle:eval/pyguide/bundle-llm \\
        --condition bundle:eval/pyguide/bundle-verbatim \\
        --out eval/results/qa.json --cache eval/results/qa-cache
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from knowledge.compiler import Outline
from knowledge.okf import Bundle
from knowledge.sources import Fetched, Source, normalize_text

ANSWER_PROMPT = """\
Answer the question about the Google Python Style Guide in at most three \
sentences. Use only the context below when it is given. If the context does \
not contain the answer, say "not in context".

Context:
<<<
{context}
>>>

Question: {question}
"""

CLOSED_BOOK_PROMPT = """\
Answer the question about the Google Python Style Guide in at most three \
sentences, from what you know of the guide.

Question: {question}
"""

ROUTE_PROMPT = """\
You can open up to 3 concepts from a knowledge bundle to answer a question. \
Here is the bundle index: one line per concept, "id | title | description".

{index}

Question: {question}

Reply with only a JSON list of concept ids to open, most useful first."""

JUDGE_PROMPT = """\
Grade a candidate answer against a reference answer.

Question: {question}
Reference answer: {reference}
Key facts a correct answer must contain: {terms}
Candidate answer: {candidate}

"correct" means it states the reference's key facts and contradicts nothing; \
"partial" means some key facts are right and none contradicted; otherwise "wrong".

Your reply must start with the grade word, then " - " and one sentence of \
reason, for example: partial - It omits the second exception."""


class Model:
    """A cached model client."""

    def __init__(self, name: str, cache: Path) -> None:
        """Creates the client.

        Args:
            name: litellm model id.
            cache: Directory for cached replies.
        """
        self.name = name
        self.cache = cache
        self.calls = 0
        self.hits = 0
        self.used: set[str] = set()

    def ask(self, prompt: str, max_tokens: int = 400) -> str:
        """Returns the model's reply, from cache when available."""
        key = hashlib.sha256(f"{self.name}\x1f{prompt}".encode()).hexdigest()
        path = self.cache / f"{key}.json"
        self.used.add(path.name)
        if path.is_file():
            self.hits += 1
            return str(json.loads(path.read_text(encoding="utf-8"))["reply"])
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        reply = ""
        for _ in range(3):
            response = litellm.completion(
                model=self.name,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                timeout=120,
            )
            reply = str(response.choices[0].message.content or "")
            self.calls += 1
            if reply.strip():
                break
        if not reply.strip():
            return reply
        self.cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": self.name, "reply": reply}), encoding="utf-8")
        return reply


@dataclass
class Context:
    """What a condition gives the answering model for one question."""

    text: str
    opened: list[str] = field(default_factory=list)
    routing_chars: int = 0


class Condition:
    """A way of giving the model context. Subclasses choose the context."""

    name = ""

    def context(self, question: str, model: Model) -> Context:
        """Returns the context for a question."""
        raise NotImplementedError

    def prompt(self, question: str, context: Context) -> str:
        """The answering prompt."""
        return ANSWER_PROMPT.format(context=context.text, question=question)

    def routing_hit(self, context: Context, gold: set[str]) -> bool | None:
        """Whether a gold concept was opened; None when not applicable."""
        del context, gold
        return None


class NoContext(Condition):
    """The model answers from its own knowledge."""

    name = "none"

    def context(self, question: str, model: Model) -> Context:
        del question, model
        return Context("")

    def prompt(self, question: str, context: Context) -> str:
        del context
        return CLOSED_BOOK_PROMPT.format(question=question)


class RawSource(Condition):
    """The whole source document is the context."""

    name = "raw"

    def __init__(self, source: Path) -> None:
        """Reads the source.

        Args:
            source: Path of the source document.
        """
        self.text = source.read_text(encoding="utf-8")

    def context(self, question: str, model: Model) -> Context:
        del question, model
        return Context(self.text)


class BundleRouting(Condition):
    """The model routes through the bundle index, then reads chosen concepts."""

    def __init__(self, root: Path) -> None:
        """Loads the bundle.

        Args:
            root: Bundle root.
        """
        self.name = f"bundle:{root}"
        bundle = Bundle(root)
        self.concepts = {c.concept_id: c for c in bundle.concepts if c.is_current}
        self.index = "\n".join(
            f"{cid} | {c.title} | {c.description}" for cid, c in sorted(self.concepts.items())
        )

    def context(self, question: str, model: Model) -> Context:
        reply = model.ask(ROUTE_PROMPT.format(index=self.index, question=question), 200)
        match = re.search(r"\[.*?\]", reply, re.DOTALL)
        try:
            chosen = [str(x) for x in json.loads(match.group(0))] if match else []
        except json.JSONDecodeError:
            chosen = []
        ids = [cid.removesuffix(".md").lstrip("/") for cid in chosen]
        opened = [cid for cid in ids if cid in self.concepts][:3]
        parts = [
            f"## {self.concepts[cid].title}\n\n{self.concepts[cid].document.body}" for cid in opened
        ]
        text = "\n\n".join(parts) or "(nothing opened)"
        return Context(text, opened, routing_chars=len(self.index))

    def routing_hit(self, context: Context, gold: set[str]) -> bool | None:
        return bool(gold & set(context.opened))


def gold_concepts(source: Path, quotes: list[str]) -> set[str]:
    """Concept ids whose section (as planned from the source) holds a quote."""
    fetched = Fetched(str(source), source.read_text(encoding="utf-8"), "text/markdown")
    planned, _ = Outline(2).plan(Source.open(fetched))
    texts = {item.concept_id: normalize_text(item.section.text) for item in planned}
    return {cid for cid, text in texts.items() for q in quotes if normalize_text(q) in text}


class Evaluation:
    """Runs every question under every condition and scores the answers."""

    def __init__(
        self, questions: list[dict[str, Any]], answerer: Model, judge: Model, source: Path
    ) -> None:
        """Configures the run.

        Args:
            questions: Parsed question entries.
            answerer: Model that answers.
            judge: Model that grades.
            source: The source document, for gold concepts.
        """
        self.questions = questions
        self.gold = {
            q["id"]: gold_concepts(source, [str(e["quote"]) for e in q.get("evidence", [])])
            for q in questions
        }
        self.answerer = answerer
        self.judge = judge

    def score(self, condition: Condition, question: dict[str, Any]) -> dict[str, Any]:
        """Answers and scores one question under one condition."""
        context = condition.context(question["question"], self.answerer)
        answer = self.answerer.ask(condition.prompt(question["question"], context))
        terms = [str(t).lower() for t in question.get("must_include", [])]
        present = sum(1 for term in terms if term in answer.lower())
        verdict = self.judge.ask(
            JUDGE_PROMPT.format(
                question=question["question"],
                reference=question["answer"],
                terms=", ".join(terms),
                candidate=answer,
            ),
            1000,
        )
        grade_match = re.match(r"\W*(correct|partial|wrong)\b", verdict.strip().lower())
        grade = grade_match.group(1) if grade_match else "ungraded"
        return {
            "id": question["id"],
            "condition": condition.name,
            "answer": answer,
            "grade": grade,
            "judge": {"correct": 1.0, "partial": 0.5, "wrong": 0.0}.get(grade),
            "terms": present / len(terms) if terms else None,
            "verdict": verdict,
            "routing": condition.routing_hit(context, self.gold[question["id"]]),
            "gold": sorted(self.gold[question["id"]]),
            "opened": context.opened,
            "context_chars": len(context.text) + context.routing_chars,
        }

    def run(self, conditions: list[Condition], workers: int) -> list[dict[str, Any]]:
        """Scores every question under every condition."""
        jobs = [(c, q) for c in conditions for q in self.questions]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(lambda job: self.score(*job), jobs))

    @staticmethod
    def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Aggregates scores per condition."""
        summary: dict[str, dict[str, Any]] = {}
        for name in dict.fromkeys(row["condition"] for row in rows):
            mine = [row for row in rows if row["condition"] == name]
            hits = [row["routing"] for row in mine if row["routing"] is not None]
            terms = [row["terms"] for row in mine if row["terms"] is not None]
            graded = [row["judge"] for row in mine if row["judge"] is not None]
            summary[name] = {
                "questions": len(mine),
                "judge_accuracy": round(statistics.mean(graded), 3) if graded else None,
                "correct": sum(1 for r in mine if r["grade"] == "correct"),
                "partial": sum(1 for r in mine if r["grade"] == "partial"),
                "wrong": sum(1 for r in mine if r["grade"] == "wrong"),
                "ungraded": sum(1 for r in mine if r["grade"] == "ungraded"),
                "terms_recall": round(statistics.mean(terms), 3) if terms else None,
                "routing_hit_rate": round(sum(hits) / len(hits), 3) if hits else None,
                "mean_context_chars": round(statistics.mean(r["context_chars"] for r in mine)),
            }
        return summary


def condition_from(spec: str, source: Path) -> Condition:
    """Builds a condition from a ``--condition`` value."""
    if spec == "none":
        return NoContext()
    if spec == "raw":
        return RawSource(source)
    if spec.startswith("bundle:"):
        return BundleRouting(Path(spec.split(":", 1)[1]))
    raise SystemExit(f"unknown condition {spec!r}")


def main(argv: list[str] | None = None) -> int:
    """Runs the evaluation and writes the results."""
    parser = argparse.ArgumentParser(description="Question-answering evaluation of bundles.")
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--condition", action="append", required=True)
    parser.add_argument("--answer-model", default="anthropic/claude-sonnet-5-5")
    parser.add_argument("--judge-model", default="anthropic/claude-sonnet-5-5")
    parser.add_argument("--cache", type=Path, default=Path("eval/results/qa-cache"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument(
        "--prune", action="store_true", help="delete cached replies this run did not use"
    )
    args = parser.parse_args(argv)

    questions = yaml.safe_load(args.questions.read_text(encoding="utf-8"))["questions"]
    conditions = [condition_from(spec, args.source) for spec in args.condition]
    answerer = Model(args.answer_model, args.cache)
    judge = Model(args.judge_model, args.cache)
    evaluation = Evaluation(questions, answerer, judge, args.source)
    rows = evaluation.run(conditions, args.workers)
    summary = Evaluation.summarize(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "answer_model": args.answer_model,
        "judge_model": args.judge_model,
        "summary": summary,
        "rows": rows,
    }
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{'condition':<40} {'judge':>6} {'C/P/W':>9} {'terms':>6} {'route':>6} {'ctx':>8}")
    for name, item in summary.items():
        cpw = f"{item['correct']}/{item['partial']}/{item['wrong']}"
        terms = item["terms_recall"] if item["terms_recall"] is not None else "-"
        retrieval = item["routing_hit_rate"] if item["routing_hit_rate"] is not None else "-"
        print(
            f"{name:<40} {item['judge_accuracy']:>6} {cpw:>9} {terms!s:>6} {retrieval!s:>6} "
            f"{item['mean_context_chars']:>8}"
        )
    print(f"model calls: {answerer.calls + judge.calls}, cache hits: {answerer.hits + judge.hits}")
    if args.prune:
        used = answerer.used | judge.used
        stale = [path for path in args.cache.glob("*.json") if path.name not in used]
        for path in stale:
            path.unlink()
        print(f"pruned {len(stale)} unused cached replies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
