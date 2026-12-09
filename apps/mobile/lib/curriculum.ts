export type QuizQuestion = { question: string; options: string[]; answer: number; explanation: string };

export type Lesson = {
  id: string;
  title: string;
  minutes: number;
  body: string[];
  keyPoints: string[];
  practice?: string;
  quiz: QuizQuestion[];
};

export type Module = { id: string; title: string; level: 'Beginner' | 'Intermediate' | 'Advanced'; summary: string; lessons: Lesson[] };

export const CONTENT_SOURCE = 'Rbuta-authored educational curriculum';
export const CONTENT_REVIEWED = '2026-11';

export const CURRICULUM: Module[] = [
  {
    id: 'foundations',
    title: 'Money and markets foundations',
    level: 'Beginner',
    summary: 'Why markets exist, how compounding works, and the difference between investing and trading.',
    lessons: [
      {
        id: 'what-is-a-market',
        title: 'What a stock market is',
        minutes: 5,
        body: [
          'A share is a small piece of ownership in a company. When a company lists on an exchange such as NSE or BSE, its shares can be bought and sold by the public through registered brokers.',
          'Prices move because buyers and sellers constantly change what they are willing to pay. News, earnings, interest rates, and crowd emotion all shift that balance.',
          'The exchange matches orders; the clearing corporation guarantees settlement; the depository (NSDL or CDSL) holds your shares electronically in a demat account. SEBI regulates the whole system.',
        ],
        keyPoints: ['A share is partial ownership.', 'Price = the last price at which a buyer and seller agreed.', 'Exchange, clearing corporation, depository, and broker each have a distinct role.'],
        quiz: [
          { question: 'Where are your shares held electronically in India?', options: ['At the exchange', 'In a demat account with a depository', 'With SEBI', 'In your bank savings account'], answer: 1, explanation: 'Depositories (NSDL/CDSL) hold shares in demat accounts through depository participants such as brokers.' },
          { question: 'Why does a share price change?', options: ['The company sets it daily', 'SEBI fixes it', 'Buyers and sellers change what they will pay', 'It only changes when dividends are paid'], answer: 2, explanation: 'Price is discovered continuously from supply and demand in the order book.' },
        ],
      },
      {
        id: 'compounding',
        title: 'Compounding and time',
        minutes: 6,
        body: [
          'Compounding means returns earn further returns. ₹1,00,000 growing 10% a year becomes about ₹2,59,000 in 10 years and about ₹6,73,000 in 20 years. The second decade adds far more than the first.',
          'The Rule of 72 is a mental shortcut: divide 72 by the annual return to estimate how many years money takes to double. At 8%, roughly 9 years.',
          'Inflation compounds too, in the opposite direction. A return below inflation is a real loss of purchasing power even if the number grows.',
        ],
        keyPoints: ['Time is the strongest lever in compounding.', 'Rule of 72 estimates doubling time.', 'Always compare returns against inflation.'],
        practice: 'Open Tools → Lump sum and compare 10 and 20 years at the same rate.',
        quiz: [
          { question: 'At 12% a year, roughly how long does money take to double?', options: ['3 years', '6 years', '12 years', '24 years'], answer: 1, explanation: '72 ÷ 12 = 6 years.' },
          { question: 'Your deposit earns 5% while inflation is 6%. What happens to purchasing power?', options: ['It grows 5%', 'It grows 11%', 'It falls about 1% a year', 'It stays the same'], answer: 2, explanation: 'The real return is roughly 5% − 6% = −1%.' },
        ],
      },
      {
        id: 'investing-vs-trading',
        title: 'Investing vs trading',
        minutes: 6,
        body: [
          'Investing usually means holding assets for years, relying on business growth and compounding. Trading means holding for days, hours, or minutes, aiming to profit from price swings.',
          'Trading has higher costs (brokerage, taxes, slippage), needs a tested process, and most short-term traders lose money. SEBI studies of equity F&O have repeatedly found that a large majority of individual traders made net losses.',
          'A trader’s edge comes from a repeatable rule set with positive expectancy, strict risk control, and discipline — not from predicting every move.',
        ],
        keyPoints: ['Different time horizons, different skills.', 'Costs and losses are much higher in short-term trading.', 'Edge = positive expectancy + risk control + discipline.'],
        quiz: [
          { question: 'What do SEBI studies of individual F&O traders generally show?', options: ['Most made profits', 'A large majority made net losses', 'Results were evenly split', 'Only institutions traded F&O'], answer: 1, explanation: 'SEBI studies have consistently reported that most individual F&O traders lose money.' },
          { question: 'Which best describes a trading edge?', options: ['A hot tip', 'Being right on every trade', 'A repeatable process with positive expectancy', 'Trading more often'], answer: 2, explanation: 'An edge is a statistical advantage applied consistently with risk control.' },
        ],
      },
    ],
  },
  {
    id: 'market-mechanics',
    title: 'How trading works',
    level: 'Beginner',
    summary: 'Order books, order types, segments, settlement, and the real costs of a trade.',
    lessons: [
      {
        id: 'order-book',
        title: 'The order book, bid and ask',
        minutes: 6,
        body: [
          'The order book lists buy orders (bids) and sell orders (asks/offers) at each price. The best bid is the highest price a buyer will pay now; the best ask is the lowest price a seller will accept.',
          'The gap between them is the spread. Liquid stocks have tight spreads and deep books; illiquid stocks can have wide spreads that silently cost you money on every entry and exit.',
          'Slippage is the difference between the price you expected and the price you got, often caused by thin liquidity or fast markets.',
        ],
        keyPoints: ['Bid = buyers, ask = sellers.', 'Spread is a hidden cost.', 'Slippage grows in illiquid or fast markets.'],
        quiz: [
          { question: 'Best bid ₹99.90, best ask ₹100.10. What is the spread?', options: ['₹0.10', '₹0.20', '₹100', '₹99.90'], answer: 1, explanation: 'Spread = ask − bid = ₹0.20.' },
          { question: 'A market buy order usually executes at…', options: ['The best bid', 'The best ask (or higher if size is large)', 'Yesterday’s close', 'Any price you choose'], answer: 1, explanation: 'A market buy takes liquidity from sellers starting at the best ask.' },
        ],
      },
      {
        id: 'order-types',
        title: 'Market, limit, and stop-loss orders',
        minutes: 7,
        body: [
          'A market order executes immediately at the best available price. It guarantees execution but not price.',
          'A limit order executes only at your price or better. It guarantees price but not execution.',
          'A stop-loss order becomes active when price touches a trigger. A sell stop below the current price limits a loss on a long position. If price gaps through your stop (for example overnight), you can be filled worse than the trigger.',
        ],
        keyPoints: ['Market = certainty of fill.', 'Limit = certainty of price.', 'Stops can slip on gaps.'],
        practice: 'In Trade, place a limit buy below the price and a stop sell below your entry, then advance days to see how and when they fill.',
        quiz: [
          { question: 'You want to buy only if the price drops to ₹480. Which order?', options: ['Market buy', 'Limit buy at ₹480', 'Stop buy at ₹480', 'Sell stop at ₹480'], answer: 1, explanation: 'A limit buy fills at ₹480 or lower.' },
          { question: 'A stock closes at ₹500; your stop-loss is ₹490; it opens at ₹470. Likely fill?', options: ['₹490', 'Around ₹470', '₹500', 'It never fills'], answer: 1, explanation: 'Gaps skip the trigger; the stop fills near the next available price.' },
        ],
      },
      {
        id: 'segments-costs',
        title: 'Segments, settlement, and charges',
        minutes: 7,
        body: [
          'Delivery (cash) trades transfer shares to your demat account; Indian equities settle on a T+1 basis. Intraday positions must be closed the same day. Futures and options (F&O) are leveraged derivative contracts.',
          'Each trade carries brokerage, Securities Transaction Tax (STT), exchange transaction charges, SEBI turnover fees, stamp duty on buys, and GST on brokerage and fees. Rates differ by segment and change over time — always check your broker’s current schedule.',
          'Frequent trading multiplies these costs. A strategy that looks profitable before charges can be a loser after them.',
        ],
        keyPoints: ['Delivery, intraday, and F&O are different segments.', 'Every trade pays multiple statutory charges.', 'Costs scale with how often you trade.'],
        practice: 'Use Tools → Breakeven to see how far a stock must rise just to cover charges.',
        quiz: [
          { question: 'Which charge applies to equity buys but not sells in delivery?', options: ['STT', 'Stamp duty', 'GST', 'Exchange charges'], answer: 1, explanation: 'Stamp duty is levied on the buy side.' },
          { question: 'Why can a high-frequency strategy fail even with more winners than losers?', options: ['Brokers block it', 'Accumulated charges and slippage', 'SEBI forbids it', 'Dividends stop'], answer: 1, explanation: 'Costs per trade compound with frequency.' },
        ],
      },
    ],
  },
  {
    id: 'charts',
    title: 'Reading price charts',
    level: 'Beginner',
    summary: 'Candlesticks, trends, support and resistance, and volume.',
    lessons: [
      {
        id: 'candlesticks',
        title: 'Candlesticks',
        minutes: 6,
        body: [
          'Each candle shows four prices for a period: open, high, low, close (OHLC). The body spans open to close; the wicks reach the high and low.',
          'A green (bullish) candle closed above its open; a red (bearish) candle closed below it. Long wicks show rejection: a long lower wick means sellers pushed price down but buyers pushed it back.',
          'Single candles are weak signals by themselves. Context — trend, location near support or resistance, and volume — matters more than the pattern name.',
        ],
        keyPoints: ['OHLC in one shape.', 'Wicks show rejection.', 'Context beats pattern names.'],
        practice: 'Open Charts and switch to candles. Find a candle with a long lower wick near a recent low.',
        quiz: [
          { question: 'A candle has open ₹100, close ₹96. It is…', options: ['Bullish', 'Bearish', 'A doji', 'A gap'], answer: 1, explanation: 'Close below open = bearish.' },
          { question: 'A long upper wick usually indicates…', options: ['Buyers held the high', 'Selling pressure rejected higher prices', 'Low volume', 'A dividend'], answer: 1, explanation: 'Price rose but was pushed back down before the close.' },
        ],
      },
      {
        id: 'trend-sr',
        title: 'Trend, support, and resistance',
        minutes: 7,
        body: [
          'An uptrend makes higher highs and higher lows; a downtrend makes lower highs and lower lows. A range moves sideways between clear boundaries.',
          'Support is a price zone where buying has repeatedly stopped declines; resistance is where selling has capped rallies. They are zones, not exact lines.',
          'When resistance breaks convincingly, it often becomes support (role reversal). False breakouts are common, which is why traders wait for confirmation and always define a stop.',
        ],
        keyPoints: ['Trend = sequence of highs and lows.', 'Support/resistance are zones.', 'Breakouts can fail — plan the exit first.'],
        quiz: [
          { question: 'Higher highs and higher lows describe…', options: ['A downtrend', 'An uptrend', 'A range', 'A gap'], answer: 1, explanation: 'That is the definition of an uptrend.' },
          { question: 'Old resistance that has been broken often becomes…', options: ['Irrelevant', 'Support', 'A stop-loss', 'A dividend level'], answer: 1, explanation: 'Role reversal: broken resistance can act as support.' },
        ],
      },
      {
        id: 'volume',
        title: 'Volume and confirmation',
        minutes: 5,
        body: [
          'Volume is the number of shares traded. Rising prices on rising volume suggest broad participation; a breakout on weak volume is more likely to fail.',
          'Volume spikes often appear at turning points and news events. Compare volume to its own recent average rather than reading the raw number.',
        ],
        keyPoints: ['Volume measures participation.', 'Compare against the recent average.'],
        quiz: [
          { question: 'A breakout on unusually low volume is…', options: ['Strongly confirmed', 'Less reliable', 'Guaranteed to fail', 'Irrelevant'], answer: 1, explanation: 'Low participation weakens confirmation.' },
        ],
      },
    ],
  },
  {
    id: 'technical',
    title: 'Technical indicators',
    level: 'Intermediate',
    summary: 'Moving averages, RSI, MACD, Bollinger Bands, and ATR — what they measure and their limits.',
    lessons: [
      {
        id: 'moving-averages',
        title: 'Moving averages',
        minutes: 7,
        body: [
          'A simple moving average (SMA) is the average close over N periods. An exponential moving average (EMA) weights recent prices more, so it reacts faster.',
          'Price above a rising average suggests an uptrend. A short average crossing above a long one (for example 20 over 50) is a classic trend-following signal; crossing below is the opposite.',
          'Averages lag by design. In sideways markets crossovers whipsaw — producing many small losses.',
        ],
        keyPoints: ['SMA is smooth, EMA is faster.', 'Crossovers follow trends.', 'They lag and whipsaw in ranges.'],
        practice: 'In Charts enable SMA 20 and SMA 50. Then run Tools → Strategy lab → SMA crossover on two different instruments.',
        quiz: [
          { question: 'Which reacts faster to recent price changes?', options: ['SMA 50', 'EMA 20', 'SMA 200', 'They are identical'], answer: 1, explanation: 'Shorter period and exponential weighting both increase responsiveness.' },
          { question: 'Where do moving-average crossovers perform worst?', options: ['Strong trends', 'Sideways ranges', 'Gap-up days', 'Dividend dates'], answer: 1, explanation: 'Ranges cause repeated false crossovers (whipsaws).' },
        ],
      },
      {
        id: 'rsi-macd',
        title: 'RSI and MACD (momentum)',
        minutes: 8,
        body: [
          'RSI (Relative Strength Index) scales recent gains vs losses from 0 to 100. Readings above 70 are called overbought and below 30 oversold — but strong trends can stay overbought for a long time.',
          'MACD is the difference between the 12- and 26-period EMAs, with a 9-period signal line. The histogram shows the gap between them; shrinking bars suggest fading momentum.',
          'Divergence — price making a new high while the indicator does not — can warn that momentum is weakening. It is a warning, not a timing signal.',
        ],
        keyPoints: ['RSI 70/30 are guides, not rules.', 'MACD tracks momentum shifts.', 'Divergence is a warning only.'],
        practice: 'In Charts enable RSI and MACD. Look for a point where price made a new high but RSI did not.',
        quiz: [
          { question: 'RSI stays above 70 for weeks during a strong rally. This means…', options: ['You must short immediately', 'Strong momentum can persist while overbought', 'The indicator is broken', 'Volume is zero'], answer: 1, explanation: 'Overbought is not the same as a reversal.' },
          { question: 'MACD line is the difference between…', options: ['Two SMAs of volume', '12- and 26-period EMAs', 'High and low', 'RSI and price'], answer: 1, explanation: 'MACD = EMA12 − EMA26.' },
        ],
      },
      {
        id: 'volatility',
        title: 'Bollinger Bands and ATR (volatility)',
        minutes: 6,
        body: [
          'Bollinger Bands place lines two standard deviations above and below a 20-period average. Narrow bands mark quiet periods that often precede larger moves; wide bands mark high volatility.',
          'ATR (Average True Range) measures the typical range of a candle in rupees. Traders use multiples of ATR to place stops outside normal noise and to size positions so risk stays constant across instruments.',
        ],
        keyPoints: ['Bands squeeze before expansions.', 'ATR measures normal noise.', 'Use ATR for stop distance and sizing.'],
        quiz: [
          { question: 'ATR is ₹20. A stop ₹5 below entry is likely…', options: ['Too wide', 'Inside normal noise and easily hit', 'Perfect', 'Not allowed'], answer: 1, explanation: 'A stop much smaller than ATR is often hit by ordinary fluctuations.' },
        ],
      },
    ],
  },
  {
    id: 'risk',
    title: 'Risk management',
    level: 'Intermediate',
    summary: 'Position sizing, stop-losses, risk/reward, expectancy, and drawdowns — the core of survival.',
    lessons: [
      {
        id: 'position-sizing',
        title: 'The 1% rule and position sizing',
        minutes: 8,
        body: [
          'Decide how much of your capital you are willing to lose on one trade — commonly 0.5–2%. With ₹10,00,000 and 1% risk, the maximum loss per trade is ₹10,000.',
          'Position size = risk amount ÷ per-unit risk. If entry is ₹500 and stop is ₹480, per-unit risk is ₹20, so you can buy 500 shares (₹10,000 ÷ ₹20).',
          'This makes every trade risk the same rupee amount regardless of price or volatility, so a string of losses cannot wipe you out.',
        ],
        keyPoints: ['Fix risk per trade first.', 'Size = risk ÷ (entry − stop).', 'Small consistent risk enables survival.'],
        practice: 'Use the position-size helper on the Trade screen before placing an order.',
        quiz: [
          { question: 'Capital ₹5,00,000, risk 1%, entry ₹250, stop ₹240. Quantity?', options: ['50', '200', '500', '2,000'], answer: 2, explanation: '₹5,000 ÷ ₹10 = 500 shares.' },
          { question: 'Why size positions by risk rather than a fixed number of shares?', options: ['Brokers require it', 'It keeps loss per trade consistent', 'It increases leverage', 'It avoids taxes'], answer: 1, explanation: 'Risk-based sizing normalises losses across trades.' },
        ],
      },
      {
        id: 'risk-reward',
        title: 'Risk/reward and expectancy',
        minutes: 8,
        body: [
          'Risk/reward compares potential gain to potential loss. A 1:3 trade risks ₹1 to make ₹3. At 1:3, a 25% win rate is roughly break-even before costs, so up to 75% of trades can lose if the average win and loss match the plan.',
          'Expectancy = (win rate × average win) − (loss rate × average loss). Positive expectancy across many trades is what makes a system profitable; a single trade proves nothing.',
          'Track every trade in a journal so these numbers come from your real behaviour, not hope.',
        ],
        keyPoints: ['Higher R:R lowers the win rate you need.', 'Expectancy is the true measure.', 'Judge systems over many trades.'],
        practice: 'Try Tools → Expectancy with 35% wins at 1:3 and then 60% wins at 1:0.5.',
        quiz: [
          { question: '40% win rate, average win ₹3,000, average loss ₹1,000. Expectancy?', options: ['−₹600', '₹600', '₹1,200', '₹0'], answer: 1, explanation: '0.4×3000 − 0.6×1000 = ₹600 per trade.' },
          { question: 'Break-even win rate for a 1:2 risk/reward (ignoring costs)?', options: ['50%', 'About 33%', '67%', '20%'], answer: 1, explanation: '1 ÷ (1 + 2) ≈ 33%.' },
        ],
      },
      {
        id: 'drawdowns',
        title: 'Drawdowns and recovery math',
        minutes: 6,
        body: [
          'A drawdown is the fall from a peak. Losses need larger gains to recover: −10% needs +11%, −25% needs +33%, −50% needs +100%.',
          'This asymmetry is why capping losses matters more than maximising wins. Many traders stop trading or halve size after a set drawdown (for example 10%) to reassess.',
        ],
        keyPoints: ['Recovery needs more than the loss.', 'Set a maximum drawdown rule in advance.'],
        quiz: [
          { question: 'After a 50% loss, what gain returns you to the start?', options: ['50%', '75%', '100%', '150%'], answer: 2, explanation: 'Half the money must double.' },
        ],
      },
    ],
  },
  {
    id: 'strategies',
    title: 'Trading styles and strategy testing',
    level: 'Intermediate',
    summary: 'Trend following, mean reversion, breakouts — and how to test ideas honestly.',
    lessons: [
      {
        id: 'styles',
        title: 'Trend following, mean reversion, breakouts',
        minutes: 8,
        body: [
          'Trend following buys strength and holds while the trend persists. It has low win rates but occasional large winners.',
          'Mean reversion buys weakness expecting a bounce toward an average (for example RSI below 30). It has high win rates but can suffer large losses when a decline keeps going.',
          'Breakout trading enters when price escapes a range. It depends on follow-through and suffers from false breakouts.',
          'No style works in all market conditions. Matching the style to the regime — trending or ranging — is part of the skill.',
        ],
        keyPoints: ['Each style has a typical win-rate and payoff profile.', 'Market regime decides which works.'],
        practice: 'In Tools → Strategy lab, compare all four rules on SIMIDX and EKAM. Notice which wins where.',
        quiz: [
          { question: 'Which style typically has a low win rate but large winners?', options: ['Mean reversion', 'Trend following', 'Scalping', 'Buy and hold'], answer: 1, explanation: 'Trend following lets a few big winners pay for many small losses.' },
        ],
      },
      {
        id: 'backtesting',
        title: 'Backtesting without fooling yourself',
        minutes: 8,
        body: [
          'A backtest applies fixed rules to past data. It is useful for rejecting bad ideas, not for proving good ones.',
          'Common traps: overfitting (tuning parameters until the past looks perfect), look-ahead bias (using information not available at the time), survivorship bias (testing only stocks that still exist), and ignoring costs and slippage.',
          'Test on data you did not tune on, include charges, compare against buy-and-hold, and then paper trade forward before risking money.',
        ],
        keyPoints: ['Backtests reject ideas more reliably than they confirm them.', 'Watch for overfitting and look-ahead bias.', 'Always compare with buy-and-hold and include costs.'],
        quiz: [
          { question: 'Tweaking settings until the backtest looks perfect is called…', options: ['Diversification', 'Overfitting', 'Hedging', 'Averaging'], answer: 1, explanation: 'Overfitting fits noise and rarely works forward.' },
          { question: 'Testing only companies that exist today introduces…', options: ['Survivorship bias', 'Slippage', 'Leverage', 'Liquidity'], answer: 0, explanation: 'Failed or delisted companies are excluded, inflating results.' },
        ],
      },
    ],
  },
  {
    id: 'derivatives',
    title: 'Futures and options basics',
    level: 'Advanced',
    summary: 'Leverage, lots, margins, calls, puts, premium, and why F&O losses are common.',
    lessons: [
      {
        id: 'futures',
        title: 'Futures and leverage',
        minutes: 8,
        body: [
          'A futures contract is an agreement to buy or sell an underlying at a set price on a future date. Contracts trade in fixed lot sizes and require margin — a fraction of the contract value.',
          'Leverage magnifies both gains and losses. With 20% margin, a 5% adverse move loses about 25% of your margin. Positions are marked to market daily; you may need to add funds.',
        ],
        keyPoints: ['Futures = leveraged obligation.', 'Small moves → large P&L relative to margin.', 'Daily mark-to-market.'],
        quiz: [
          { question: 'Margin is 20% of contract value. A 5% adverse move loses roughly what share of margin?', options: ['5%', '10%', '25%', '100%'], answer: 2, explanation: '5% ÷ 20% = 25%.' },
        ],
      },
      {
        id: 'options',
        title: 'Calls, puts, and premium',
        minutes: 9,
        body: [
          'A call gives the buyer the right, not the obligation, to buy at the strike price; a put gives the right to sell. The buyer pays a premium; the seller (writer) receives it and takes on the obligation.',
          'Premium = intrinsic value + time value. Time value decays as expiry approaches (theta), faster near the end. Higher expected volatility raises premiums.',
          'Option buyers have limited loss (the premium) but most short-dated options expire worthless. Option sellers collect premium often but face large, sometimes unlimited, losses.',
        ],
        keyPoints: ['Right vs obligation.', 'Time value decays.', 'Buyers: capped loss, low probability. Sellers: capped gain, tail risk.'],
        practice: 'Use Tools → Option payoff to find a call’s breakeven at expiry.',
        quiz: [
          { question: 'Long call: strike ₹20,000, premium ₹150. Breakeven at expiry?', options: ['₹19,850', '₹20,000', '₹20,150', '₹20,300'], answer: 2, explanation: 'Strike + premium.' },
          { question: 'What is the maximum loss for an option buyer?', options: ['Unlimited', 'The premium paid', 'The strike price', 'The margin'], answer: 1, explanation: 'The buyer can lose only the premium.' },
        ],
      },
    ],
  },
  {
    id: 'fundamentals',
    title: 'Fundamental analysis',
    level: 'Intermediate',
    summary: 'Reading a business: revenue, profit, valuation ratios, and balance-sheet risk.',
    lessons: [
      {
        id: 'statements',
        title: 'The three financial statements',
        minutes: 8,
        body: [
          'The income statement shows revenue, expenses, and profit over a period. The balance sheet shows assets, liabilities, and equity at a point in time. The cash-flow statement shows actual cash in and out.',
          'Profit can be shaped by accounting choices; operating cash flow is harder to disguise. Persistent profit without matching cash flow deserves scrutiny.',
        ],
        keyPoints: ['Income statement = performance.', 'Balance sheet = position.', 'Cash flow = reality check.'],
        quiz: [
          { question: 'Which statement best checks whether profits turn into cash?', options: ['Balance sheet', 'Cash-flow statement', 'Shareholding pattern', 'Annual report cover'], answer: 1, explanation: 'Operating cash flow shows cash actually generated.' },
        ],
      },
      {
        id: 'ratios',
        title: 'P/E, ROE, and debt',
        minutes: 8,
        body: [
          'P/E = price ÷ earnings per share: how much the market pays for ₹1 of annual profit. A high P/E implies high growth expectations, not automatically overvaluation.',
          'ROE = net profit ÷ shareholders’ equity: how efficiently the company uses owners’ money. Debt-to-equity shows financial leverage; high debt magnifies risk in downturns.',
          'Compare ratios within the same industry and across time; a single number rarely tells the full story.',
        ],
        keyPoints: ['P/E reflects expectations.', 'ROE measures efficiency.', 'Compare within sectors.'],
        quiz: [
          { question: 'Price ₹600, EPS ₹30. P/E?', options: ['5', '20', '30', '600'], answer: 1, explanation: '600 ÷ 30 = 20.' },
        ],
      },
    ],
  },
  {
    id: 'psychology',
    title: 'Trading psychology and process',
    level: 'Intermediate',
    summary: 'Biases, discipline, trading plans, and journaling.',
    lessons: [
      {
        id: 'biases',
        title: 'Biases that cost traders money',
        minutes: 7,
        body: [
          'Loss aversion makes us hold losers too long and sell winners too early. Confirmation bias makes us seek only information that agrees with our position. Recency bias overweights the last few trades.',
          'FOMO (fear of missing out) drives late entries after big moves; revenge trading tries to win back a loss immediately, usually with larger size and worse setups.',
          'The fix is a written plan, pre-defined exits, fixed risk per trade, and a cooling-off rule after a set number of losses.',
        ],
        keyPoints: ['Name the bias to manage it.', 'Pre-commit exits and size.', 'Use a daily loss limit.'],
        quiz: [
          { question: 'Doubling size right after a loss to “win it back” is…', options: ['Position sizing', 'Revenge trading', 'Hedging', 'Averaging'], answer: 1, explanation: 'Revenge trading is an emotional response that increases risk.' },
          { question: 'Holding a losing trade hoping it returns to cost is driven mainly by…', options: ['Loss aversion', 'Diversification', 'Liquidity', 'Volatility'], answer: 0, explanation: 'People feel losses more strongly than gains and avoid realising them.' },
        ],
      },
      {
        id: 'plan-journal',
        title: 'Your trading plan and journal',
        minutes: 6,
        body: [
          'A trading plan defines what you trade, your setups, entry trigger, stop placement, targets, position size, maximum daily loss, and when you will not trade.',
          'A journal records each trade’s setup, entry, stop, target, exit, emotions, and lesson. Review weekly: which setups actually make money, and which mistakes repeat?',
        ],
        keyPoints: ['Plan before the market opens.', 'Journal every trade.', 'Review weekly.'],
        practice: 'Record your next three paper trades in Me → Journal, including your emotion at entry.',
        quiz: [
          { question: 'The main purpose of a trade journal is to…', options: ['Satisfy the broker', 'Measure and improve your real behaviour', 'Reduce taxes', 'Predict prices'], answer: 1, explanation: 'Journals turn experience into data you can learn from.' },
        ],
      },
    ],
  },
];

