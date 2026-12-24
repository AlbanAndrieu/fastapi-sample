"""Wake slots of the TrueNAS status relay, in Europe/Paris wall-clock time."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# FastAPI Cloud Hobby counts awake replica-hours (180 h Nano) and always
# scales to zero; every accepted POST wakes Cloud. TrueNAS sends only at the
# owner's wake slots (one retry each); the rolling daily cap is a safety net.
# Décision propriétaire du 20/12 (F06/#458) : un créneau par heure au lieu de
# 4 par jour, soit 24 réveils Cloud par jour au lieu de 4 (x6), hors retries.
WAKE_HOURS = tuple(range(24))  # Europe/Paris, à chaque heure pile.
_WAKE_ZONE = ZoneInfo("Europe/Paris")


def next_wake(now: datetime) -> datetime:
    """First wake slot strictly after ``now``, in Europe/Paris wall-clock time."""
    local = now.astimezone(_WAKE_ZONE)
    for offset in (0, 1):
        day = local.date() + timedelta(days=offset)
        for hour in WAKE_HOURS:
            slot = datetime(day.year, day.month, day.day, hour, tzinfo=_WAKE_ZONE)
            # Comparer des instants réels : la 02:00 inexistante du passage à
            # l'heure d'été tombe sur l'instant de 03:00, sans double réveil.
            if slot.astimezone(timezone.utc) > now.astimezone(timezone.utc):
                return slot
    raise AssertionError("WAKE_HOURS must not be empty")
