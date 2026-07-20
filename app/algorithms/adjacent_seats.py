from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise


@dataclass(frozen=True, slots=True)
class CandidateSeat:
    id: int
    section: str
    row: str
    number: str
    price: Decimal
    seat_type: str


def _number_key(number: str) -> tuple[int, str]:
    try:
        return int(number), number
    except ValueError:
        return 10**9, number


def _is_consecutive(window: list[CandidateSeat]) -> bool:
    try:
        numbers = [int(seat.number) for seat in window]
    except ValueError:
        return False
    return all(right == left + 1 for left, right in pairwise(numbers))


def find_best_adjacent_seats(
    seats: list[CandidateSeat],
    count: int,
    *,
    closer_to_center: bool = True,
) -> tuple[list[CandidateSeat], float] | None:
    """Return the best consecutive window in O(n log n)."""
    if count < 1:
        raise ValueError("count must be positive")

    grouped: dict[tuple[str, str], list[CandidateSeat]] = {}
    for seat in seats:
        grouped.setdefault((seat.section, seat.row), []).append(seat)

    best: tuple[list[CandidateSeat], float] | None = None
    for row_seats in grouped.values():
        row_seats.sort(key=lambda item: _number_key(item.number))
        if len(row_seats) < count:
            continue
        numeric = [int(item.number) for item in row_seats if item.number.isdigit()]
        row_center = (min(numeric) + max(numeric)) / 2 if numeric else 0.0
        for start in range(len(row_seats) - count + 1):
            window = row_seats[start : start + count]
            if not _is_consecutive(window):
                continue
            price_penalty = float(sum(item.price for item in window)) / count / 1000
            center = sum(int(item.number) for item in window) / count
            center_penalty = abs(center - row_center) if closer_to_center else 0.0
            score = center_penalty + price_penalty
            if best is None or score < best[1]:
                best = window, score
    return best
