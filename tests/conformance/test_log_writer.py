"""LogFile.with_entries: how producers add to ``log.md`` (SPEC.md section 9)."""

from __future__ import annotations

import datetime as dt

import pytest

from knowledge.okf.files import LogFile

DAY = dt.date(2026, 12, 8)
EARLIER = dt.date(2026, 11, 2)


@pytest.mark.clause("OKF-9-date-headings")
def test_first_entry_creates_the_log() -> None:
    assert LogFile.with_entries(None, DAY, ["* one"]) == "# Update Log\n\n## 2026-12-08\n* one\n"


@pytest.mark.clause("OKF-9-date-headings")
def test_new_date_goes_before_older_dates() -> None:
    text = "# Update Log\n\n## 2026-11-02\n* old\n"

    assert LogFile.with_entries(text, DAY, ["* new"]) == (
        "# Update Log\n\n## 2026-12-08\n* new\n\n## 2026-11-02\n* old\n"
    )


@pytest.mark.clause("OKF-9-date-headings")
def test_same_date_adds_entries_at_the_top_of_that_date() -> None:
    text = "# Update Log\n\n## 2026-12-08\n* first\n\n## 2026-11-02\n* old\n"

    assert LogFile.with_entries(text, DAY, ["* second", "* third"]) == (
        "# Update Log\n\n## 2026-12-08\n* second\n* third\n* first\n\n## 2026-11-02\n* old\n"
    )


@pytest.mark.clause("OKF-9-date-headings")
def test_log_without_dates_gets_a_heading_after_its_title() -> None:
    assert LogFile.with_entries("# History\n", EARLIER, ["* x"]) == (
        "# History\n\n## 2026-11-02\n* x\n"
    )
