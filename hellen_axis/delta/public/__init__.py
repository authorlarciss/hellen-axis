"""Публичный API модуля delta: порты и эталонное хранилище."""

from __future__ import annotations

from hellen_axis.delta.public.errors import StorageQueryError as StorageQueryError
from hellen_axis.delta.public.errors import (
    UnsupportedCapabilityError as UnsupportedCapabilityError,
)
from hellen_axis.delta.public.interfaces import IEntitySource as IEntitySource
from hellen_axis.delta.public.interfaces import IProvider as IProvider
from hellen_axis.delta.public.interfaces import IReferenceIndex as IReferenceIndex
from hellen_axis.delta.public.interfaces import ISimilarityIndex as ISimilarityIndex
from hellen_axis.delta.public.interfaces import IStorageEngine as IStorageEngine
from hellen_axis.delta.public.resolver import DeltaResolver as DeltaResolver

__all__ = [
    "DeltaResolver",
    "IEntitySource",
    "IProvider",
    "IReferenceIndex",
    "ISimilarityIndex",
    "IStorageEngine",
    "StorageQueryError",
    "UnsupportedCapabilityError",
]
