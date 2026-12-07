"""tau/alpha: артефакты, адресуемые содержимым."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    Artifact,
    ArtifactRef,
    ArtifactWrite,
    Derivation,
    DomainError,
    ErrorCode,
    content_hash_of,
    make_artifact,
)


def test_content_hash_and_artifact() -> None:
    data = b"hello"
    digest = content_hash_of(data)
    artifact = make_artifact(data, "text/plain")
    assert artifact.content_hash == digest
    assert artifact.size == len(data)
    assert artifact.data == data


def test_artifact_rejects_wrong_hash() -> None:
    with pytest.raises(ValueError, match="sha256"):
        Artifact(content_hash="0" * 64, media_type="text/plain", data=b"hello")


def test_artifact_ref_validation() -> None:
    derivation = Derivation(plugin="embedder", version="1", at=datetime.now(UTC))
    reference = ArtifactRef(
        content_hash="a" * 64, media_type="text/plain", size=3, derived_by=derivation
    )
    assert reference.derived_by == derivation
    with pytest.raises(ValueError, match="sha256"):
        ArtifactRef(content_hash="x", media_type="text/plain", size=1)
    with pytest.raises(ValueError, match="size"):
        ArtifactRef(content_hash="a" * 64, media_type="text/plain", size=-1)


def test_artifact_write_result() -> None:
    reference = ArtifactRef(content_hash="a" * 64, media_type="text/plain", size=1)
    assert ArtifactWrite.stored(reference).ok
    error = DomainError(code=ErrorCode.ARTIFACT_SIZE_MISMATCH, detail="bad")
    failed = ArtifactWrite.failed(error)
    assert not failed.ok
    assert failed.errors == (error,)
