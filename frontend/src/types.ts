export type UserRole = "USER" | "ORGANIZER" | "ADMIN";
export type EventStatus =
  | "DRAFT"
  | "PUBLISHED"
  | "SALES_OPEN"
  | "SALES_CLOSED"
  | "CANCELLED"
  | "COMPLETED";
export type ReservationStatus = "ACTIVE" | "EXPIRED" | "CANCELLED" | "CONVERTED_TO_ORDER";
export type OrderStatus =
  | "PENDING_PAYMENT"
  | "PAID"
  | "PAYMENT_FAILED"
  | "CANCELLED"
  | "PARTIALLY_REFUNDED"
  | "REFUNDED";
export type TicketStatus = "ACTIVE" | "USED" | "CANCELLED" | "REFUNDED";
export type RefundStatus = "REQUESTED" | "APPROVED" | "REJECTED" | "PROCESSING" | "COMPLETED" | "FAILED";

export interface User {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: UserRole;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

export interface Venue {
  id: number;
  name: string;
  description?: string | null;
  address: string;
  city: string;
  timezone: string;
  created_at: string;
  updated_at: string;
}

export interface Hall {
  id: number;
  venue_id: number;
  name: string;
  description?: string | null;
  capacity: number;
  created_at: string;
  updated_at: string;
}

export interface Seat {
  id: number;
  hall_id: number;
  section: string;
  row: string;
  number: string;
  seat_type: string;
  coordinates?: { x?: number; y?: number; [key: string]: unknown } | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface EventItem {
  id: number;
  organizer_id: string;
  hall_id: number;
  title: string;
  description?: string | null;
  category: string;
  age_limit: number;
  starts_at: string;
  ends_at: string;
  sales_start_at: string;
  sales_end_at: string;
  status: EventStatus;
  created_at: string;
  updated_at: string;
}

export interface EventSeat {
  id: number;
  seat_id: number;
  section: string;
  row: string;
  number: string;
  seat_type: string;
  coordinates?: { x?: number; y?: number; [key: string]: unknown } | null;
  price: string;
  status: "AVAILABLE" | "UNAVAILABLE";
}

export interface ReservationItem {
  event_seat_id: number;
  seat_id: number;
  section: string;
  row: string;
  number: string;
  price: string;
}

export interface Reservation {
  id: string;
  user_id: string;
  event_id: number;
  status: ReservationStatus;
  expires_at: string;
  created_at: string;
  items: ReservationItem[];
  total_amount: string;
}

export interface Payment {
  id: string;
  order_id: string;
  provider: string;
  amount: string;
  status: string;
  error_code?: string | null;
  error_message?: string | null;
  created_at: string;
}

export interface Ticket {
  id: string;
  order_item_id: number;
  ticket_number: string;
  qr_token: string;
  status: TicketStatus;
  issued_at: string;
  used_at?: string | null;
}

export interface Order {
  id: string;
  user_id: string;
  event_id: number;
  reservation_id: string;
  status: OrderStatus;
  total_amount: string;
  currency: string;
  created_at: string;
  updated_at: string;
  paid_at?: string | null;
  cancelled_at?: string | null;
  items: Array<{
    id: number;
    event_seat_id: number;
    price: string;
    discount_amount: string;
    final_price: string;
  }>;
  payments: Payment[];
  tickets: Ticket[];
}

export interface Refund {
  id: string;
  order_id: string;
  user_id: string;
  amount: string;
  reason: string;
  status: RefundStatus;
  created_at: string;
  processed_at?: string | null;
}

export interface Analytics {
  event_id: number;
  total_seats: number;
  sold_tickets: number;
  available_seats: number;
  occupancy_percent: number;
  revenue: string;
  average_ticket_price: string;
  active_reservations: number;
  refunds: number;
  conversion_percent: number;
}

export interface AuditLog {
  id: number;
  user_id?: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  details?: Record<string, unknown> | null;
  created_at: string;
}

export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
    details?: Record<string, unknown>;
    request_id?: string;
  };
}
