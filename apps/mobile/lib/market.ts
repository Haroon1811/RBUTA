export type Candle = { t: number; open: number; high: number; low: number; close: number; volume: number };

export type Instrument = {
  symbol: string;
  name: string;
  sector: string;
  seed: number;
  start: number;
  drift: number;
  volatility: number;
  lotSize: number;
};

// Fictional instruments; prices are simulated and never represent a listed security.
export const INSTRUMENTS: Instrument[] = [
  { symbol: 'SIMIDX', name: 'Sim Broad Index', sector: 'Index', seed: 11, start: 20000, drift: 0.0004, volatility: 0.01, lotSize: 1 },
  { symbol: 'AARAV', name: 'Aarav Bank (fictional)', sector: 'Banking', seed: 23, start: 1500, drift: 0.0003, volatility: 0.016, lotSize: 1 },
  { symbol: 'BODHI', name: 'Bodhi Infotech (fictional)', sector: 'IT services', seed: 37, start: 3200, drift: 0.0005, volatility: 0.014, lotSize: 1 },
  { symbol: 'CHAKRA', name: 'Chakra Motors (fictional)', sector: 'Auto', seed: 41, start: 850, drift: 0.0002, volatility: 0.019, lotSize: 1 },
  { symbol: 'DHARA', name: 'Dhara Pharma (fictional)', sector: 'Pharma', seed: 53, start: 1200, drift: 0.0001, volatility: 0.013, lotSize: 1 },
  { symbol: 'EKAM', name: 'Ekam Smallcap (fictional)', sector: 'Small cap', seed: 67, start: 140, drift: 0.0006, volatility: 0.03, lotSize: 1 },
];

export const HISTORY_DAYS = 500;
export const TOTAL_DAYS = 1000;

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(random: () => number): number {
  const u = Math.max(random(), 1e-12);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * random());
}

const cache = new Map<string, Candle[]>();

export function series(symbol: string): Candle[] {
  const cached = cache.get(symbol);
  if (cached) return cached;
  const instrument = INSTRUMENTS.find((item) => item.symbol === symbol) ?? INSTRUMENTS[0];
  const random = mulberry32(instrument.seed);
  const candles: Candle[] = [];
  let close = instrument.start;
  let regimeDrift = instrument.drift;
  let regimeVol = instrument.volatility;
  for (let t = 0; t < TOTAL_DAYS; t += 1) {
    if (t % 60 === 0) {
      const regime = random();
      regimeDrift = regime < 0.25 ? -instrument.drift * 2.5 : regime < 0.5 ? 0 : instrument.drift * 1.5;
      regimeVol = instrument.volatility * (regime < 0.25 ? 1.6 : regime < 0.5 ? 0.8 : 1);
    }
    const gap = gaussian(random) * regimeVol * 0.3;
    const open = close * (1 + gap);
    const change = regimeDrift + gaussian(random) * regimeVol;
    const nextClose = Math.max(1, open * (1 + change));
    const range = Math.abs(gaussian(random)) * regimeVol * 0.6;
    const high = Math.max(open, nextClose) * (1 + range);
    const low = Math.min(open, nextClose) * (1 - range);
    const volume = Math.round(100000 * (1 + Math.abs(change) * 40) * (0.6 + random()));
    candles.push({ t, open: round(open), high: round(high), low: round(low), close: round(nextClose), volume });
    close = nextClose;
  }
  cache.set(symbol, candles);
  return candles;
}

export function visible(symbol: string, day: number): Candle[] {
  return series(symbol).slice(0, Math.min(TOTAL_DAYS, HISTORY_DAYS + day));
}

export function lastPrice(symbol: string, day: number): number {
  const candles = visible(symbol, day);
  return candles[candles.length - 1].close;
}

export function round(value: number, digits = 2): number {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}

export function sma(values: number[], period: number): Array<number | null> {
  let sum = 0;
  return values.map((value, index) => {
    sum += value;
    if (index >= period) sum -= values[index - period];
    return index >= period - 1 ? sum / period : null;
  });
}

export function ema(values: number[], period: number): Array<number | null> {
  const k = 2 / (period + 1);
  let previous: number | null = null;
  return values.map((value, index) => {
    if (index < period - 1) return null;
    if (previous === null) {
      previous = values.slice(0, period).reduce((a, b) => a + b, 0) / period;
      return previous;
    }
    previous = value * k + previous * (1 - k);
    return previous;
  });
}

export function rsi(values: number[], period = 14): Array<number | null> {
  const output: Array<number | null> = values.map(() => null);
  let gain = 0;
  let loss = 0;
  for (let index = 1; index < values.length; index += 1) {
    const change = values[index] - values[index - 1];
    const up = Math.max(change, 0);
    const down = Math.max(-change, 0);
    if (index <= period) {
      gain += up / period;
      loss += down / period;
      if (index < period) continue;
    } else {
      gain = (gain * (period - 1) + up) / period;
      loss = (loss * (period - 1) + down) / period;
    }
    output[index] = loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
  }
  return output;
}

