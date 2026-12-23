"""Registry of the adapters (ADR-0005)."""
import httpx

from backend.apply.adapters.base import CONFIRMED_SYSTEMS, Adapter
from backend.apply.adapters.greenhouse import GreenhouseAdapter
from backend.apply.adapters.personio import PersonioAdapter

_ADAPTERS = {adapter.system: adapter for adapter in (GreenhouseAdapter, PersonioAdapter)}


def get_adapter(ats: str, transport: httpx.AsyncBaseTransport | None = None,
                confirmed: frozenset[str] = CONFIRMED_SYSTEMS) -> Adapter:
    """The adapter of one system. An unknown system gets one that supports no action."""
    return _ADAPTERS.get(ats, Adapter)(transport=transport, confirmed=confirmed)
