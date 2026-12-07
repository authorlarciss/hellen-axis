"""Контракт delta для внешнего использования."""

from hellen_axis.delta.public import DeltaResolver as DeltaResolver
from hellen_axis.delta.public import IEntitySource as IEntitySource
from hellen_axis.delta.public import IProvider as IProvider
from hellen_axis.delta.public import IReferenceIndex as IReferenceIndex
from hellen_axis.delta.public import ISimilarityIndex as ISimilarityIndex
from hellen_axis.delta.public import IStorageEngine as IStorageEngine
from hellen_axis.delta.public import StorageQueryError as StorageQueryError
from hellen_axis.delta.public import UnsupportedCapabilityError as UnsupportedCapabilityError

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
