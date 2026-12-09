import { useEffect, useState } from 'react';
import { Link } from 'expo-router';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import {
  calculateBuildTool,
  calculateSip,
  completeBuildChallenge,
  fetchBuildChallenges,
  fetchBuildIndicators,
  fetchBuildPortfolios,
  fetchPaperAccount,
  fetchBuildWhy,
  planBuildPortfolio,
  replayBuildScenario,
  submitPaperOrder,
  type BuildCalculation,
  type BuildChallenge,
  type BuildIndicators,
  type BuildPortfolio,
  type BuildPortfolioPlan,
  type BuildScenario,
  type PaperAccount,
} from '../../lib/api';
import { useSession } from '../../lib/session';

type Section = 'plan' | 'replay' | 'paper' | 'challenges';
type Tool = 'sip' | 'goal' | 'lump-sum' | 'inflation' | 'retirement' | 'charges' | 'tax';
type Field = { key: string; label: string; keyboardType?: 'default' | 'decimal-pad' };

const toolFields: Record<Tool, Field[]> = {
  sip: [
    { key: 'monthly_amount', label: 'Monthly contribution (INR)' },
    { key: 'annual_rate_percent', label: 'Assumed annual rate (%)' },
    { key: 'months', label: 'Months' },
  ],
  goal: [
    { key: 'goal_amount', label: 'Goal amount (INR)' },
    { key: 'annual_rate_percent', label: 'Assumed annual rate (%)' },
    { key: 'months', label: 'Months' },
  ],
  'lump-sum': [
    { key: 'principal', label: 'Starting amount (INR)' },
    { key: 'annual_rate_percent', label: 'Assumed annual rate (%)' },
    { key: 'years', label: 'Years' },
  ],
  inflation: [
    { key: 'amount', label: 'Amount today (INR)' },
    { key: 'annual_inflation_percent', label: 'Assumed annual inflation (%)' },
    { key: 'years', label: 'Years' },
  ],
  retirement: [
    { key: 'monthly_expenses_today', label: 'Monthly expenses today (INR)' },
    { key: 'years_to_retirement', label: 'Years to retirement' },
    { key: 'years_in_retirement', label: 'Years in retirement' },
    { key: 'annual_inflation_percent', label: 'Assumed annual inflation (%)' },
    { key: 'annual_retirement_return_percent', label: 'Assumed annual return in retirement (%)' },
  ],
  charges: [
    { key: 'trade_value', label: 'Trade value (INR)' },
    { key: 'brokerage_percent', label: 'Assumed brokerage (%)' },
    { key: 'exchange_percent', label: 'Assumed exchange charges (%)' },
    { key: 'stamp_percent', label: 'Assumed stamp duty (%)' },
    { key: 'transaction_tax_percent', label: 'Assumed transaction tax (%)' },
    { key: 'gst_percent', label: 'Assumed GST (%)' },
  ],
  tax: [
    { key: 'gain', label: 'Gain amount (INR)' },
    { key: 'tax_rate_percent', label: 'Assumed tax rate (%)' },
    { key: 'exemption_amount', label: 'Assumed exemption (INR)' },
  ],
};

const initialInputs: Record<string, string> = {
  monthly_amount: '1000', annual_rate_percent: '0', months: '12',
  goal_amount: '100000', principal: '10000', years: '5', amount: '100000',
  annual_inflation_percent: '6', monthly_expenses_today: '50000',
  years_to_retirement: '20', years_in_retirement: '25',
  annual_retirement_return_percent: '5', trade_value: '10000',
  brokerage_percent: '0.1', exchange_percent: '0.01', stamp_percent: '0.02',
  transaction_tax_percent: '0.1', gst_percent: '18', gain: '10000',
  tax_rate_percent: '10', exemption_amount: '0',
};

const toolLabels: Record<Tool, string> = {
  sip: 'SIP', goal: 'Goal', 'lump-sum': 'Lump sum', inflation: 'Inflation',
  retirement: 'Retirement', charges: 'Charges', tax: 'Tax estimate',
};

