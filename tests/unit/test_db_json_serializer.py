"""Contrat du sérialiseur JSON des colonnes SQLAlchemy (remplaçant d'orjson)."""

import json
from datetime import date, datetime, timezone

import pytest

from nabla.api.db.database import json_column_serializer


def test_naive_datetime_is_serialized_as_utc_like_orjson_opt_naive_utc() -> None:
    payload = json.loads(json_column_serializer({"at": datetime(2026, 12, 22, 10, 0)}))
    assert payload == {"at": "2026-12-22T10:00:00+00:00"}


def test_aware_datetime_and_date_keep_their_iso_form() -> None:
    aware = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    assert json_column_serializer([aware, date(2026, 12, 22)]) == '["2026-12-22T10:00:00+00:00","2026-12-22"]'


def test_numpy_like_values_use_tolist() -> None:
    class Array:
        def tolist(self) -> list[int]:
            return [1, 2]

    assert json_column_serializer({"v": Array()}) == '{"v":[1,2]}'


def test_unknown_types_are_rejected() -> None:
    with pytest.raises(TypeError):
        json_column_serializer({"v": object()})
