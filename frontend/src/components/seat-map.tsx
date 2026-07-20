import { useMemo } from "react";
import { money } from "../lib";
import type { EventSeat } from "../types";

export function SeatMap({
  seats,
  selected,
  onToggle,
  readonly = false,
}: {
  seats: EventSeat[];
  selected: Set<number>;
  onToggle: (seat: EventSeat) => void;
  readonly?: boolean;
}) {
  const sections = useMemo(() => {
    const grouped = new Map<string, Map<string, EventSeat[]>>();
    for (const seat of seats) {
      if (!grouped.has(seat.section)) grouped.set(seat.section, new Map());
      const rows = grouped.get(seat.section)!;
      if (!rows.has(seat.row)) rows.set(seat.row, []);
      rows.get(seat.row)!.push(seat);
    }
    for (const rows of grouped.values()) {
      for (const rowSeats of rows.values()) {
        rowSeats.sort((a, b) => a.number.localeCompare(b.number, "ru", { numeric: true }));
      }
    }
    return grouped;
  }, [seats]);

  return (
    <div className="seat-map-wrap">
      <div className="stage"><span>Сцена</span></div>
      <div className="seat-map" aria-label="Схема зала">
        {[...sections.entries()].map(([section, rows]) => (
          <section key={section} className="seat-section">
            <h3>{section}</h3>
            {[...rows.entries()].map(([row, rowSeats]) => (
              <div className="seat-row" key={row}>
                <span className="seat-row__label">{row}</span>
                <div className="seat-row__seats">
                  {rowSeats.map((seat) => {
                    const unavailable = seat.status !== "AVAILABLE";
                    const isSelected = selected.has(seat.seat_id);
                    return (
                      <button
                        key={seat.id}
                        type="button"
                        disabled={unavailable || readonly}
                        onClick={() => onToggle(seat)}
                        className={`seat ${unavailable ? "seat--unavailable" : ""} ${isSelected ? "seat--selected" : ""} ${seat.seat_type === "VIP" ? "seat--vip" : ""}`}
                        aria-label={`Секция ${section}, ряд ${row}, место ${seat.number}, ${money(seat.price)}`}
                        aria-pressed={isSelected}
                        title={`${section} · ряд ${row} · место ${seat.number} · ${money(seat.price)}`}
                      >
                        {seat.number}
                      </button>
                    );
                  })}
                </div>
                <span className="seat-row__label">{row}</span>
              </div>
            ))}
          </section>
        ))}
      </div>
      <div className="seat-legend">
        <span><i className="seat-demo" /> Свободно</span>
        <span><i className="seat-demo seat-demo--selected" /> Выбрано</span>
        <span><i className="seat-demo seat-demo--vip" /> VIP</span>
        <span><i className="seat-demo seat-demo--busy" /> Недоступно</span>
      </div>
    </div>
  );
}
