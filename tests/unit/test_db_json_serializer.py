"""Sérialiseur JSON SQLAlchemy sans orjson : mêmes sorties pour les types qu'orjson gérait."""

import json
from datetime import UTC, datetime

import pytest

from nabla.api.db.database import json_serializer
from nabla.api.demo.models import SensorReading


class _NumpyLike:
    def tolist(self):
        return [1, 2]


def test_naive_datetime_is_serialized_as_utc() -> None:
    assert json.loads(json_serializer({"at": datetime(2026, 12, 22, 9, 0)})) == {"at": "2026-12-22T09:00:00+00:00"}


def test_aware_datetime_keeps_its_offset() -> None:
    assert json_serializer(datetime(2026, 12, 22, 9, 0, tzinfo=UTC)) == '"2026-12-22T09:00:00+00:00"'


def test_array_like_values_use_tolist() -> None:
    assert json_serializer({"v": _NumpyLike()}) == '{"v": [1, 2]}'


def test_unknown_type_is_rejected() -> None:
    with pytest.raises(TypeError, match="object is not JSON serializable"):
        json_serializer(object())


def test_sensor_reading_to_json_serializes_columns() -> None:
    reading = SensorReading(timestamp=datetime(2026, 12, 22, 9, 0), temperature=20.5, humidity=50.0, pressure=1013.0, status="normal")
    assert json.loads(reading.toJSON()) == {
        "humidity": 50.0,
        "id": None,
        "pressure": 1013.0,
        "status": "normal",
        "temperature": 20.5,
        "timestamp": "2026-12-22 09:00:00",
    }
