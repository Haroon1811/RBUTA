import { useMemo, useState } from 'react';
import { Alert, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { rupees } from '../../lib/finance';
import { INSTRUMENTS, lastPrice, TOTAL_DAYS, HISTORY_DAYS } from '../../lib/market';
import {
  advanceDay,
  canAdvance,
  cancelOrder,
  estimateCharges,
  INITIAL_CASH,
  placeOrder,
  portfolioValue,
  positionSize,
  type OrderType,
  type Side,
} from '../../lib/paper';
import { defaultState, useStore } from '../../lib/store';

export default function TradeScreen() {
  const { state, update } = useStore();
  const paper = state.paper;
  const [symbol, setSymbol] = useState(INSTRUMENTS[0].symbol);
  const [side, setSide] = useState<Side>('buy');
  const [type, setType] = useState<OrderType>('market');
  const [quantity, setQuantity] = useState('10');
  const [price, setPrice] = useState('');
  const [riskPercent, setRiskPercent] = useState('1');
  const [stop, setStop] = useState('');
  const [message, setMessage] = useState('');

  const quote = lastPrice(symbol, paper.day);
  const totals = useMemo(() => portfolioValue(paper), [paper]);
  const qty = Number(quantity);
  const triggerPrice = type === 'market' ? quote : Number(price);
  const estimate = Number.isFinite(qty) && qty > 0 && Number.isFinite(triggerPrice) && triggerPrice > 0 ? estimateCharges(side, qty * triggerPrice) : null;
  const sizing = positionSize(totals.total, Number(riskPercent), quote, Number(stop));
  const daysLeft = TOTAL_DAYS - HISTORY_DAYS - paper.day;

  function submit() {
    const result = placeOrder(paper, { symbol, side, type, quantity: qty, price: triggerPrice });
    if (typeof result === 'string') {
      setMessage(result);
      return;
    }
    update((previous) => ({ ...previous, paper: result }));
    setMessage(type === 'market' ? `${side === 'buy' ? 'Bought' : 'Sold'} ${qty} ${symbol} at ${rupees(quote)} (virtual).` : `${type} order placed. It fills only if a later day's range reaches ${rupees(triggerPrice)}.`);
  }

  function advance(days: number) {
    let next = paper;
    const events: string[] = [];
    for (let i = 0; i < days && canAdvance(next); i += 1) {
      const result = advanceDay(next);
      next = result.state;
      events.push(...result.events);
    }
    update((previous) => ({ ...previous, paper: next }));
    setMessage(events.length ? events.slice(-4).join('\n') : `Advanced to day ${next.day}.`);
  }

  function resetAccount() {
    Alert.alert('Reset paper account?', 'This restores ₹10,00,000 virtual cash, clears positions, orders and trade history, and restarts the simulation day.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Reset', style: 'destructive', onPress: () => { update((previous) => ({ ...previous, paper: defaultState().paper })); setMessage('Paper account reset.'); } },
    ]);
  }

  const held = Object.entries(paper.positions);

  return (
    <Page title="Trade" eyebrow="PAPER TRADING · VIRTUAL MONEY">
      <View style={styles.panel}>
        <Text style={styles.label}>ACCOUNT VALUE · SIMULATION DAY {paper.day}</Text>
        <Text style={styles.value}>{rupees(totals.total)}</Text>
        <Text style={styles.body}>Cash {rupees(paper.cash)} · Holdings {rupees(totals.holdings)}</Text>
        <Text style={styles.footnote}>Unrealised {rupees(totals.unrealized)} · Realised after charges {rupees(totals.realized)} · Since start {(((totals.total / INITIAL_CASH) - 1) * 100).toFixed(2)}%</Text>
        <View style={styles.segmentRow}>
          <Pressable accessibilityRole="button" disabled={!canAdvance(paper)} onPress={() => advance(1)} style={[styles.button, local.flex, !canAdvance(paper) && styles.disabledButton]}><Text style={styles.buttonText}>Next day</Text></Pressable>
          <Pressable accessibilityRole="button" disabled={!canAdvance(paper)} onPress={() => advance(5)} style={[styles.choice, !canAdvance(paper) && styles.disabledButton]}><Text style={styles.choiceText}>+5 days</Text></Pressable>
          <Pressable accessibilityRole="button" disabled={!canAdvance(paper)} onPress={() => advance(20)} style={[styles.choice, !canAdvance(paper) && styles.disabledButton]}><Text style={styles.choiceText}>+20 days</Text></Pressable>
        </View>
        <Text style={styles.footnote}>{daysLeft} simulated trading days remain. Time only moves when you advance it, so you can study each decision without pressure.</Text>
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Order ticket</Text>
        <View style={styles.segmentRow}>
          {INSTRUMENTS.map((item) => (
            <Pressable key={item.symbol} accessibilityRole="button" onPress={() => setSymbol(item.symbol)} style={[styles.choice, symbol === item.symbol && styles.selectedChoice]}>
              <Text style={[styles.choiceText, symbol === item.symbol && styles.selectedChoiceText]}>{item.symbol}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.value}>{rupees(quote)}</Text>
        <View style={styles.segmentRow}>
          {(['buy', 'sell'] as Side[]).map((item) => (
            <Pressable key={item} accessibilityRole="button" onPress={() => setSide(item)} style={[styles.choice, side === item && styles.selectedChoice]}>
              <Text style={[styles.choiceText, side === item && styles.selectedChoiceText]}>{item.toUpperCase()}</Text>
            </Pressable>
          ))}
          {(['market', 'limit', 'stop'] as OrderType[]).map((item) => (
            <Pressable key={item} accessibilityRole="button" onPress={() => setType(item)} style={[styles.choice, type === item && styles.selectedChoice]}>
              <Text style={[styles.choiceText, type === item && styles.selectedChoiceText]}>{item[0].toUpperCase() + item.slice(1)}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.label}>Quantity</Text>
        <TextInput accessibilityLabel="Quantity" keyboardType="number-pad" value={quantity} onChangeText={setQuantity} style={styles.input} />
        {type !== 'market' ? (
          <>
            <Text style={styles.label}>{type === 'limit' ? 'Limit price (₹)' : 'Stop trigger (₹)'}</Text>
            <TextInput accessibilityLabel="Order price" keyboardType="decimal-pad" value={price} onChangeText={setPrice} style={styles.input} />
          </>
        ) : null}
        <Text style={styles.footnote}>
          {type === 'market' ? 'Fills now at the current simulated price.' : type === 'limit' ? 'Buy limits fill at your price or lower; sell limits at your price or higher.' : 'Sell stops protect a long position when price falls to the trigger; buy stops enter on strength. Gaps can fill you at a worse price.'}
        </Text>
        {estimate ? <Text style={styles.footnote}>Estimated value {rupees(qty * triggerPrice)} · charges about {rupees(estimate.total)} (brokerage {rupees(estimate.brokerage)}, STT {rupees(estimate.stt)}, exchange {rupees(estimate.exchange)}, stamp {rupees(estimate.stamp)}, GST {rupees(estimate.gst)}). Teaching estimate only.</Text> : null}
        <Pressable accessibilityRole="button" onPress={submit} style={styles.button}><Text style={styles.buttonText}>{type === 'market' ? `${side === 'buy' ? 'Buy' : 'Sell'} ${symbol}` : `Place ${type} ${side}`}</Text></Pressable>
        {message ? <Text accessibilityLiveRegion="polite" style={styles.footnote}>{message}</Text> : null}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Position size helper</Text>
        <Text style={styles.footnote}>Risk a fixed share of the account on each trade. Size = risk amount ÷ (entry − stop).</Text>
        <Text style={styles.label}>Risk per trade (% of account)</Text>
        <TextInput accessibilityLabel="Risk percent" keyboardType="decimal-pad" value={riskPercent} onChangeText={setRiskPercent} style={styles.input} />
        <Text style={styles.label}>Stop-loss price (₹), entry is {rupees(quote)}</Text>
        <TextInput accessibilityLabel="Stop-loss price" keyboardType="decimal-pad" value={stop} onChangeText={setStop} style={styles.input} />
        {sizing ? (
          <>
            <Text style={styles.body}>Risk {rupees(sizing.riskAmount)} · ₹{sizing.perUnitRisk} per unit · quantity {sizing.quantity}</Text>
            <Text style={styles.footnote}>Exposure {rupees(sizing.exposure)} ({((sizing.exposure / totals.total) * 100).toFixed(1)}% of the account). Cap exposure too; a tight stop can create an oversized position.</Text>
            <Pressable accessibilityRole="button" onPress={() => { setQuantity(String(sizing.quantity)); setSide('buy'); }} style={styles.choice}><Text style={styles.choiceText}>Use this quantity</Text></Pressable>
          </>
        ) : <Text style={styles.footnote}>Enter a risk percentage and a stop price different from the entry.</Text>}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Open positions</Text>
        {held.length ? held.map(([sym, position]) => {
          const now = lastPrice(sym, paper.day);
          const pnl = (now - position.averagePrice) * position.quantity;
          return (
            <View key={sym} style={styles.progressRow}>
              <View style={styles.flexText}>
                <Text style={styles.rowTitle}>{sym} · {position.quantity} @ {rupees(position.averagePrice)}</Text>
                <Text style={styles.footnote}>Now {rupees(now)} · P&L {rupees(Math.round(pnl * 100) / 100)}</Text>
              </View>
              <Pressable accessibilityRole="button" onPress={() => { setSymbol(sym); setSide('sell'); setType('market'); setQuantity(String(position.quantity)); }} style={styles.choice}><Text style={styles.choiceText}>Close</Text></Pressable>
            </View>
          );
        }) : <Text style={styles.footnote}>No open positions.</Text>}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Pending orders</Text>
        {paper.orders.length ? paper.orders.map((order) => (
          <View key={order.id} style={styles.progressRow}>
            <Text style={[styles.body, local.flex]}>{order.type} {order.side} {order.quantity} {order.symbol} @ {rupees(order.price)}</Text>
            <Pressable accessibilityRole="button" onPress={() => update((previous) => ({ ...previous, paper: cancelOrder(previous.paper, order.id) }))} style={styles.choice}><Text style={styles.choiceText}>Cancel</Text></Pressable>
          </View>
        )) : <Text style={styles.footnote}>No pending orders.</Text>}
      </View>

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Trade history</Text>
        {paper.trades.length ? paper.trades.slice(0, 15).map((trade) => (
          <View key={trade.id} style={styles.progressRow}>
            <View style={styles.flexText}>
              <Text style={styles.rowTitle}>{trade.side.toUpperCase()} {trade.quantity} {trade.symbol} @ {rupees(trade.price)}</Text>
              <Text style={styles.footnote}>Day {trade.day} · {trade.note} · charges {rupees(trade.charges)}{trade.side === 'sell' ? ` · realised ${rupees(trade.realized)}` : ''}</Text>
            </View>
          </View>
        )) : <Text style={styles.footnote}>No trades yet.</Text>}
        <Pressable accessibilityRole="button" onPress={resetAccount} style={styles.dangerButton}><Text style={styles.buttonText}>Reset paper account</Text></Pressable>
      </View>
      <Text style={styles.footnote}>Simulation only. Prices are generated, fills are idealised (no queue or partial fills), and short selling and leverage are not simulated.</Text>
    </Page>
  );
}

const local = StyleSheet.create({ flex: { flex: 1 } });
