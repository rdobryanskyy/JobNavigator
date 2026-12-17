"""German boards parity: every board in the search_modes tuple has a definition."""
from backend.scraper.search_modes import GERMAN_BOARDS as ALLOWED_BOARDS
from backend.scraper.sources.german_boards import GERMAN_BOARDS as BOARD_DEFS


def test_every_allowed_board_has_a_definition():
    """Each board that the user can select must have a Board object in german_boards.py."""
    missing = [b for b in ALLOWED_BOARDS if b not in BOARD_DEFS]
    assert missing == [], f"Boards in search_modes but not in german_boards.py: {missing}"