export const GLOSSARY: Array<{ term: string; meaning: string }> = [
  { term: 'Ask', meaning: 'The lowest price a seller is currently willing to accept.' },
  { term: 'ATR', meaning: 'Average True Range — the typical size of a price bar, used for stops and sizing.' },
  { term: 'Bid', meaning: 'The highest price a buyer is currently willing to pay.' },
  { term: 'Breakout', meaning: 'Price moving beyond a defined support or resistance zone.' },
  { term: 'CAGR', meaning: 'Compound annual growth rate — the steady yearly rate that links a start and end value.' },
  { term: 'Demat account', meaning: 'An electronic account that holds your securities with a depository.' },
  { term: 'Drawdown', meaning: 'Decline from a peak value to a subsequent low.' },
  { term: 'Expectancy', meaning: 'Average profit or loss per trade over many trades.' },
  { term: 'F&O', meaning: 'Futures and options — leveraged derivative contracts.' },
  { term: 'Intraday', meaning: 'A position opened and closed on the same trading day.' },
  { term: 'Limit order', meaning: 'An order to trade only at a specified price or better.' },
  { term: 'Liquidity', meaning: 'How easily an asset can be traded without moving its price.' },
  { term: 'Lot size', meaning: 'The fixed number of units in one derivatives contract.' },
  { term: 'MACD', meaning: 'Moving Average Convergence Divergence — a momentum indicator using EMA 12 and 26.' },
  { term: 'Margin', meaning: 'Funds required to open or hold a leveraged position.' },
  { term: 'Mark-to-market', meaning: 'Daily settlement of profits and losses on open derivatives positions.' },
  { term: 'P/E ratio', meaning: 'Share price divided by earnings per share.' },
  { term: 'Premium', meaning: 'The price paid for an option.' },
  { term: 'Resistance', meaning: 'A price zone where selling has repeatedly stopped advances.' },
  { term: 'RSI', meaning: 'Relative Strength Index — momentum oscillator from 0 to 100.' },
  { term: 'SEBI', meaning: 'Securities and Exchange Board of India, the market regulator.' },
  { term: 'Slippage', meaning: 'Difference between expected and actual fill price.' },
  { term: 'Spread', meaning: 'Difference between the best ask and best bid.' },
  { term: 'Stop-loss', meaning: 'An order that exits a position when price reaches a set level.' },
  { term: 'STT', meaning: 'Securities Transaction Tax, levied on exchange trades in India.' },
  { term: 'Support', meaning: 'A price zone where buying has repeatedly stopped declines.' },
  { term: 'T+1', meaning: 'Settlement one trading day after the trade date.' },
  { term: 'Theta', meaning: 'Rate at which an option loses time value as expiry approaches.' },
];

export function allLessons(): Array<Lesson & { moduleId: string; moduleTitle: string }> {
  return CURRICULUM.flatMap((module) => module.lessons.map((lesson) => ({ ...lesson, moduleId: module.id, moduleTitle: module.title })));
}

export function findLesson(lessonId: string) {
  return allLessons().find((lesson) => lesson.id === lessonId);
}
