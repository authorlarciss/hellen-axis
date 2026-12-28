"""tau/alpha: SimilarHit archive_id metadata."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import EntityId, SimilarHit


def test_similar_hit_archive_default_and_validation() -> None:
    hit = SimilarHit(id=EntityId("e-1"), score=0.5)
    assert hit.archive_id == "legacy"
    custom = SimilarHit(id=EntityId("e-1"), score=0.5, archive_id="archive-a")
    assert custom.archive_id == "archive-a"
    with pytest.raises(ValueError):
        SimilarHit(id=EntityId("e-1"), score=0.5, archive_id="bad id")
