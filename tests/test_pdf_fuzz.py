"""Property test: no PDF bytes, however damaged, escape the failure contract.

Hypothesis corrupts the fixture PDFs (byte flips, truncation, spliced and
zeroed runs). Whatever it produces, reading must either return sections or
raise a FetchError with a known reason, within the time limit: never another
exception, which would kill a build. The large run over the pdf.js corpus
is ``scripts/evaluate_pdf.py fuzz``; this one keeps the property in CI.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

pytest.importorskip("pdfminer")

from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from knowledge.exceptions import FETCH_REASONS, FetchError  # noqa: E402
from knowledge.isolate import GRACE, Limits  # noqa: E402
from knowledge.pdf import PdfSource  # noqa: E402
from knowledge.sources import Fetched  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
SEEDS = [path.read_bytes() for path in sorted(FIXTURES.glob("*.pdf"))[:6]]
LIMITS = Limits(timeout=20, memory=1024)


@st.composite
def damaged(draw: st.DrawFn) -> bytes:
    data = bytearray(draw(st.sampled_from(SEEDS)))
    for _ in range(draw(st.integers(1, 4))):
        kind = draw(st.sampled_from(["flip", "truncate", "splice", "zero"]))
        at = draw(st.integers(0, len(data) - 1))
        if kind == "flip":
            data[at] = draw(st.integers(0, 255))
        elif kind == "truncate":
            del data[max(at, 1) :]
        elif kind == "splice":
            size = draw(st.integers(1, 2048))
            data[at:at] = data[at : at + size] * draw(st.integers(1, 4))
        else:
            size = draw(st.integers(1, 2048))
            data[at : at + size] = bytes(len(data[at : at + size]))
        if len(data) < 2:
            break
    return bytes(data)


@settings(
    max_examples=60,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
@given(damaged())
def test_damaged_pdfs_are_read_or_refused_with_a_reason(data: bytes) -> None:
    source = PdfSource(Fetched("fuzz.pdf", "", "application/pdf", data=data), limits=LIMITS)
    started = time.monotonic()
    try:
        source.sections()
    except FetchError as error:
        assert error.reason in FETCH_REASONS
        assert error.reason != "crash" or "internal error" not in str(error), str(error)
    assert time.monotonic() - started < LIMITS.timeout + GRACE + 5
