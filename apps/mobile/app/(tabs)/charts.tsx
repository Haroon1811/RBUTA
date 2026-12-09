import { useMemo, useState } from 'react';
import { Pressable, Text, useWindowDimensions, View } from 'react-native';

import { OscillatorChart, PriceChart } from '../../components/Charts';
import { Page, styles } from '../../components/Page';
import { atr, bollinger, ema, INSTRUMENTS, macd, rsi, sma, stats, visible } from '../../lib/market';
import { useStore } from '../../lib/store';
import { rupees } from '../../lib/finance';

type Indicator = 'sma20' | 'sma50' | 'ema20' | 'bb';
type Pane = 'rsi' | 'macd' | 'none';

const WINDOW = 120;

export default function ChartsScreen() {
  const { state } = useStore();
  const { width: screenWidth } = useWindowDimensions();
  const chartWidth = Math.min(screenWidth, 720) - 44 - 38;
  const [symbol, setSymbol] = useState(INSTRUMENTS[0].symbol);
  const [mode, setMode] = useState<'line' | 'candles'>('candles');
  const [indicators, setIndicators] = useState<Indicator[]>(['sma20']);
  const [pane, setPane] = useState<Pane>('rsi');

  const all = useMemo(() => visible(symbol, state.paper.day), [symbol, state.paper.day]);
  const closes = useMemo(() => all.map((candle) => candle.close), [all]);
  const slice = <T,>(values: T[]) => values.slice(-WINDOW);
  const candles = slice(all);
  const last = all[all.length - 1];
  const previous = all[all.length - 2];
  const change = (last.close / previous.close - 1) * 100;
  const summary = stats(candles);
  const atrNow = atr(all).slice(-1)[0];
  const averageVolume = all.slice(-20).reduce((sum, candle) => sum + candle.volume, 0) / 20;
  const instrument = INSTRUMENTS.find((item) => item.symbol === symbol)!;

  const overlays = [
    indicators.includes('sma20') ? { values: slice(sma(closes, 20)), color: '#d98e04' } : null,
    indicators.includes('sma50') ? { values: slice(sma(closes, 50)), color: '#3367d6' } : null,
    indicators.includes('ema20') ? { values: slice(ema(closes, 20)), color: '#8e44ad' } : null,
    ...(indicators.includes('bb') ? [{ values: slice(bollinger(closes).upper), color: '#8aa39a' }, { values: slice(bollinger(closes).lower), color: '#8aa39a' }] : []),
  ].filter((item): item is { values: Array<number | null>; color: string } => item !== null);

  const macdData = pane === 'macd' ? macd(closes) : null;

  function toggle(item: Indicator) {
    setIndicators((current) => (current.includes(item) ? current.filter((value) => value !== item) : [...current, item]));
  }

  return (
    <Page title="Charts" eyebrow="SIMULATED INSTRUMENTS · NOT REAL PRICES">
      <View style={styles.segmentRow}>
        {INSTRUMENTS.map((item) => (
          <Pressable key={item.symbol} accessibilityRole="button" accessibilityState={{ selected: symbol === item.symbol }} onPress={() => setSymbol(item.symbol)} style={[styles.choice, symbol === item.symbol && styles.selectedChoice]}>
            <Text style={[styles.choiceText, symbol === item.symbol && styles.selectedChoiceText]}>{item.symbol}</Text>
          </Pressable>
        ))}
      </View>

      <View style={styles.panel}>
        <Text style={styles.label}>{instrument.name.toUpperCase()} · {instrument.sector.toUpperCase()}</Text>
        <Text style={styles.value}>{rupees(last.close)} <Text style={{ color: change >= 0 ? '#176b52' : '#b44838', fontSize: 16 }}>{change >= 0 ? '▲' : '▼'} {Math.abs(change).toFixed(2)}%</Text></Text>
        <Text style={styles.footnote}>Day {state.paper.day} of the simulation · O {last.open} · H {last.high} · L {last.low} · C {last.close}</Text>

        <View style={styles.segmentRow}>
          {(['candles', 'line'] as const).map((item) => (
            <Pressable key={item} accessibilityRole="button" onPress={() => setMode(item)} style={[styles.choice, mode === item && styles.selectedChoice]}>
              <Text style={[styles.choiceText, mode === item && styles.selectedChoiceText]}>{item === 'candles' ? 'Candles' : 'Line'}</Text>
            </Pressable>
          ))}
        </View>
        <PriceChart candles={candles} mode={mode} overlays={overlays} width={chartWidth} />
        <View style={styles.segmentRow}>
          {([['sma20', 'SMA 20'], ['sma50', 'SMA 50'], ['ema20', 'EMA 20'], ['bb', 'Bollinger']] as Array<[Indicator, string]>).map(([key, label]) => (
            <Pressable key={key} accessibilityRole="button" accessibilityState={{ selected: indicators.includes(key) }} onPress={() => toggle(key)} style={[styles.choice, indicators.includes(key) && styles.selectedChoice]}>
              <Text style={[styles.choiceText, indicators.includes(key) && styles.selectedChoiceText]}>{label}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.footnote}>Showing the latest {candles.length} daily candles. Advance the simulation day from the Trade tab to reveal new candles.</Text>
      </View>

      <View style={styles.panel}>
        <View style={styles.segmentRow}>
          {([['rsi', 'RSI 14'], ['macd', 'MACD'], ['none', 'Hide']] as Array<[Pane, string]>).map(([key, label]) => (
            <Pressable key={key} accessibilityRole="button" onPress={() => setPane(key)} style={[styles.choice, pane === key && styles.selectedChoice]}>
              <Text style={[styles.choiceText, pane === key && styles.selectedChoiceText]}>{label}</Text>
            </Pressable>
          ))}
        </View>
        {pane === 'rsi' ? (
          <>
            <OscillatorChart lines={[{ values: slice(rsi(closes)), color: '#8e44ad' }]} width={chartWidth} bounds={[0, 100]} guides={[30, 70]} />
            <Text style={styles.footnote}>RSI {Math.round(rsi(closes).slice(-1)[0] ?? 0)} · above 70 is often called overbought, below 30 oversold. Strong trends can stay at extremes.</Text>
          </>
        ) : null}
        {macdData ? (
          <>
            <OscillatorChart lines={[{ values: slice(macdData.line), color: '#3367d6' }, { values: slice(macdData.signal), color: '#d98e04' }]} bars={slice(macdData.histogram)} width={chartWidth} />
            <Text style={styles.footnote}>Blue MACD line, orange signal line, bars show the gap. Shrinking bars suggest fading momentum.</Text>
          </>
        ) : null}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Statistics (last {candles.length} days)</Text>
        <View style={styles.progressRow}><Text style={styles.body}>Return</Text><Text style={styles.rowTitle}>{summary.returnPct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Annualised volatility</Text><Text style={styles.rowTitle}>{summary.volatilityPct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Maximum drawdown</Text><Text style={styles.rowTitle}>{summary.maxDrawdownPct}%</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>ATR 14 (typical daily range)</Text><Text style={styles.rowTitle}>{atrNow ? rupees(Math.round(atrNow * 100) / 100) : '—'}</Text></View>
        <View style={styles.progressRow}><Text style={styles.body}>Volume vs 20-day average</Text><Text style={styles.rowTitle}>{(last.volume / averageVolume).toFixed(2)}×</Text></View>
        <Text style={styles.footnote}>Prices are generated by a seeded simulator with changing trend and volatility regimes. They are not real securities and are not predictive.</Text>
      </View>
    </Page>
  );
}
