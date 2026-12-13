export type QuizQuestion = { question: string; options: string[]; answer: number; explanation: string };
export type LessonSource = { title: string; publisher: string; url: string; note: string; kind?: 'book' };

export type Lesson = {
  id: string;
  title: string;
  minutes: number;
  body: string[];
  keyPoints: string[];
  practice?: string;
  sources?: LessonSource[];
  quiz: QuizQuestion[];
};

export type Module = { id: string; title: string; level: 'Beginner' | 'Intermediate' | 'Advanced' | 'Graduate'; summary: string; lessons: Lesson[] };

export const CONTENT_SOURCE = 'Rbuta-authored educational curriculum';
export const CONTENT_REVIEWED = '2026-12';
export const CURRICULUM_LEVELS: Module['level'][] = ['Beginner', 'Intermediate', 'Advanced', 'Graduate'];
export const LEVEL_DESCRIPTIONS: Record<Module['level'], string> = {
  Beginner: 'Build financial literacy and understand how markets and trades work.',
  Intermediate: 'Apply analysis, risk controls, and disciplined strategy evaluation.',
  Advanced: 'Study leveraged instruments, business fundamentals, and trading process.',
  Graduate: 'Develop quantitative, corporate-finance, portfolio, risk, and research skills through applied work.',
};

export type CuratedVideoLesson = {
  title: string;
  provider: string;
  channelHandle: string;
  searchTerms: string;
  offlineNote: string;
};