function formatRupees(value: number): string {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

function NumericField({ label, value, onChangeText, keyboardType = 'decimal-pad' }: { label: string; value: string; onChangeText: (value: string) => void; keyboardType?: 'default' | 'decimal-pad' }) {
  return (
    <View style={local.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput accessibilityLabel={label} keyboardType={keyboardType} value={value} onChangeText={onChangeText} style={styles.input} />
    </View>
  );
}

function MiniBars({ values, label }: { values: number[]; label: string }) {
  const maximum = Math.max(...values, 1);
  return (
    <View accessibilityRole="image" accessibilityLabel={label} style={local.chart}>
      {values.map((value, index) => (
        <View key={`${index}-${value}`} style={local.barColumn}>
          <View style={[local.bar, { height: Math.max(3, (value / maximum) * 76) }]} />
        </View>
      ))}
    </View>
  );
}

export default function BuildScreen() {
  const { session } = useSession();
  const [section, setSection] = useState<Section>('plan');
  const [tool, setTool] = useState<Tool>('sip');
  const [inputs, setInputs] = useState(initialInputs);
  const [side, setSide] = useState<'buy' | 'sell'>('buy');
  const [calculation, setCalculation] = useState<BuildCalculation | null>(null);
  const [portfolios, setPortfolios] = useState<BuildPortfolio[]>([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState<BuildPortfolio | null>(null);
  const [portfolioAmount, setPortfolioAmount] = useState('100000');
  const [portfolioPlan, setPortfolioPlan] = useState<BuildPortfolioPlan | null>(null);
  const [indicators, setIndicators] = useState<BuildIndicators | null>(null);
  const [scenarioAmount, setScenarioAmount] = useState('1000');
  const [scenarioStart, setScenarioStart] = useState('2005-01-31');
  const [scenarioEnd, setScenarioEnd] = useState('2010-12-31');
  const [strategy, setStrategy] = useState<'monthly' | 'lump_sum'>('monthly');
  const [scenario, setScenario] = useState<BuildScenario | null>(null);
  const [paper, setPaper] = useState<PaperAccount | null>(null);
  const [quantity, setQuantity] = useState('1');
  const [challenges, setChallenges] = useState<BuildChallenge[]>([]);
  const [whyTopic, setWhyTopic] = useState('market risk');
  const [whyResult, setWhyResult] = useState<Awaited<ReturnType<typeof fetchBuildWhy>> | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchBuildPortfolios().then(setPortfolios).catch(() => setMessage('Starter portfolios are unavailable.'));
    fetchBuildIndicators().then(setIndicators).catch(() => setMessage('Synthetic indicators are unavailable.'));
  }, []);

  useEffect(() => {
    if (!session) {
      setPaper(null);
      setChallenges([]);
      return;
    }
    fetchPaperAccount(session.access_token).then(setPaper).catch(() => setMessage('Paper account is unavailable.'));
    fetchBuildChallenges(session.access_token).then(setChallenges).catch(() => setMessage('Challenges are unavailable.'));
  }, [session]);

  function updateInput(key: string, value: string) {
    setInputs((previous) => ({ ...previous, [key]: value }));
  }

  async function runCalculation() {
    const fieldValues = Object.fromEntries(toolFields[tool].map((field) => [field.key, Number(inputs[field.key])]));
    if (Object.values(fieldValues).some((value) => !Number.isFinite(value))) {
      setMessage('Enter a valid number in each field.');
      return;
    }
    setBusy(true);
    setMessage('');
    try {
      const result = tool === 'sip'
        ? await calculateSip({ monthly_amount: fieldValues.monthly_amount, annual_rate_percent: fieldValues.annual_rate_percent, months: fieldValues.months })
        : await calculateBuildTool(tool, { ...fieldValues, ...(tool === 'charges' ? { side } : {}) });
      setCalculation(result);
      setMessage('');
    } catch {
      setCalculation(null);
      setMessage('Check the input bounds and try again.');
    } finally {
      setBusy(false);
    }
  }

  async function runScenario() {
    setBusy(true);
    setMessage('');
    try {
      setScenario(await replayBuildScenario({
        amount: Number(scenarioAmount), start: scenarioStart, end: scenarioEnd, strategy,
      }));
    } catch {
      setScenario(null);
      setMessage('Choose a valid amount and a date range with at least two sample months.');
    } finally {
      setBusy(false);
    }
  }

  async function planSelectedPortfolio() {
    if (!selectedPortfolio) return;
    setBusy(true);
    setMessage('');
    try {
      setPortfolioPlan(await planBuildPortfolio(selectedPortfolio.id, Number(portfolioAmount)));
    } catch {
      setPortfolioPlan(null);
      setMessage('Enter a valid budget and choose a starter allocation.');
    } finally {
      setBusy(false);
    }
  }

  async function sendPaperOrder(orderSide: 'buy' | 'sell') {
    if (!session) return;
    setBusy(true);
    setMessage('');
    try {
      setPaper(await submitPaperOrder(session.access_token, orderSide, Number(quantity)));
      setMessage(`Sample ${orderSide} recorded. No real order was placed.`);
    } catch {
      setMessage('Order was not recorded. Check quantity and available virtual funds or units.');
    } finally {
      setBusy(false);
    }
  }

  async function completeChallenge(challengeId: string) {
    if (!session) return;
    setBusy(true);
    try {
      setChallenges(await completeBuildChallenge(session.access_token, challengeId));
      setMessage('Challenge marked complete for this account.');
    } catch {
      setMessage('Challenge progress could not be saved.');
    } finally {
      setBusy(false);
    }
  }

  async function findWhy() {
    setBusy(true);
    setMessage('');
    try {
      setWhyResult(await fetchBuildWhy(whyTopic.trim()));
    } catch {
      setWhyResult(null);
      setMessage('Cited material is unavailable for that topic.');
    } finally {
      setBusy(false);
    }
  }

  const resultValue = calculation?.projected_value_inr
    ?? calculation?.required_monthly_amount_inr
    ?? calculation?.estimated_corpus_inr
    ?? calculation?.estimated_tax_inr
    ?? calculation?.total_inr
    ?? calculation?.future_cost_inr
    ?? calculation?.today_value_inr;
  const scenarioBars = scenario?.series.filter((_, index) => index % Math.max(1, Math.ceil((scenario?.series.length ?? 1) / 24)) === 0).map((point) => point.value_inr) ?? [];

  return (
    <Page title="Build" eyebrow="PLAN · SIMULATE · PRACTISE">
      <View style={styles.segmentRow}>
        {(['plan', 'replay', 'paper', 'challenges'] as Section[]).map((item) => (
          <Pressable key={item} accessibilityRole="tab" accessibilityState={{ selected: section === item }} onPress={() => setSection(item)} style={[styles.choice, section === item && styles.selectedChoice]}>
            <Text style={[styles.choiceText, section === item && styles.selectedChoiceText]}>{item[0].toUpperCase() + item.slice(1)}</Text>
          </Pressable>
        ))}
      </View>

      {section === 'plan' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Calculators</Text>
            <View style={styles.segmentRow}>
              {(Object.keys(toolLabels) as Tool[]).map((item) => (
                <Pressable key={item} accessibilityRole="button" accessibilityState={{ selected: tool === item }} onPress={() => { setTool(item); setCalculation(null); }} style={[styles.choice, tool === item && styles.selectedChoice]}>
                  <Text style={[styles.choiceText, tool === item && styles.selectedChoiceText]}>{toolLabels[item]}</Text>
                </Pressable>
              ))}
            </View>
            {toolFields[tool].map((field) => (
              <NumericField key={field.key} label={field.label} value={inputs[field.key]} onChangeText={(value) => updateInput(field.key, value)} />
            ))}
            {tool === 'charges' ? (
              <View style={styles.segmentRow}>
                {(['buy', 'sell'] as const).map((item) => (
                  <Pressable key={item} accessibilityRole="button" accessibilityState={{ selected: side === item }} onPress={() => setSide(item)} style={[styles.choice, side === item && styles.selectedChoice]}>
                    <Text style={[styles.choiceText, side === item && styles.selectedChoiceText]}>{item.toUpperCase()}</Text>
                  </Pressable>
                ))}
              </View>
            ) : null}
            <Pressable accessibilityRole="button" disabled={busy} onPress={runCalculation} style={[styles.button, busy && styles.disabledButton]}>
              <Text style={styles.buttonText}>{busy ? 'Calculating' : 'Calculate'}</Text>
            </Pressable>
            {calculation && resultValue !== undefined ? (
              <View style={styles.lessonBlock}>
                <Text style={styles.value}>{formatRupees(resultValue)}</Text>
                {calculation.total_inr !== undefined ? <Text style={styles.footnote}>Brokerage {formatRupees(calculation.brokerage_inr ?? 0)} · exchange {formatRupees(calculation.exchange_inr ?? 0)} · stamp {formatRupees(calculation.stamp_inr ?? 0)} · transaction tax {formatRupees(calculation.transaction_tax_inr ?? 0)} · GST {formatRupees(calculation.gst_inr ?? 0)}</Text> : null}
                {tool === 'inflation' ? <Text style={styles.body}>Projected nominal cost at the end of the period.</Text> : null}
                {calculation.method ? <Text style={styles.footnote}>{calculation.method}</Text> : null}
                {tool === 'sip' ? <Text style={styles.footnote}>Assumes end-of-month contributions.</Text> : null}
                <Text style={styles.footnote}>{calculation.source} · {calculation.as_of} · {calculation.mode}. Assumptions are illustrative, not forecasts or recommendations.</Text>
              </View>
            ) : null}
          </View>

          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Starter allocations</Text>
            <Text style={styles.footnote}>Educational examples only. Asset-class labels are not investable products.</Text>
            <View style={styles.segmentRow}>
              {portfolios.map((portfolio) => (
                <Pressable key={portfolio.id} onPress={() => { setSelectedPortfolio(portfolio); setPortfolioPlan(null); }} style={[styles.choice, selectedPortfolio?.id === portfolio.id && styles.selectedChoice]}>
                  <Text style={[styles.choiceText, selectedPortfolio?.id === portfolio.id && styles.selectedChoiceText]}>{portfolio.name}</Text>
                </Pressable>
              ))}
            </View>
            {selectedPortfolio ? (
              <View style={styles.lessonBlock}>
                <Text style={styles.body}>{selectedPortfolio.description}</Text>
                {selectedPortfolio.allocations.map((allocation) => (
                  <View key={allocation.asset_class} style={styles.progressRow}>
                    <Text style={styles.body}>{allocation.asset_class}</Text><Text style={styles.rowTitle}>{allocation.weight_percent}%</Text>
                  </View>
                ))}
                <NumericField label="Planning amount (INR)" value={portfolioAmount} onChangeText={(value) => { setPortfolioAmount(value); setPortfolioPlan(null); }} />
                <Pressable accessibilityRole="button" disabled={busy} onPress={planSelectedPortfolio} style={[styles.button, busy && styles.disabledButton]}>
                  <Text style={styles.buttonText}>Calculate target amounts</Text>
                </Pressable>
                {portfolioPlan ? portfolioPlan.allocations.map((allocation) => (
                  <View key={`target-${allocation.asset_class}`} style={styles.progressRow}>
                    <Text style={styles.body}>{allocation.asset_class} · {allocation.weight_percent}%</Text>
                    <Text style={styles.rowTitle}>{formatRupees(allocation.target_amount_inr)}</Text>
                  </View>
                )) : null}
                {portfolioPlan ? <Text style={styles.footnote}>{portfolioPlan.source} · as of {portfolioPlan.as_of} · sample.</Text> : null}
                <Text style={styles.footnote}>Source: Rbuta-authored examples · as of 2025-01-01 · sample · no security selection or recommendation.</Text>
              </View>
            ) : null}
          </View>

          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Learn why</Text>
            <TextInput accessibilityLabel="Topic for cited explanation" placeholder="Topic, for example market risk" value={whyTopic} onChangeText={setWhyTopic} style={styles.input} />
            <Pressable accessibilityRole="button" disabled={busy || whyTopic.trim().length < 2} onPress={findWhy} style={[styles.button, (busy || whyTopic.trim().length < 2) && styles.disabledButton]}>
              <Text style={styles.buttonText}>Find cited material</Text>
            </Pressable>
            {whyResult ? (
              <View style={styles.lessonBlock}>
                <Text style={styles.body}>{whyResult.answer}</Text>
                {whyResult.sources.map((source, index) => (
                  <View key={`${source.source}-${index}`} style={styles.citation}>
                    <Text style={styles.rowTitle}>{source.title}</Text>
                    <Text selectable style={styles.footnote}>{source.source} · {source.as_of} · {source.mode}</Text>
                  </View>
                ))}
                <Text style={styles.footnote}>Confidence: {whyResult.confidence} · retrieval only, no investment recommendation.</Text>
              </View>
            ) : null}
          </View>
        </>
      ) : null}

      {section === 'replay' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Synthetic indicator watchlist</Text>
            {indicators ? (
              <>
                <Text style={styles.value}>{indicators.symbol} · {formatRupees(indicators.sample_price_inr)}</Text>
                <Text style={styles.footnote}>Synthetic history through {indicators.as_of} · {indicators.source}</Text>
                <MiniBars values={indicators.points.map((point) => point.adjusted_close)} label="Synthetic adjusted monthly sample prices over the latest 24 months" />
                <Text style={styles.body}>12-month average {formatRupees(indicators.moving_average_12m)} · 36-month average {formatRupees(indicators.moving_average_36m)}</Text>
                <Text style={styles.body}>12-month sample return {indicators.rolling_return_12m_percent ?? 'Unavailable'}% · maximum drawdown {indicators.maximum_drawdown_percent}% · annualized volatility {indicators.annualized_volatility_percent ?? 'Unavailable'}%</Text>
                <Text style={styles.footnote}>{indicators.interpretation}</Text>
              </>
            ) : <Text style={styles.footnote}>Loading sample indicators…</Text>}
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Replay a sample period</Text>
            <Text style={styles.footnote}>Only the synthetic monthly series is available; this is not a real crash or market history.</Text>
            <NumericField label="Monthly contribution or lump sum (INR)" value={scenarioAmount} onChangeText={setScenarioAmount} />
            <NumericField label="Start date (YYYY-MM-DD)" keyboardType="default" value={scenarioStart} onChangeText={setScenarioStart} />
            <NumericField label="End date (YYYY-MM-DD)" keyboardType="default" value={scenarioEnd} onChangeText={setScenarioEnd} />
            <View style={styles.segmentRow}>
              {(['monthly', 'lump_sum'] as const).map((item) => (
                <Pressable key={item} accessibilityRole="button" accessibilityState={{ selected: strategy === item }} onPress={() => setStrategy(item)} style={[styles.choice, strategy === item && styles.selectedChoice]}>
                  <Text style={[styles.choiceText, strategy === item && styles.selectedChoiceText]}>{item === 'monthly' ? 'Monthly' : 'Lump sum'}</Text>
                </Pressable>
              ))}
            </View>
            <Pressable accessibilityRole="button" disabled={busy} onPress={runScenario} style={[styles.button, busy && styles.disabledButton]}>
              <Text style={styles.buttonText}>Replay sample</Text>
            </Pressable>
            {scenario ? (
              <View style={styles.lessonBlock}>
                <Text style={styles.body}>Invested {formatRupees(scenario.invested_inr)} · sample ending value {formatRupees(scenario.ending_value_inr)} · change {formatRupees(scenario.change_inr)}</Text>
                <MiniBars values={scenarioBars} label="Synthetic scenario replay values" />
                <Text style={styles.footnote}>{scenario.start} to {scenario.end} · {scenario.observations} monthly observations · {scenario.source} · as of {scenario.as_of} · sample</Text>
                <Text style={styles.footnote}>{scenario.limitations}</Text>
              </View>
            ) : null}
          </View>
        </>
      ) : null}

      {section === 'paper' ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>Paper trading</Text>
          <Text style={styles.footnote}>Virtual funds only. One fictional DEMO instrument at a fixed sample price; no live quotes or broker connection.</Text>
          {!session ? (
            <Link href="/server/understand" asChild>
              <Pressable accessibilityRole="button" style={styles.button}><Text style={styles.buttonText}>Sign in on Understand</Text></Pressable>
            </Link>
          ) : paper ? (
            <>
              <Text style={styles.value}>{formatRupees(paper.virtual_balance_inr)}</Text>
              <Text style={styles.body}>Virtual cash {formatRupees(paper.cash_inr)} · DEMO units {paper.holdings[0]?.quantity ?? 0}</Text>
              <Text style={styles.footnote}>{paper.charge_assumption} Price {formatRupees(paper.holdings[0]?.sample_price_inr ?? 100)} · as of {paper.as_of} · sample.</Text>
              <NumericField label="DEMO units" value={quantity} onChangeText={setQuantity} />
              <View style={styles.segmentRow}>
                <Pressable accessibilityRole="button" disabled={busy} onPress={() => sendPaperOrder('buy')} style={[styles.button, local.orderButton, busy && styles.disabledButton]}><Text style={styles.buttonText}>Buy virtual units</Text></Pressable>
                <Pressable accessibilityRole="button" disabled={busy} onPress={() => sendPaperOrder('sell')} style={[styles.choice, busy && styles.disabledButton]}><Text style={styles.choiceText}>Sell virtual units</Text></Pressable>
              </View>
              <Text style={styles.sectionTitle}>Recent simulated orders</Text>
              {paper.trades.length ? paper.trades.slice(0, 10).map((trade) => (
                <View key={trade.id} style={styles.progressRow}>
                  <Text style={styles.body}>{trade.side.toUpperCase()} {trade.quantity} DEMO</Text>
                  <Text style={styles.footnote}>{formatRupees(trade.price_inr)} · fee {formatRupees(trade.charge_inr)}</Text>
                </View>
              )) : <Text style={styles.footnote}>No simulated orders yet.</Text>}
            </>
          ) : <Text style={styles.footnote}>Loading account-scoped paper ledger…</Text>}
        </View>
      ) : null}

      {section === 'challenges' ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>Build challenges</Text>
          <Text style={styles.footnote}>Rbuta-authored sample exercises · as of 2025-01-01. Private learning tasks; no return rankings or public leaderboard.</Text>
          {!session ? (
            <Link href="/server/understand" asChild>
              <Pressable accessibilityRole="button" style={styles.button}><Text style={styles.buttonText}>Sign in on Understand</Text></Pressable>
            </Link>
          ) : challenges.length ? challenges.map((challenge) => (
            <View key={challenge.id} style={styles.lessonBlock}>
              <Text style={styles.rowTitle}>{challenge.title}</Text>
              <Text style={styles.body}>{challenge.description}</Text>
              <Pressable accessibilityRole="button" disabled={busy || challenge.completed} onPress={() => completeChallenge(challenge.id)} style={[challenge.completed ? styles.choice : styles.button, busy && styles.disabledButton]}>
                <Text style={challenge.completed ? styles.choiceText : styles.buttonText}>{challenge.completed ? 'Completed' : 'Mark complete'}</Text>
              </Pressable>
            </View>
          )) : <Text style={styles.footnote}>Loading private challenges…</Text>}
        </View>
      ) : null}

      {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
      <Text style={styles.footnote}>Every projection depends on assumptions. Nothing here is an offer, forecast, personalized recommendation, or real transaction.</Text>
    </Page>
  );
}

const local = StyleSheet.create({
  field: { gap: 5 },
  chart: { alignItems: 'flex-end', flexDirection: 'row', gap: 2, height: 88, paddingTop: 8 },
  barColumn: { alignItems: 'center', flex: 1, justifyContent: 'flex-end' },
  bar: { backgroundColor: '#176b52', minHeight: 3, width: '100%' },
  orderButton: { flex: 1 },
});
