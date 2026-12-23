"""T19, T21: the adapter contract. Each scenario runs for each adapter of the registry.

Sources: ADR-0005, spec §5 (AC-39).
"""
import httpx
import pytest

SYSTEMS = {
    "greenhouse": "https://boards.greenhouse.io/acme-test/jobs/1234567",
    "personio": "https://acme-test.jobs.personio.de/job/1234567",
}
ACTIONS = ("read_form", "fill", "submit", "recognize_confirmation")


class _NoRequest(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        raise AssertionError("the adapter sent a request")


class _UntouchedPage:
    def __getattr__(self, name):
        raise AssertionError(f"the adapter used the page: {name}")


@pytest.fixture(params=sorted(SYSTEMS))
def system(request):
    return request.param


def test_registry_gives_the_adapter_of_the_system(system):
    from backend.apply.adapters import get_adapter

    assert get_adapter(system).system == system


def test_adapter_has_each_action_behind_the_gate(system):
    from backend.apply.adapters import get_adapter
    from backend.apply.adapters.base import Adapter

    adapter = type(get_adapter(system))

    for action in ACTIONS:
        assert getattr(adapter, f"_{action}") is not getattr(Adapter, f"_{action}"), action
        assert getattr(adapter, action) is getattr(Adapter, action), action


@pytest.mark.parametrize("action", ACTIONS)
async def test_default_list_stops_each_action(system, action):
    """AC-39: no system is confirmed, so no adapter reads, fills or sends."""
    from backend.apply.adapters import CONFIRMED_SYSTEMS, get_adapter
    from backend.apply.adapters.base import AdapterError

    adapter = get_adapter(system, transport=_NoRequest())
    args = {"read_form": (SYSTEMS[system],), "fill": (_UntouchedPage(), {}),
            "submit": (_UntouchedPage(),), "recognize_confirmation": (_UntouchedPage(),)}[action]

    assert adapter.system == system
    assert CONFIRMED_SYSTEMS == frozenset()
    with pytest.raises(AdapterError) as caught:
        await getattr(adapter, action)(*args)
    assert caught.value.reason_code == "channel_unsupported"


async def test_adapter_confirms_only_its_own_system(system):
    from backend.apply.adapters import get_adapter
    from backend.apply.adapters.base import AdapterError

    others = frozenset(SYSTEMS) - {system}
    adapter = get_adapter(system, transport=_NoRequest(), confirmed=others)

    assert adapter.system == system
    with pytest.raises(AdapterError) as caught:
        await adapter.read_form(SYSTEMS[system])
    assert caught.value.reason_code == "channel_unsupported"