export const VIDEO_LESSONS_BY_LEVEL: Record<Module['level'], CuratedVideoLesson[]> = {
  Beginner: [
    {
      title: 'Compounding, inflation, and the time value of money',
      provider: 'Khan Academy',
      channelHandle: '@khanacademy',
      searchTerms: 'compound interest inflation time value of money',
      offlineNote: 'As you watch, compare nominal growth with purchasing power after inflation.',
    },
    {
      title: 'Risk, return, and diversification',
      provider: 'Khan Academy',
      channelHandle: '@khanacademy',
      searchTerms: 'risk return diversification investing',
      offlineNote: 'Diversification can reduce company-specific risk, but it cannot remove all market risk.',
    },
  ],
  Intermediate: [
    {
      title: 'Financial markets and institutions',
      provider: 'MIT OpenCourseWare',
      channelHandle: '@mitocw',
      searchTerms: 'financial markets institutions',
      offlineNote: 'Map each institution to its role in issuing, trading, clearing, or supervising securities.',
    },
    {
      title: 'Bonds, yields, and duration',
      provider: 'Khan Academy',
      channelHandle: '@khanacademy',
      searchTerms: 'bonds yield duration interest rates',
      offlineNote: 'Bond prices generally move opposite to yields; duration estimates sensitivity to rate changes.',
    },
  ],
  Advanced: [
    {
      title: 'Derivatives and risk management',
      provider: 'CFA Institute',
      channelHandle: '@CFAInstitute',
      searchTerms: 'derivatives risk management futures options',
      offlineNote: 'Distinguish hedging from speculation and identify leverage, liquidity, and counterparty risks.',
    },
    {
      title: 'Company valuation with discounted cash flows',
      provider: 'Aswath Damodaran',
      channelHandle: '@AswathDamodaranOnValuation',
      searchTerms: 'company valuation discounted cash flow DCF',
      offlineNote: 'A valuation is sensitive to assumptions; test how cash flows, growth, and discount rates change it.',
    },
  ],
  Graduate: [
    {
      title: 'Corporate finance, capital structure, and valuation',
      provider: 'Aswath Damodaran',
      channelHandle: '@AswathDamodaranOnValuation',
      searchTerms: 'corporate finance capital structure valuation',
      offlineNote: 'Connect financing choices to cost of capital, investment decisions, and enterprise value.',
    },
    {
      title: 'Portfolio theory and asset pricing',
      provider: 'MIT OpenCourseWare',
      channelHandle: '@mitocw',
      searchTerms: 'portfolio theory asset pricing',
      offlineNote: 'Relate portfolio risk to covariance and distinguish systematic risk from diversifiable risk.',
    },
  ],
};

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
        sources: [
          {
            kind: 'book',
            title: 'Reminiscences of a Stock Operator',
            publisher: 'Edwin Lefèvre · Project Gutenberg eBook 60979 (1923)',
            url: 'https://www.gutenberg.org/ebooks/60979',
            note: 'Project Gutenberg marks this edition public domain in the United States. A fictionalized narrative inspired by Jesse Livermore, not a verified trade ledger; check local copyright status.',
          },
        ],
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
    id: 'historical-evidence',
    title: 'Historical cases and strategy evidence',
    level: 'Intermediate',
    summary: 'Use documented market history and published research to examine risk, strategy claims, and data limitations.',
    lessons: [
      {
        id: '1929-crash-and-leverage',
        title: '1929: leverage and the long road back',
        minutes: 7,
        body: [
          'Federal Reserve History reports that the Dow Jones Industrial Average rose about sixfold from August 1921 to September 1929. Margin borrowing was common: buyers often paid only a fraction of a share’s price and borrowed the rest.',
          'The Dow fell nearly 13% on October 28, 1929, and nearly 12% the next day. By July 1932 it was about 89% below its 1929 peak and did not regain that level until November 1954.',
          'This historical price-index example shows how leverage can magnify losses and how a recovery can take much longer than an investor expects. It is not a reconstruction of an individual trade, and the index price history is not a total-return series.',
        ],
        keyPoints: ['Borrowing magnifies losses as well as gains.', 'An index recovery can take years or decades.', 'One historical episode is not a forecast or a trading signal.'],
        sources: [
          {
            title: 'Stock Market Crash of 1929',
            publisher: 'Federal Reserve History',
            url: 'https://www.federalreservehistory.org/essays/stock-market-crash-of-1929',
            note: 'Historical context and Dow Jones index levels; price returns do not include reinvested dividends.',
          },
        ],
        quiz: [
          { question: 'What risk of margin borrowing is illustrated by the 1929 case?', options: ['It removes market risk', 'It magnifies losses relative to the investor’s own capital', 'It guarantees a faster recovery', 'It prevents forced selling'], answer: 1, explanation: 'Borrowing increases exposure while leaving the debt to be repaid after a decline.' },
          { question: 'What should you conclude from one historical market episode?', options: ['The same event will repeat on schedule', 'The strategy is guaranteed to work', 'It is evidence to study, not a forecast', 'The market has no risk'], answer: 2, explanation: 'A historical case illustrates possible outcomes but cannot predict the next one.' },
        ],
      },
      {
        id: 'momentum-and-crash-risk',
        title: 'Momentum: a documented strategy with crash risk',
        minutes: 7,
        body: [
          'A common momentum approach compares recent returns, buying relatively stronger assets and selling or avoiding relatively weaker ones. The exact measurement period, universe, and trading rules vary.',
          'In their NBER research, Kent Daniel and Tobias Moskowitz describe positive average momentum returns across multiple asset classes alongside infrequent, persistent losses. They find these momentum crashes can occur after market declines, when volatility is high, and during sharp market rebounds.',
          'An average historical return does not describe the worst periods or guarantee that a strategy is investable after trading costs. Treat research findings as evidence to examine, not a promise or personal recommendation.',
        ],
        keyPoints: ['Strategy definitions and test periods matter.', 'Average returns can hide severe losses.', 'Study drawdowns, costs, and robustness as well as returns.'],
        sources: [
          {
            title: 'Momentum Crashes',
            publisher: 'National Bureau of Economic Research, Working Paper 20439',
            url: 'https://www.nber.org/papers/w20439',
            note: 'Research abstract and publication details; results do not guarantee future performance.',
          },
        ],
        quiz: [
          { question: 'What limitation of momentum does the cited research highlight?', options: ['It never has losing periods', 'It can suffer persistent losses during sharp rebounds after declines', 'It works only in one asset class', 'It removes the need to control risk'], answer: 1, explanation: 'The researchers document momentum crashes in high-volatility rebound conditions.' },
          { question: 'Why is an average historical return not enough to judge a strategy?', options: ['It hides the path and severity of losses', 'It includes every future outcome', 'It eliminates transaction costs', 'It proves the result is repeatable'], answer: 0, explanation: 'Averages can obscure large drawdowns, implementation costs, and changing market conditions.' },
        ],
      },
      {
        id: 'factor-investing-and-data',
        title: 'Factor investing: inspect the data recipe',
        minutes: 7,
        body: [
          'Factor investing groups securities by characteristics and tests the resulting portfolio returns. The Fama/French Data Library publishes historical research-return files; its factor descriptions define measures such as SMB (small minus big) and HML (high minus low book-to-market).',
          'A research portfolio is not automatically a fund an investor could have held. Before interpreting a backtest, check how the universe, portfolio formation, dividends, rebalancing, and data revisions are handled, then account for costs and taxes.',
          'Rbuta links to the original research data documentation but does not download, host, or redistribute those data. The app’s own chart and backtest examples remain explicitly synthetic.',
        ],
        keyPoints: ['A factor is a defined return series, not a guaranteed premium.', 'Methodology and data revisions affect results.', 'Separate published research data from this app’s synthetic simulator.'],
        sources: [
          {
            title: 'Fama/French Data Library',
            publisher: 'Kenneth R. French Data Library, Dartmouth',
            url: 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html',
            note: 'Original factor definitions and downloadable research-return files; external data is not included in Rbuta.',
          },
        ],
        quiz: [
          { question: 'What does a research factor return series establish?', options: ['A guaranteed return available to every investor', 'A return calculation under stated portfolio rules', 'A recommendation to buy a fund', 'A forecast of next month’s market'], answer: 1, explanation: 'It records an outcome under defined research conventions; it does not ensure the result is investable or repeatable.' },
          { question: 'Before trusting a factor backtest, what should you inspect?', options: ['Only its best year', 'Portfolio definitions, data treatment, and implementation costs', 'The color of the chart', 'Whether the strategy has a memorable name'], answer: 1, explanation: 'Data construction and real-world costs are essential to interpreting a backtest.' },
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
        sources: [
          {
            kind: 'book',
            title: 'Psychology of the Stock Market',
            publisher: 'G. C. Selden · Project Gutenberg eBook 75570 (1912)',
            url: 'https://www.gutenberg.org/ebooks/75570',
            note: 'Project Gutenberg marks this edition public domain in the United States. A historical perspective on market psychology, not current empirical research; check local copyright status.',
          },
          {
            kind: 'book',
            title: 'Memoirs of Extraordinary Popular Delusions and the Madness of Crowds',
            publisher: 'Charles Mackay · Project Gutenberg eBook 24518 (1841)',
            url: 'https://www.gutenberg.org/ebooks/24518',
            note: 'Project Gutenberg marks this edition public domain in the United States. A historical account of crowd manias, not a modern investment guide; check local copyright status.',
          },
        ],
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
  {
    id: 'indian-financial-system',
    title: 'Indian financial system and policy',
    level: 'Graduate',
    summary: 'Connect financial institutions, monetary policy, market structure, and regulation.',
    lessons: [
      {
        id: 'financial-system-and-intermediation',
        title: 'Financial institutions and intermediation',
        minutes: 15,
        body: [
          'A financial system moves savings toward households, firms, and governments that need funding. Banks transform deposits into loans; securities markets connect issuers and investors; insurers and pension funds pool long-horizon risks.',
          'Intermediation creates benefits but also risks: liquidity and maturity mismatch, credit losses, leverage, and interconnectedness. Analyse who bears each risk, what collateral or capital absorbs it, and how stress may spread.',
          'In India, the Reserve Bank of India oversees monetary policy and banking functions, while SEBI regulates securities markets. Exchanges, clearing corporations, depositories, banks, and brokers perform different roles. Their mandates and operating rules are not interchangeable.',
        ],
        keyPoints: ['Trace funding from saver to borrower.', 'Identify maturity, liquidity, credit, and leverage risks.', 'Distinguish institutional mandates; verify current rules with regulators.'],
        sources: [
          { title: 'Reserve Bank of India', publisher: 'Reserve Bank of India', url: 'https://www.rbi.org.in/', note: 'Official central-bank information; policies and regulations can change.' },
          { title: 'Securities and Exchange Board of India', publisher: 'SEBI', url: 'https://www.sebi.gov.in/', note: 'Official securities-market regulation and investor information.' },
        ],
        quiz: [
          { question: 'Which is a core function of financial intermediation?', options: ['Eliminating all investment risk', 'Channeling funds from savers to borrowers', 'Setting every listed company’s share price', 'Guaranteeing positive returns'], answer: 1, explanation: 'Intermediaries connect funding providers and users while managing, not eliminating, risks.' },
          { question: 'Why distinguish RBI and SEBI mandates?', options: ['Their responsibilities and regulated activities differ', 'They are two names for the same exchange', 'Only one institution exists in India', 'Regulation never changes'], answer: 0, explanation: 'Institutional roles differ; consult each regulator’s current material for specific rules.' },
        ],
      },
      {
        id: 'monetary-policy-and-market-rates',
        title: 'Monetary policy, rates, and asset prices',
        minutes: 15,
        body: [
          'Policy rates influence short-term funding conditions and can pass through to deposit, lending, and market rates. The path is not mechanical: inflation expectations, liquidity, fiscal borrowing, global rates, and risk premia also matter.',
          'Bond prices and yields move in opposite directions. A change in expected policy can reprice the yield curve before a policy decision; longer-term yields also embed expectations about inflation, growth, and term premia.',
          'For analysis, separate the observed event from the proposed transmission channel. A market move around an announcement alone does not establish that the policy caused it.',
        ],
        keyPoints: ['Trace the transmission channel rather than assuming a direct effect.', 'Yield curves reflect multiple expectations and premia.', 'Association around an announcement is not proof of causation.'],
        sources: [
          { title: 'Reserve Bank of India', publisher: 'Reserve Bank of India', url: 'https://www.rbi.org.in/', note: 'Official central-bank information and monetary-policy materials; confirm current policy details at source.' },
        ],
        quiz: [
          { question: 'Why can a long-term government bond yield rise even when the policy rate is unchanged?', options: ['Only the policy rate determines every yield', 'Expected inflation, future rates, supply, or term premia may change', 'Bond prices never affect yields', 'A yield curve contains no expectations'], answer: 1, explanation: 'Longer yields reflect several expected and risk-premium components.' },
          { question: 'A market price moves after a policy announcement. What does that establish by itself?', options: ['The policy caused the entire move', 'A guaranteed future return', 'Timing association, not causation', 'That the market was risk-free'], answer: 2, explanation: 'Other news and expectations can affect prices; causal claims need an appropriate research design.' },
        ],
      },
    ],
  },
  {
    id: 'quantitative-finance',
    title: 'Quantitative methods for finance',
    level: 'Graduate',
    summary: 'Use return mathematics, probability, covariance, and statistical estimation while respecting uncertainty.',
    lessons: [
      {
        id: 'returns-and-distributions',
        title: 'Returns, compounding, and distributions',
        minutes: 16,
        body: [
          'For price P, the simple return over one period is Rₜ = Pₜ/Pₜ₋₁ − 1. The log return is rₜ = ln(Pₜ/Pₜ₋₁); log returns add across time, while simple returns compound multiplicatively.',
          'The arithmetic mean estimates an average one-period return. The geometric mean describes the constant compounded rate linking start and end values. Volatility measures dispersion, not the probability of loss by itself.',
          'Annualising a standard deviation by multiplying by the square root of periods assumes conditions such as weakly dependent returns with stable variance. Financial returns can have fat tails, volatility clustering, and jumps, so a normal model may understate extremes.',
        ],
        keyPoints: ['Distinguish simple, log, arithmetic, and geometric returns.', 'Volatility is not a complete risk measure.', 'State the assumptions behind annualisation and distribution models.'],
        quiz: [
          { question: 'An asset rises from 100 to 110, then falls from 110 to 100. What is the two-period compounded return?', options: ['0%', '5%', '−1%', '10%'], answer: 0, explanation: 'The ending value equals the starting value, so the compounded return is 0%.' },
          { question: 'What does volatility alone fail to describe well?', options: ['The variability of returns', 'The direction of the next return', 'Tail shape and the severity of extreme losses', 'The definition of a standard deviation'], answer: 2, explanation: 'Standard deviation does not capture all tail-risk features or predict the next move.' },
        ],
      },
      {
        id: 'covariance-and-capm',
        title: 'Covariance, beta, and the CAPM',
        minutes: 18,
        body: [
          'Portfolio variance depends on each asset’s variance and on how asset returns move together. In matrix notation, portfolio variance is w′Σw, where w is the vector of portfolio weights and Σ is the covariance matrix.',
          'Market beta is commonly estimated as Cov(Rᵢ, Rₘ)/Var(Rₘ). The Capital Asset Pricing Model (CAPM) gives a theoretical expected return of r_f + βᵢ(E[Rₘ] − r_f), under restrictive assumptions.',
          'Beta and expected returns are estimates, not fixed properties. Results depend on the sample window, market proxy, and model assumptions; CAPM is a benchmark, not a guarantee or a complete description of risk.',
        ],
        keyPoints: ['Diversification depends on covariance, not just asset count.', 'Beta measures co-movement relative to a chosen market proxy.', 'Treat CAPM outputs as assumption-sensitive estimates.'],
        practice: 'Using a spreadsheet and clearly labelled sample data, estimate two assets’ correlation and compare the volatility of an equal-weight portfolio with each asset separately.',
        quiz: [
          { question: 'Two assets can diversify a portfolio most when their returns are…', options: ['Perfectly positively correlated', 'Less than perfectly positively correlated', 'Identical in every period', 'Both guaranteed to rise'], answer: 1, explanation: 'Less-than-perfect positive correlation can reduce portfolio variance, all else equal.' },
          { question: 'What does a CAPM expected-return estimate depend on?', options: ['Only the asset’s latest price', 'The risk-free rate, estimated beta, and market risk premium', 'A guarantee of future performance', 'The number of chart indicators'], answer: 1, explanation: 'CAPM combines those inputs under its theoretical assumptions.' },
        ],
      },
    ],
  },
  {
    id: 'corporate-finance-valuation',
    title: 'Corporate finance and valuation',
    level: 'Graduate',
    summary: 'Evaluate investment decisions, financing costs, cash flows, and valuation uncertainty.',
    lessons: [
      {
        id: 'capital-budgeting-and-wacc',
        title: 'Capital budgeting and cost of capital',
        minutes: 18,
        body: [
          'Net present value (NPV) discounts expected incremental cash flows at a rate reflecting their risk: NPV = Σ CFₜ/(1 + r)ᵗ − initial outlay. A positive NPV indicates value creation relative to the chosen assumptions and discount rate.',
          'The weighted average cost of capital (WACC) combines the required returns on debt and equity using market-value weights, commonly adjusting the cost of debt for tax effects. It is appropriate only when the project’s risk and financing assumptions fit the discount rate.',
          'Internal rate of return (IRR) is the rate that sets NPV to zero. Non-conventional cash flows can produce multiple IRRs, and projects of different scale or timing can rank differently. When NPV and IRR conflict, investigate the assumptions and prefer value measured in currency rather than relying on an IRR ranking alone.',
        ],
        keyPoints: ['NPV is conditional on cash-flow and discount-rate assumptions.', 'Match the discount rate to project risk.', 'IRR can mis-rank mutually exclusive projects or become ambiguous.'],
        quiz: [
          { question: 'A project has a positive NPV using a discount rate appropriate to its risk. What does that imply?', options: ['The forecast is certain', 'It adds value under the stated assumptions', 'Its IRR must be negative', 'It has no financing risk'], answer: 1, explanation: 'NPV is a conditional valuation result, not certainty about realized cash flows.' },
          { question: 'Why can IRR be misleading for cash flows that change sign more than once?', options: ['It can have multiple or no meaningful roots', 'It always equals the WACC', 'It ignores the initial investment', 'It is measured in currency'], answer: 0, explanation: 'Non-conventional cash flows may generate multiple IRRs or make IRR interpretation unreliable.' },
        ],
      },
      {
        id: 'discounted-cash-flow-and-sensitivity',
        title: 'DCF valuation and sensitivity analysis',
        minutes: 18,
        body: [
          'A discounted-cash-flow valuation forecasts cash available to capital providers and discounts it at a rate consistent with those cash flows. Enterprise value is then reconciled to equity value by accounting for net debt and other claims.',
          'A large share of many DCF estimates can come from terminal value. Small changes in long-run growth, margins, reinvestment, or discount rates can therefore move the result substantially.',
          'Sensitivity tables and scenarios expose this dependence; they do not turn uncertain inputs into precise facts. Comparable-company multiples provide a different lens but inherit differences in growth, accounting, leverage, and market sentiment.',
        ],
        keyPoints: ['Keep cash-flow definitions and discount rates consistent.', 'Inspect terminal-value assumptions and value drivers.', 'Use scenarios and comparable firms as cross-checks, not certainty.'],
        practice: 'Write a three-case valuation for a fictional company and identify which two assumptions explain most of the change in estimated value.',
        quiz: [
          { question: 'Why is a DCF sensitivity table useful?', options: ['It removes forecast uncertainty', 'It shows how valuation changes with key assumptions', 'It guarantees the market price', 'It replaces financial statements'], answer: 1, explanation: 'Sensitivity analysis makes the model’s dependence on uncertain inputs visible.' },
          { question: 'When comparing valuation multiples across companies, what should you check?', options: ['Only the ticker symbol', 'Growth, accounting, leverage, and business comparability', 'That every multiple is identical', 'Whether the share price is lower'], answer: 1, explanation: 'Differences in fundamentals and accounting can make raw multiples incomparable.' },
        ],
      },
    ],
  },
  {
    id: 'portfolio-and-fixed-income',
    title: 'Portfolio management and fixed income',
    level: 'Graduate',
    summary: 'Build risk-aware portfolios and analyse bond-price sensitivity and performance.',
    lessons: [
      {
        id: 'portfolio-optimization-and-model-risk',
        title: 'Portfolio optimization and estimation risk',
        minutes: 18,
        body: [
          'Mean-variance analysis chooses weights by balancing estimated expected return against portfolio variance w′Σw. Constraints such as long-only weights, position limits, and liquidity needs can make the solution more implementable.',
          'An optimizer can produce extreme allocations when small input changes affect estimated means or covariances. This is estimation error, not evidence that the calculated portfolio is truly optimal.',
          'Use benchmarks, diversification limits, robust or shrinkage estimates, and out-of-sample checks. Explain the investor objective and constraints before interpreting a mathematical optimum.',
        ],
        keyPoints: ['Optimization is conditional on uncertain inputs and chosen objectives.', 'Constraints and benchmarks make assumptions explicit.', 'A precise output can still be statistically fragile.'],
        quiz: [
          { question: 'Why can a mathematically optimal portfolio be unsuitable in practice?', options: ['Optimization never uses data', 'Small estimation errors can create unstable weights', 'Constraints always increase returns', 'Expected return is certain'], answer: 1, explanation: 'Estimated returns and covariances are noisy, so optimized weights can be fragile.' },
          { question: 'What should be defined before interpreting an optimized portfolio?', options: ['The objective, assumptions, and investment constraints', 'A guaranteed return', 'A prediction for every security', 'A preferred chart color'], answer: 0, explanation: 'The result only has meaning relative to its objective and assumptions.' },
        ],
      },
      {
        id: 'bond-duration-convexity',
        title: 'Bond duration, convexity, and yield risk',
        minutes: 18,
        body: [
          'A fixed-rate bond’s price generally falls when its required yield rises. Modified duration approximates percentage price change for a small yield move: ΔP/P ≈ −Dₘₒd × Δy, with yield expressed consistently.',
          'For larger changes, convexity improves the approximation by accounting for curvature. Duration and convexity are local sensitivity measures; they do not capture every risk, including credit deterioration, liquidity, embedded options, or reinvestment uncertainty.',
          'In an Indian fixed-income analysis, identify the issuer, cash-flow schedule, day-count and compounding conventions, and the relevant yield curve. Confirm current market conventions and instrument terms before relying on calculations.',
        ],
        keyPoints: ['Price and required yield generally move in opposite directions.', 'Duration is a first-order approximation; convexity captures curvature.', 'Credit, liquidity, and instrument-specific risks remain.'],
        quiz: [
          { question: 'A bond has modified duration of 5. If its yield rises by 1 percentage point, the duration-only estimate is approximately…', options: ['A 5% price decline', 'A 5% price increase', 'No price change', 'A 50% price decline'], answer: 0, explanation: '−5 × 0.01 = −0.05, or approximately a 5% decline before convexity and other effects.' },
          { question: 'What does convexity add to a duration estimate?', options: ['A guarantee of the bond’s return', 'A second-order adjustment for price-yield curvature', 'A measure of company revenue', 'A way to remove credit risk'], answer: 1, explanation: 'Convexity captures curvature in the bond price-yield relationship.' },
        ],
      },
    ],
  },
  {
    id: 'risk-and-derivatives',
    title: 'Derivatives and institutional risk',
    level: 'Graduate',
    summary: 'Interpret option sensitivities and compare tail-risk measures and stress scenarios.',
    lessons: [
      {
        id: 'option-greeks-and-hedging',
        title: 'Option Greeks and hedge limitations',
        minutes: 18,
        body: [
          'Delta approximates an option’s price sensitivity to the underlying; gamma measures how delta changes; theta describes sensitivity to time passage; vega measures sensitivity to implied volatility. These are local sensitivities under a pricing model.',
          'A delta hedge offsets first-order price exposure at a point in time. Gamma, volatility, jumps, transaction costs, and discrete rebalancing can cause the hedge to drift and lose money.',
          'Greeks depend on model inputs and market conditions. Use hypothetical payoffs and clearly stated assumptions; no hedge removes all risk or guarantees a profit.',
        ],
        keyPoints: ['Greeks are model-based local sensitivities.', 'Delta hedges need rebalancing and leave other exposures.', 'Measure costs, gaps, volatility, and model risk.'],
        quiz: [
          { question: 'A delta-neutral position can still gain or lose when implied volatility changes because of…', options: ['Vega exposure', 'A demat account', 'The bid alone', 'A guaranteed hedge'], answer: 0, explanation: 'Delta neutrality does not remove vega or other risks.' },
          { question: 'Why can a delta hedge require rebalancing?', options: ['Delta changes as price, time, and volatility change', 'Delta is always fixed', 'Hedging removes transaction costs', 'Options have no nonlinear exposure'], answer: 0, explanation: 'Delta is a changing local sensitivity; gamma and other inputs affect it.' },
        ],
      },
      {
        id: 'var-expected-shortfall-and-stress',
        title: 'VaR, expected shortfall, and stress testing',
        minutes: 18,
        body: [
          'Value at Risk (VaR) at a chosen confidence level estimates a loss threshold over a stated horizon under a model. It does not state how large losses can be beyond that threshold.',
          'Expected shortfall estimates the average loss in the tail beyond a VaR threshold, subject to the chosen method and data. Historical, parametric, and simulation-based approaches each inherit assumptions and data limitations.',
          'A robust risk review pairs statistical measures with stress scenarios, liquidity analysis, concentration limits, and model validation. Historical calm periods cannot rule out unprecedented shocks.',
        ],
        keyPoints: ['Always state confidence level, horizon, and methodology.', 'VaR does not measure the severity of losses beyond its threshold.', 'Combine tail measures with stress and liquidity analysis.'],
        quiz: [
          { question: 'What important information does VaR not provide by itself?', options: ['The specified confidence level', 'How severe losses may be beyond the VaR threshold', 'The selected time horizon', 'The loss threshold'], answer: 1, explanation: 'Expected shortfall and stress scenarios help examine losses in the tail.' },
          { question: 'Why use stress scenarios alongside historical VaR?', options: ['They guarantee no future losses', 'They examine plausible shocks missing from the estimation sample', 'They make model validation unnecessary', 'They remove liquidity risk'], answer: 1, explanation: 'Stress tests probe scenarios that limited historical samples may not contain.' },
        ],
      },
    ],
  },
  {
    id: 'empirical-finance-capstone',
    title: 'Empirical finance and capstone',
    level: 'Graduate',
    summary: 'Design defensible financial research and communicate an evidence-based analysis.',
    lessons: [
      {
        id: 'empirical-research-design',
        title: 'Research design, identification, and backtests',
        minutes: 18,
        body: [
          'Start with a falsifiable question, define the sample and variables before inspecting results, and distinguish prediction from causal explanation. A correlation or backtest alone does not identify a causal effect.',
          'Prevent look-ahead and survivorship bias, account for delisted securities where relevant, and separate model development from validation. Repeatedly trying specifications and reporting only the best result creates data-snooping risk.',
          'Document data provenance, missing observations, corporate actions, transaction costs, taxes, and market impact. Report uncertainty, robustness checks, and negative findings; reproducibility matters more than a striking headline return.',
        ],
        keyPoints: ['Predefine the question, sample, and evaluation method.', 'Separate in-sample development from out-of-sample evaluation.', 'Disclose data, costs, uncertainty, and unsuccessful tests.'],
        practice: 'Write a one-page protocol for testing a fictional monthly investment rule before looking at any results.',
        quiz: [
          { question: 'Why reserve data that were not used to tune a strategy?', options: ['To test whether results generalize beyond the development sample', 'To guarantee the strategy succeeds', 'To remove transaction costs', 'To make the sample larger after seeing results'], answer: 0, explanation: 'Out-of-sample evaluation helps reveal overfitting, though it does not guarantee future performance.' },
          { question: 'A backtest reports only the best of hundreds of tried rules. What is a key concern?', options: ['Data-snooping and selection bias', 'Too much reproducibility', 'Excess diversification', 'A guaranteed causal effect'], answer: 0, explanation: 'Selecting the best observed result from many trials can make noise look like evidence.' },
        ],
      },
      {
        id: 'integrated-finance-capstone',
        title: 'Capstone: an evidence-based finance memo',
        minutes: 25,
        body: [
          'Integrate the pathway by preparing a concise research memo on a fictional company, portfolio, or financial-market question. State the decision question, evidence, assumptions, analytical method, and relevant Indian market or regulatory context.',
          'Show the calculations that matter: cash-flow or return assumptions, valuation or risk measures, and at least one adverse scenario. Distinguish observed facts from estimates and identify what evidence could change your conclusion.',
          'Conclude with limitations, data provenance, conflicts or incentives, and a clear statement that the work is educational rather than personalised investment advice. A defensible process is more important than a confident prediction.',
        ],
        keyPoints: ['Make assumptions and evidence auditable.', 'Include a downside scenario and alternative explanation.', 'Communicate uncertainty, limitations, and conflicts.'],
        practice: 'Prepare a two-page memo using only fictional or properly licensed data. Include a thesis, valuation or risk analysis, downside case, citations, and limitations.',
        quiz: [
          { question: 'What makes a capstone conclusion academically defensible?', options: ['A confident price prediction', 'Transparent evidence, assumptions, methods, and limitations', 'A high backtested return alone', 'Omitting negative evidence'], answer: 1, explanation: 'A rigorous memo makes its reasoning and uncertainty open to review.' },
          { question: 'If a key assumption changes the conclusion, what should the memo do?', options: ['Hide the assumption', 'Show sensitivity and explain the limitation', 'Treat the estimate as certain', 'Remove the downside scenario'], answer: 1, explanation: 'Sensitivity analysis makes decision-relevant uncertainty explicit.' },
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
  return CURRICULUM_LEVELS.flatMap((level) => CURRICULUM
    .filter((module) => module.level === level)
    .flatMap((module) => module.lessons.map((lesson) => ({ ...lesson, moduleId: module.id, moduleTitle: module.title }))));
}

export function findLesson(lessonId: string) {
  return allLessons().find((lesson) => lesson.id === lessonId);
}
