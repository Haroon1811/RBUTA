import { useMemo, useState } from 'react';
import { Pressable, Text, TextInput, useWindowDimensions, View } from 'react-native';

import { Sparkline } from '../../components/Charts';
import { Page, styles } from '../../components/Page';
import { CALCULATORS, rupees } from '../../lib/finance';
import { backtest, INSTRUMENTS, type BacktestRule } from '../../lib/market';

const RULES: Array<{ id: BacktestRule; label: string; text: string }> = [
  { id: 'sma-cross', label: 'SMA crossover', text: 'Hold while the 20-day average is above the 50-day average; exit otherwise. A trend-following rule.' },
  { id: 'rsi-reversion', label: 'RSI reversion', text: 'Buy when RSI falls below 30; exit when it rises above 55. A mean-reversion rule.' },
  { id: 'breakout', label: 'Breakout', text: 'Buy a close above the previous 50-day high; exit below the previous 20-day low.' },
  { id: 'buy-hold', label: 'Buy & hold', text: 'Buy on day one and hold. The benchmark every active rule should beat after costs.' },
];

export default function ToolsScreen() {
  const { width } = useWindowDimensions();
  const chartWidth = Math.min(width, 720) - 44 - 38;
  const [group, setGroup] = useState<'Investing' | 'Trading'>('Trading');
  const available = CALCULATORS.filter((item) => item.group === group);
  const [calcId, setCalcId] = useState('riskreward');
  const calculator = CALCULATORS.find((item) => item.id === calcId) ?? available[0];
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [shown, setShown] = useState<ReturnType<typeof calculator.compute> | null>(null);

  const [symbol, setSymbol] = useState(INSTRUMENTS[0].symbol);
  const [rule, setRule] = useState<BacktestRule>('sma-cross');
  const result = useMemo(() => backtest(symbol, rule), [symbol, rule]);
  const ruleInfo = RULES.find((item) => item.id === rule)!;

  function value(key: string, initial: string): string {
    return inputs[`${calculator.id}.${key}`] ?? initial;
  }

  function run() {
    const parsed: Record<string, number> = {};
    for (const field of calculator.fields) parsed[field.key] = Number(value(field.key, field.initial));
    if (Object.values(parsed).some((entry) => !Number.isFinite(entry))) {
      setShown('Enter a valid number in each field.');
      return;
    }
    setShown(calculator.compute(parsed));
  }

  function chooseGroup(next: 'Investing' | 'Trading') {
    setGroup(next);
    setCalcId(CALCULATORS.find((item) => item.group === next)!.id);
    setShown(null);
  }

  return (
    <Page title="Tools" eyebrow="CALCULATORS · STRATEGY LAB">
      <View style={styles.panel}>
        <View style={styles.segmentRow}>
          {(['Trading', 'Investing'] as const).map((item) => (
            <Pressable key={item} accessibilityRole="button" onPress={() => chooseGroup(item)} style={[styles.choice, group === item && styles.selectedChoice]}>
              <Text style={[styles.choiceText, group === item && styles.selectedChoiceText]}>{item}</Text>
            </Pressable>
          ))}
        </View>
        <View style={styles.segmentRow}>
          {available.map((item) => (
            <Pressable key={item.id} accessibilityRole="button" onPress={() => { setCalcId(item.id); setShown(null); }} style={[styles.choice, calculator.id === item.id && styles.selectedChoice]}>
              <Text style={[styles.choiceText, calculator.id === item.id && styles.selectedChoiceText]}>{item.label}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.footnote}>{calculator.description}</Text>
        {calculator.fields.map((field) => (
          <View key={field.key} style={{ gap: 5 }}>
            <Text style={styles.label}>{field.label}</Text>
            <TextInput accessibilityLabel={field.label} keyboardType="decimal-pad" value={value(field.key, field.initial)} onChangeText={(text) => setInputs((previous) => ({ ...previous, [`${calculator.id}.${field.key}`]: text }))} style={styles.input} />
          </View>
        ))}
        <Pressable accessibilityRole="button" onPress={run} style={styles.button}><Text style={styles.buttonText}>Calculate</Text></Pressable>
        {typeof shown === 'string' ? <Text accessibilityLiveRegion="polite" style={styles.message}>{shown}</Text> : null}
        {shown && typeof shown !== 'string' ? (
          <View style={styles.lessonBlock}>
            <Text style={styles.value}>{shown.headline}</Text>
            {shown.lines.map((line) => <Text key={line} style={styles.footnote}>{line}</Text>)}
            <Text style={styles.footnote}>Illustrative result from your assumptions. Not a forecast or recommendation.</Text>
          </View>
        ) : null}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Strategy lab</Text>
        <Text style={styles.footnote}>Test a rule on the first 500 simulated days with ₹1,00,000 and 0.1% cost per trade. Prices after day 500 are kept unseen for forward paper trading.</Text>
        <View style={styles.segmentRow}>
          {INSTRUMENTS.map((item) => (
            <Pressable key={item.symbol} accessibilityRole="button" onPress={() => setSymbol(item.symbol)} style={[styles.choice, symbol === item.symbol && styles.selectedChoice]}>
              <Text style={[styles.choiceText, symbol === item.symbol && styles.selectedChoiceText]}>{item.symbol}</Text>
            </Pressable>
          ))}
        </View>
        <View style={styles.segmentRow}>
          {RULES.map((item) => (
            <Pressable key={item.id} accessibilityRole="button" onPress={() => setRule(item.id)} style={[styles.choice, rule === item.id && styles.selectedChoice]}>
              <Text style={[styles.choiceText, rule === item.id && styles.selectedChoiceText]}>{item.label}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.footnote}>{ruleInfo.text}</Text>
        <Sparkline values={result.equity} width={chartWidth} height={90} />
        <View style={styles.progressRow}><Text style={styles.body}>Strategy return</Text><Text style={styles.rowTitle}>{result.returnPct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Buy & hold return</Text><Text style={styles.rowTitle}>{result.buyHoldPct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Trades · win rate</Text><Text style={styles.rowTitle}>{result.trades} · {result.winRatePct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Maximum drawdown</Text><Text style={styles.rowTitle}>{result.maxDrawdownPct}%</Text></View>
        <Text style={styles.footnote}>Ending value {rupees(Math.round(100000 * (1 + result.returnPct / 100)))}. Compare rules across several instruments: a rule that wins on one series may lose on another. Backtests on one simulated path cannot prove an edge.</Text>
      </View>
    </Page>
  );
}
