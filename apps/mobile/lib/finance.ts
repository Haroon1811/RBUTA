import { round } from './market';
import { estimateCharges } from './paper';

export type CalcField = { key: string; label: string; initial: string };
export type CalcResult = { headline: string; lines: string[] };
export type Calculator = {
  id: string;
  label: string;
  group: 'Investing' | 'Trading';
  description: string;
  fields: CalcField[];
  compute: (input: Record<string, number>) => CalcResult | string;
};

export function rupees(value: number): string {
  const sign = value < 0 ? '-' : '';
  return `${sign}₹${Math.abs(value).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

function sipFutureValue(monthly: number, ratePercent: number, months: number): number {
  const r = ratePercent / 100 / 12;
  return r === 0 ? monthly * months : monthly * (((1 + r) ** months - 1) / r);
}

export const CALCULATORS: Calculator[] = [
  {
    id: 'sip', label: 'SIP', group: 'Investing',
    description: 'Future value of fixed monthly investments, assuming end-of-month contributions.',
    fields: [
      { key: 'monthly', label: 'Monthly amount (₹)', initial: '10000' },
      { key: 'rate', label: 'Assumed annual return (%)', initial: '10' },
      { key: 'years', label: 'Years', initial: '10' },
    ],
    compute: ({ monthly, rate, years }) => {
      if (monthly < 0 || rate < 0 || rate > 100 || years <= 0 || years > 100) return 'Use a non-negative amount, a rate between 0 and 100, and 1–100 years.';
      const months = Math.round(years * 12);
      const value = sipFutureValue(monthly, rate, months);
      const invested = monthly * months;
      return { headline: rupees(round(value)), lines: [`Invested ${rupees(invested)}`, `Estimated growth ${rupees(round(value - invested))}`] };
    },
  },
  {
    id: 'stepup', label: 'Step-up SIP', group: 'Investing',
    description: 'SIP where the monthly amount rises by a fixed percentage every year.',
    fields: [
      { key: 'monthly', label: 'Starting monthly amount (₹)', initial: '10000' },
      { key: 'step', label: 'Yearly increase (%)', initial: '10' },
      { key: 'rate', label: 'Assumed annual return (%)', initial: '10' },
      { key: 'years', label: 'Years', initial: '15' },
    ],
    compute: ({ monthly, step, rate, years }) => {
      if (monthly < 0 || step < 0 || rate < 0 || rate > 100 || years <= 0 || years > 60) return 'Check the inputs (years 1–60, rates 0–100).';
      const r = rate / 100 / 12;
      let value = 0;
      let invested = 0;
      let amount = monthly;
      for (let month = 0; month < Math.round(years * 12); month += 1) {
        if (month > 0 && month % 12 === 0) amount *= 1 + step / 100;
        value = value * (1 + r) + amount;
        invested += amount;
      }
      return { headline: rupees(round(value)), lines: [`Invested ${rupees(round(invested))}`, `Plain SIP would reach ${rupees(round(sipFutureValue(monthly, rate, Math.round(years * 12))))}`] };
    },
  },
  {
    id: 'lumpsum', label: 'Lump sum', group: 'Investing',
    description: 'Compound growth of a single investment.',
    fields: [
      { key: 'principal', label: 'Amount (₹)', initial: '100000' },
      { key: 'rate', label: 'Assumed annual return (%)', initial: '10' },
      { key: 'years', label: 'Years', initial: '10' },
    ],
    compute: ({ principal, rate, years }) => {
      if (principal < 0 || rate < 0 || rate > 100 || years < 0 || years > 100) return 'Check the inputs.';
      const value = principal * (1 + rate / 100) ** years;
      return { headline: rupees(round(value)), lines: [`Rule of 72: money doubles roughly every ${rate > 0 ? round(72 / rate, 1) : '∞'} years`] };
    },
  },
  {
    id: 'goal', label: 'Goal SIP', group: 'Investing',
    description: 'Monthly amount needed to reach a goal.',
    fields: [
      { key: 'goal', label: 'Goal amount (₹)', initial: '1000000' },
      { key: 'rate', label: 'Assumed annual return (%)', initial: '10' },
      { key: 'years', label: 'Years', initial: '5' },
    ],
    compute: ({ goal, rate, years }) => {
      const months = Math.round(years * 12);
      if (goal < 0 || rate < 0 || rate > 100 || months < 1) return 'Use a positive goal and at least one month.';
      const r = rate / 100 / 12;
      const monthly = r === 0 ? goal / months : (goal * r) / ((1 + r) ** months - 1);
      return { headline: `${rupees(round(monthly))} / month`, lines: [`Total contributed ${rupees(round(monthly * months))}`] };
    },
  },
  {
    id: 'inflation', label: 'Inflation', group: 'Investing',
    description: 'What today’s cost becomes after inflation, and what a future amount is worth today.',
    fields: [
      { key: 'amount', label: 'Amount today (₹)', initial: '100000' },
      { key: 'inflation', label: 'Assumed inflation (%)', initial: '6' },
      { key: 'years', label: 'Years', initial: '10' },
    ],
    compute: ({ amount, inflation, years }) => {
      if (amount < 0 || inflation < 0 || inflation > 100 || years < 0 || years > 100) return 'Check the inputs.';
      const factor = (1 + inflation / 100) ** years;
      return { headline: rupees(round(amount * factor)), lines: [`${rupees(amount)} received in ${years} years is worth ${rupees(round(amount / factor))} today`] };
    },
  },
  {
    id: 'retirement', label: 'Retirement', group: 'Investing',
    description: 'Corpus needed to fund inflation-adjusted expenses through retirement.',
    fields: [
      { key: 'expenses', label: 'Monthly expenses today (₹)', initial: '50000' },
      { key: 'toRetire', label: 'Years to retirement', initial: '25' },
      { key: 'inRetire', label: 'Years in retirement', initial: '25' },
      { key: 'inflation', label: 'Assumed inflation (%)', initial: '6' },
      { key: 'rate', label: 'Assumed return in retirement (%)', initial: '7' },
    ],
    compute: ({ expenses, toRetire, inRetire, inflation, rate }) => {
      if (expenses < 0 || toRetire < 0 || inRetire < 1 || inflation < 0 || rate < 0) return 'Check the inputs.';
      const atRetirement = expenses * (1 + inflation / 100) ** toRetire;
      const months = Math.round(inRetire * 12);
      const r = rate / 100 / 12;
      const corpus = r === 0 ? atRetirement * months : atRetirement * ((1 - (1 + r) ** -months) / r);
      return { headline: rupees(round(corpus)), lines: [`Monthly expenses at retirement ${rupees(round(atRetirement))}`] };
    },
  },
  {
    id: 'cagr', label: 'CAGR', group: 'Investing',
    description: 'Compound annual growth rate between two values.',
    fields: [
      { key: 'start', label: 'Starting value (₹)', initial: '100000' },
      { key: 'end', label: 'Ending value (₹)', initial: '250000' },
      { key: 'years', label: 'Years', initial: '7' },
    ],
    compute: ({ start, end, years }) => {
      if (start <= 0 || end <= 0 || years <= 0) return 'Values and years must be positive.';
      const cagr = ((end / start) ** (1 / years) - 1) * 100;
      return { headline: `${round(cagr)}% a year`, lines: [`Absolute return ${round((end / start - 1) * 100)}%`] };
    },
  },
  {
    id: 'riskreward', label: 'Risk / reward', group: 'Trading',
    description: 'Reward-to-risk ratio and the win rate needed to break even.',
    fields: [
      { key: 'entry', label: 'Entry price (₹)', initial: '500' },
      { key: 'stop', label: 'Stop-loss (₹)', initial: '480' },
      { key: 'target', label: 'Target (₹)', initial: '560' },
    ],
    compute: ({ entry, stop, target }) => {
      const risk = Math.abs(entry - stop);
      const reward = Math.abs(target - entry);
      if (entry <= 0 || risk === 0) return 'Entry must be positive and differ from the stop-loss.';
      const ratio = reward / risk;
      return {
        headline: `1 : ${round(ratio)}`,
        lines: [`Risk ₹${round(risk)} per unit · reward ₹${round(reward)} per unit`, `Break-even win rate ${round(100 / (1 + ratio))}% (before charges)`],
      };
    },
  },
  {
    id: 'expectancy', label: 'Expectancy', group: 'Trading',
    description: 'Average result per trade from win rate and average win/loss.',
    fields: [
      { key: 'winRate', label: 'Win rate (%)', initial: '40' },
      { key: 'avgWin', label: 'Average win (₹)', initial: '3000' },
      { key: 'avgLoss', label: 'Average loss (₹)', initial: '1000' },
    ],
    compute: ({ winRate, avgWin, avgLoss }) => {
      if (winRate < 0 || winRate > 100 || avgWin < 0 || avgLoss < 0) return 'Check the inputs.';
      const p = winRate / 100;
      const value = p * avgWin - (1 - p) * avgLoss;
      return { headline: `${rupees(round(value))} per trade`, lines: [value > 0 ? 'Positive expectancy: profitable on average if the inputs hold.' : 'Zero or negative expectancy: this system loses money on average.', `Over 100 trades: ${rupees(round(value * 100))}`] };
    },
  },
  {
    id: 'breakeven', label: 'Breakeven', group: 'Trading',
    description: 'Sell price needed to cover round-trip delivery charges.',
    fields: [
      { key: 'price', label: 'Buy price (₹)', initial: '500' },
      { key: 'quantity', label: 'Quantity', initial: '100' },
    ],
    compute: ({ price, quantity }) => {
      if (price <= 0 || quantity <= 0) return 'Price and quantity must be positive.';
      const cost = price * quantity + estimateCharges('buy', price * quantity).total;
      let sellPrice = price;
      for (let step = 0; step < 50; step += 1) {
        const proceeds = sellPrice * quantity - estimateCharges('sell', sellPrice * quantity).total;
        sellPrice += (cost - proceeds) / quantity;
      }
      return { headline: rupees(round(sellPrice)), lines: [`Move needed ${round((sellPrice / price - 1) * 100, 3)}%`, `Round-trip charges about ${rupees(round(sellPrice * quantity - price * quantity))}`, 'Uses the app’s approximate teaching charge model; real charges differ.'] };
    },
  },
  {
    id: 'option', label: 'Option payoff', group: 'Trading',
    description: 'Profit or loss at expiry for a single long call or put.',
    fields: [
      { key: 'strike', label: 'Strike (₹)', initial: '20000' },
      { key: 'premium', label: 'Premium paid (₹)', initial: '150' },
      { key: 'lot', label: 'Lot size', initial: '50' },
      { key: 'spot', label: 'Price at expiry (₹)', initial: '20300' },
      { key: 'isPut', label: 'Call = 0, Put = 1', initial: '0' },
    ],
    compute: ({ strike, premium, lot, spot, isPut }) => {
      if (strike <= 0 || premium < 0 || lot <= 0 || spot < 0) return 'Check the inputs.';
      const intrinsic = isPut ? Math.max(strike - spot, 0) : Math.max(spot - strike, 0);
      const pnl = (intrinsic - premium) * lot;
      const breakeven = isPut ? strike - premium : strike + premium;
      return { headline: rupees(round(pnl)), lines: [`Breakeven at expiry ${rupees(breakeven)}`, `Maximum loss ${rupees(premium * lot)} (the premium)`] };
    },
  },
];
