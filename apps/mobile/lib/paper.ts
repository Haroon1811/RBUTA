import { lastPrice, round, series, HISTORY_DAYS, TOTAL_DAYS } from './market';

export const INITIAL_CASH = 1_000_000;

export type OrderType = 'market' | 'limit' | 'stop';
export type Side = 'buy' | 'sell';

export type PendingOrder = {
  id: string;
  symbol: string;
  side: Side;
  type: OrderType;
  quantity: number;
  price: number;
  placedDay: number;
};

export type Fill = {
  id: string;
  symbol: string;
  side: Side;
  quantity: number;
  price: number;
  charges: number;
  realized: number;
  day: number;
  note: string;
};

export type Position = { quantity: number; averagePrice: number };

export type PaperState = {
  cash: number;
  day: number;
  positions: Record<string, Position>;
  orders: PendingOrder[];
  trades: Fill[];
};

// Approximate delivery-equity charges for teaching; real rates vary by broker and change over time.
export function estimateCharges(side: Side, value: number): { brokerage: number; stt: number; exchange: number; sebi: number; stamp: number; gst: number; total: number } {
  const brokerage = Math.min(20, value * 0.0003);
  const stt = value * 0.001;
  const exchange = value * 0.0000297;
  const sebi = value * 0.000001;
  const stamp = side === 'buy' ? value * 0.00015 : 0;
  const gst = (brokerage + exchange + sebi) * 0.18;
  const total = brokerage + stt + exchange + sebi + stamp + gst;
  return { brokerage: round(brokerage), stt: round(stt), exchange: round(exchange), sebi: round(sebi, 4), stamp: round(stamp), gst: round(gst), total: round(total) };
}

function id(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

function execute(state: PaperState, symbol: string, side: Side, quantity: number, price: number, note: string): PaperState | string {
  const value = quantity * price;
  const charges = estimateCharges(side, value).total;
  const position = state.positions[symbol] ?? { quantity: 0, averagePrice: 0 };
  if (side === 'buy') {
    if (value + charges > state.cash) return 'Not enough virtual cash for this order including charges.';
    const total = position.quantity + quantity;
    return {
      ...state,
      cash: round(state.cash - value - charges),
      positions: { ...state.positions, [symbol]: { quantity: total, averagePrice: round((position.quantity * position.averagePrice + value) / total, 4) } },
      trades: [{ id: id(), symbol, side, quantity, price, charges, realized: 0, day: state.day, note }, ...state.trades].slice(0, 300),
    };
  }
  if (quantity > position.quantity) return 'You can only sell units you hold. Short selling is covered in the lessons but not simulated.';
  const realized = round((price - position.averagePrice) * quantity - charges);
  const remaining = position.quantity - quantity;
  const positions = { ...state.positions };
  if (remaining === 0) delete positions[symbol];
  else positions[symbol] = { ...position, quantity: remaining };
  return {
    ...state,
    cash: round(state.cash + value - charges),
    positions,
    trades: [{ id: id(), symbol, side, quantity, price, charges, realized, day: state.day, note }, ...state.trades].slice(0, 300),
  };
}

export function placeOrder(state: PaperState, order: Omit<PendingOrder, 'id' | 'placedDay'>): PaperState | string {
  if (!Number.isInteger(order.quantity) || order.quantity <= 0) return 'Quantity must be a whole number above zero.';
  if (order.type === 'market') return execute(state, order.symbol, order.side, order.quantity, lastPrice(order.symbol, state.day), 'Market order');
  if (!Number.isFinite(order.price) || order.price <= 0) return 'Enter a valid trigger or limit price.';
  if (order.side === 'sell' && order.quantity > (state.positions[order.symbol]?.quantity ?? 0)) return 'You can only place sell orders for units you hold.';
  return { ...state, orders: [...state.orders, { ...order, id: id(), placedDay: state.day }] };
}

export function cancelOrder(state: PaperState, orderId: string): PaperState {
  return { ...state, orders: state.orders.filter((order) => order.id !== orderId) };
}

export function canAdvance(state: PaperState): boolean {
  return HISTORY_DAYS + state.day < TOTAL_DAYS;
}

export function advanceDay(state: PaperState): { state: PaperState; events: string[] } {
  if (!canAdvance(state)) return { state, events: ['The simulation has reached its final day. Reset the paper account to replay.'] };
  let next: PaperState = { ...state, day: state.day + 1 };
  const events: string[] = [];
  const remaining: PendingOrder[] = [];
  for (const order of next.orders) {
    const candle = series(order.symbol)[HISTORY_DAYS + next.day - 1];
    let fillPrice: number | null = null;
    if (order.type === 'limit') {
      if (order.side === 'buy' && candle.low <= order.price) fillPrice = Math.min(order.price, candle.open);
      if (order.side === 'sell' && candle.high >= order.price) fillPrice = Math.max(order.price, candle.open);
    } else {
      if (order.side === 'sell' && candle.low <= order.price) fillPrice = Math.min(order.price, candle.open);
      if (order.side === 'buy' && candle.high >= order.price) fillPrice = Math.max(order.price, candle.open);
    }
    if (fillPrice === null) {
      remaining.push(order);
      continue;
    }
    const result = execute({ ...next, orders: [] }, order.symbol, order.side, order.quantity, round(fillPrice), `${order.type === 'limit' ? 'Limit' : 'Stop'} order filled`);
    if (typeof result === 'string') {
      events.push(`${order.symbol} ${order.type} ${order.side} cancelled: ${result}`);
    } else {
      next = { ...result, orders: next.orders };
      events.push(`${order.symbol} ${order.type} ${order.side} ${order.quantity} filled at ₹${round(fillPrice)}${fillPrice !== order.price ? ' (gap: filled at open)' : ''}.`);
    }
  }
  return { state: { ...next, orders: remaining }, events };
}

export function portfolioValue(state: PaperState): { holdings: number; unrealized: number; realized: number; total: number } {
  let holdings = 0;
  let unrealized = 0;
  for (const [symbol, position] of Object.entries(state.positions)) {
    const price = lastPrice(symbol, state.day);
    holdings += position.quantity * price;
    unrealized += (price - position.averagePrice) * position.quantity;
  }
  const realized = state.trades.reduce((sum, trade) => sum + trade.realized, 0);
  return { holdings: round(holdings), unrealized: round(unrealized), realized: round(realized), total: round(state.cash + holdings) };
}

export function positionSize(capital: number, riskPercent: number, entry: number, stop: number): { quantity: number; riskAmount: number; perUnitRisk: number; exposure: number } | null {
  const perUnitRisk = Math.abs(entry - stop);
  if (!(capital > 0) || !(riskPercent > 0) || !(entry > 0) || !(perUnitRisk > 0)) return null;
  const riskAmount = (capital * riskPercent) / 100;
  const quantity = Math.floor(riskAmount / perUnitRisk);
  return { quantity, riskAmount: round(riskAmount), perUnitRisk: round(perUnitRisk), exposure: round(quantity * entry) };
}
