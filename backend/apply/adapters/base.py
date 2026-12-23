"""Contract of an adapter: one adapter for each recruitment system (ADR-0005).

The public actions examine the list of confirmed systems first (AC-39). A system adapter
overrides the `_` methods only. An action that it does not override is not supported.
"""
import httpx

from backend.apply.domain.shapes import FormStructure

# Systems with terms of use that the Job Seeker confirmed. Empty: no adapter reads or sends
CONFIRMED_SYSTEMS: frozenset[str] = frozenset()


class AdapterError(Exception):
    """An action cannot finish. `reason_code` is one of states.REASON_CODES (AC-10)."""

    def __init__(self, reason_code: str, detail: str = ""):
        super().__init__(f"{reason_code}: {detail}" if detail else reason_code)
        self.reason_code = reason_code


class Adapter:
    """An object of this class is the adapter of a system that has no adapter."""

    system = ""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None,
                 confirmed: frozenset[str] = CONFIRMED_SYSTEMS):
        self._transport = transport
        self._confirmed = confirmed

    async def read_form(self, url: str) -> FormStructure:
        self._require_confirmed()
        return await self._read_form(url)

    async def fill(self, page, content):
        self._require_confirmed()
        return await self._fill(page, content)

    async def submit(self, page):
        self._require_confirmed()
        return await self._submit(page)

    async def recognize_confirmation(self, page):
        self._require_confirmed()
        return await self._recognize_confirmation(page)

    def _require_confirmed(self) -> None:
        if self.system not in self._confirmed:
            raise AdapterError("channel_unsupported", "the terms of use are not confirmed")

    async def _read_form(self, url: str) -> FormStructure:
        raise AdapterError("channel_unsupported", "no adapter can read this form")

    async def _fill(self, page, content):
        raise AdapterError("channel_unsupported", "no adapter can fill this form")

    async def _submit(self, page):
        raise AdapterError("channel_unsupported", "no adapter can send this form")

    async def _recognize_confirmation(self, page):
        raise AdapterError("channel_unsupported", "no adapter knows this confirmation")