export function macd(values: number[]): { line: Array<number | null>; signal: Array<number | null>; histogram: Array<number | null> } {
  const fast = ema(values, 12);
  const slow = ema(values, 26);
  const line = values.map((_, index) => (fast[index] !== null && slow[index] !== null ? (fast[index] as number) - (slow[index] as number) : null));
  const firstValid = line.findIndex((value) => value !== null);
  const signalPart = firstValid < 0 ? [] : ema(line.slice(firstValid) as number[], 9);
  const signal = line.map((_, index) => (firstValid >= 0 && index >= firstValid ? signalPart[index - firstValid] : null));
  const histogram = line.map((value, index) => (value !== null && signal[index] !== null ? value - (signal[index] as number) : null));
  return { line, signal, histogram };
}

export function bollinger(values: number[], period = 20, width = 2): { upper: Array<number | null>; lower: Array<number | null>; middle: Array<number | null> } {
  const middle = sma(values, period);
  const upper: Array<number | null> = [];
  const lower: Array<number | null> = [];
  values.forEach((_, index) => {
    const mean = middle[index];
    if (mean === null) {
      upper.push(null);
      lower.push(null);
      return;
    }
    const window = values.slice(index - period + 1, index + 1);
    const deviation = Math.sqrt(window.reduce((sum, value) => sum + (value - mean) ** 2, 0) / period);
    upper.push(mean + width * deviation);
    lower.push(mean - width * deviation);
  });
  return { upper, lower, middle };
}

export function atr(candles: Candle[], period = 14): Array<number | null> {
  const ranges = candles.map((candle, index) => {
    const previous = index ? candles[index - 1].close : candle.open;
    return Math.max(candle.high - candle.low, Math.abs(candle.high - previous), Math.abs(candle.low - previous));
  });
  return sma(ranges, period);
}

export function stats(candles: Candle[]): { returnPct: number; volatilityPct: number; maxDrawdownPct: number } {
  const closes = candles.map((candle) => candle.close);
  const returns = closes.slice(1).map((value, index) => value / closes[index] - 1);
  const mean = returns.reduce((a, b) => a + b, 0) / Math.max(1, returns.length);
  const variance = returns.reduce((sum, value) => sum + (value - mean) ** 2, 0) / Math.max(1, returns.length - 1);
  let peak = closes[0];
  let drawdown = 0;
  for (const value of closes) {
    peak = Math.max(peak, value);
    drawdown = Math.min(drawdown, value / peak - 1);
  }
  return {
    returnPct: round((closes[closes.length - 1] / closes[0] - 1) * 100),
    volatilityPct: round(Math.sqrt(variance) * Math.sqrt(252) * 100),
    maxDrawdownPct: round(drawdown * 100),
  };
}

export type BacktestRule = 'sma-cross' | 'rsi-reversion' | 'breakout' | 'buy-hold';

export function backtest(symbol: string, rule: BacktestRule, fast = 20, slow = 50): {
  equity: number[];
  trades: number;
  winRatePct: number;
  returnPct: number;
  buyHoldPct: number;
  maxDrawdownPct: number;
} {
  const candles = series(symbol).slice(0, HISTORY_DAYS);
  const closes = candles.map((candle) => candle.close);
  const fastLine = sma(closes, fast);
  const slowLine = sma(closes, slow);
  const rsiLine = rsi(closes);
  let cash = 100000;
  let units = 0;
  let entry = 0;
  let wins = 0;
  let trades = 0;
  const equity: number[] = [];
  for (let index = 1; index < closes.length; index += 1) {
    const price = closes[index];
    let wantLong = units > 0;
    if (rule === 'buy-hold') wantLong = true;
    if (rule === 'sma-cross' && fastLine[index] !== null && slowLine[index] !== null) wantLong = (fastLine[index] as number) > (slowLine[index] as number);
    if (rule === 'rsi-reversion' && rsiLine[index] !== null) {
      if ((rsiLine[index] as number) < 30) wantLong = true;
      if ((rsiLine[index] as number) > 55) wantLong = false;
    }
    if (rule === 'breakout' && index > slow) {
      const window = closes.slice(index - slow, index);
      if (price > Math.max(...window)) wantLong = true;
      if (price < Math.min(...closes.slice(index - fast, index))) wantLong = false;
    }
    if (wantLong && units === 0) {
      units = (cash * 0.999) / price;
      cash = 0;
      entry = price;
    } else if (!wantLong && units > 0) {
      cash = units * price * 0.999;
      trades += 1;
      if (price > entry) wins += 1;
      units = 0;
    }
    equity.push(cash + units * price);
  }
  if (units > 0) {
    trades += 1;
    if (closes[closes.length - 1] > entry) wins += 1;
  }
  let peak = equity[0];
  let drawdown = 0;
  for (const value of equity) {
    peak = Math.max(peak, value);
    drawdown = Math.min(drawdown, value / peak - 1);
  }
  return {
    equity,
    trades,
    winRatePct: trades ? round((wins / trades) * 100) : 0,
    returnPct: round((equity[equity.length - 1] / 100000 - 1) * 100),
    buyHoldPct: round((closes[closes.length - 1] / closes[1] - 1) * 100),
    maxDrawdownPct: round(drawdown * 100),
  };
}
