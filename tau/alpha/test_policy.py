"""tau/alpha: KindPolicy и StorageSchema.kind_policies."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    AxisDefinition,
    AxisKind,
    DeleteMode,
    Kind,
    KindPolicy,
    MutationMode,
    StorageSchema,
)


def test_policy_defaults() -> None:
    policy = KindPolicy(kind=Kind("note"))
    assert policy.mutation is MutationMode.MUTABLE
    assert policy.delete is DeleteMode.TOMBSTONE


def test_policy_accepts_string_values() -> None:
    policy = KindPolicy(
        kind="agent.turn",  # type: ignore[arg-type]
        mutation="append_only",  # type: ignore[arg-type]
        delete="forbid",  # type: ignore[arg-type]
    )
    assert policy.kind == Kind("agent.turn")
    assert policy.mutation is MutationMode.APPEND_ONLY
    assert policy.delete is DeleteMode.FORBID


def test_policy_rejects_bad_enum() -> None:
    with pytest.raises(ValueError):
        KindPolicy(kind=Kind("note"), mutation="unknown")  # type: ignore[arg-type]


def test_schema_policies_default_and_lookup() -> None:
    policy = KindPolicy(kind=Kind("agent.turn"), mutation=MutationMode.APPEND_ONLY)
    schema = StorageSchema(kind_policies=(policy,))
    assert schema.policy(Kind("agent.turn")) == policy
    unknown = schema.policy("unknown")
    assert unknown.mutation is MutationMode.MUTABLE
    assert unknown.delete is DeleteMode.TOMBSTONE


def test_schema_rejects_duplicate_policies() -> None:
    one = KindPolicy(kind=Kind("note"))
    with pytest.raises(ValueError, match="duplicate kind policies"):
        StorageSchema(kind_policies=(one, one))


def test_schema_with_policy_and_preservation() -> None:
    schema = StorageSchema()
    policy = KindPolicy(kind=Kind("note"), mutation=MutationMode.IMMUTABLE)
    with_policy = schema.with_policy(policy)
    assert with_policy.policy(Kind("note")) == policy
    with_axis = with_policy.with_axis(AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL))
    assert with_axis.kind_policies == (policy,)
    versioned = with_axis.with_version(2)
    assert versioned.kind_policies == (policy,)
    with pytest.raises(ValueError, match="already exists"):
        with_policy.with_policy(policy)
