from decimal import Decimal

import pytest

from app.algorithms.adjacent_seats import CandidateSeat, find_best_adjacent_seats


def seat(number: int, price: str = "1000") -> CandidateSeat:
    return CandidateSeat(
        id=number,
        section="A",
        row="1",
        number=str(number),
        price=Decimal(price),
        seat_type="STANDARD",
    )


def test_finds_centered_consecutive_window() -> None:
    result = find_best_adjacent_seats([seat(n) for n in range(1, 8)], 3)
    assert result is not None
    selected, score = result
    assert [item.number for item in selected] == ["3", "4", "5"]
    assert score >= 0


def test_rejects_gaps_and_invalid_count() -> None:
    assert find_best_adjacent_seats([seat(1), seat(3), seat(5)], 2) is None
    with pytest.raises(ValueError, match="positive"):
        find_best_adjacent_seats([], 0)


def test_non_numeric_seats_are_not_treated_as_adjacent() -> None:
    seats = [
        CandidateSeat(1, "A", "1", "A", Decimal("1"), "STANDARD"),
        CandidateSeat(2, "A", "1", "B", Decimal("1"), "STANDARD"),
    ]
    assert find_best_adjacent_seats(seats, 2) is None
