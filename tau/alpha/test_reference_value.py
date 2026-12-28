"""tau/alpha: ReferenceValue.archive_id и ReferenceLink archive metadata."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import EntityId, ReferenceLink, ReferenceValue


def test_reference_value_archive_id_default_and_validation() -> None:
    same = ReferenceValue(target=EntityId("t-1"))
    assert same.archive_id is None
    cross = ReferenceValue(target=EntityId("t-1"), archive_id="archive-b")
    assert cross.archive_id == "archive-b"
    with pytest.raises(ValueError):
        ReferenceValue(target=EntityId("t-1"), archive_id="bad id")
    with pytest.raises(ValueError):
        ReferenceValue(target=EntityId("t-1"), archive_id="../escape")


def test_reference_link_source_archive() -> None:
    link = ReferenceLink(axis="ref", entity_id=EntityId("s-1"))
    assert link.archive_id == "legacy"
    assert link.source_archive_id == "legacy"
    cross = ReferenceLink(axis="ref", entity_id=EntityId("s-1"), archive_id="archive-a")
    assert cross.archive_id == "archive-a"
    assert cross.source_archive_id == "archive-a"
    with pytest.raises(ValueError):
        ReferenceLink(axis="ref", entity_id=EntityId("s-1"), archive_id="bad id")
