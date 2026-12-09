import { Link } from 'expo-router';
import { useMemo, useState } from 'react';
import { Alert, Pressable, Text, TextInput, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { checkServer, setApiBase } from '../../lib/api';
import { allLessons, GLOSSARY } from '../../lib/curriculum';
import { rupees } from '../../lib/finance';
import { currentStreak, defaultState, useStore, type Goal, type JournalEntry } from '../../lib/store';

type Section = 'progress' | 'journal' | 'goals' | 'glossary' | 'settings';

function rMultiple(entry: JournalEntry): number | null {
  if (entry.exit === null) return null;
  const risk = Math.abs(entry.entry - entry.stop);
  if (!risk) return null;
  const move = entry.side === 'long' ? entry.exit - entry.entry : entry.entry - entry.exit;
  return Math.round((move / risk) * 100) / 100;
}

function monthsToGoal(goal: Goal): number | null {
  const r = goal.annualRate / 100 / 12;
  let value = goal.saved;
  for (let month = 1; month <= 1200; month += 1) {
    value = value * (1 + r) + goal.monthly;
    if (value >= goal.target) return month;
  }
  return null;
}

function Field({ label, value, onChange, numeric, multiline }: { label: string; value: string; onChange: (value: string) => void; numeric?: boolean; multiline?: boolean }) {
  return (
    <View style={{ gap: 5 }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput accessibilityLabel={label} keyboardType={numeric ? 'decimal-pad' : 'default'} multiline={multiline} value={value} onChangeText={onChange} style={[styles.input, multiline && styles.multiline]} />
    </View>
  );
}

export default function MeScreen() {
  const { state, update, reset } = useStore();
  const [section, setSection] = useState<Section>('progress');

  const lessons = allLessons();
  const done = lessons.filter((lesson) => state.completedLessons[lesson.id]).length;
  const streak = currentStreak(state.activityDays);
  const quizEntries = Object.values(state.quizResults);
  const quizCorrect = quizEntries.reduce((sum, item) => sum + item.correct, 0);
  const quizTotal = quizEntries.reduce((sum, item) => sum + item.total, 0);

  const [draft, setDraft] = useState({ symbol: 'SIMIDX', side: 'long' as 'long' | 'short', entry: '', stop: '', target: '', exit: '', setup: '', emotion: '', lesson: '' });
  const [journalMessage, setJournalMessage] = useState('');
  const closed = state.journal.map(rMultiple).filter((value): value is number => value !== null);
  const wins = closed.filter((value) => value > 0).length;
  const averageR = closed.length ? Math.round((closed.reduce((a, b) => a + b, 0) / closed.length) * 100) / 100 : 0;

  const [goalDraft, setGoalDraft] = useState({ name: '', target: '', saved: '0', monthly: '', annualRate: '10' });
  const [goalMessage, setGoalMessage] = useState('');

  const [query, setQuery] = useState('');
  const terms = useMemo(() => GLOSSARY.filter((item) => `${item.term} ${item.meaning}`.toLowerCase().includes(query.trim().toLowerCase())), [query]);

  const [url, setUrl] = useState(state.apiUrl);
  const [serverStatus, setServerStatus] = useState('');

  function saveEntry() {
    const entry = Number(draft.entry);
    const stop = Number(draft.stop);
    const target = Number(draft.target);
    const exit = draft.exit.trim() === '' ? null : Number(draft.exit);
    if (![entry, stop, target].every((value) => Number.isFinite(value) && value > 0) || (exit !== null && !(exit > 0))) {
      setJournalMessage('Entry, stop, and target must be positive numbers. Exit is optional.');
      return;
    }
    if (entry === stop) {
      setJournalMessage('Stop-loss must differ from the entry so risk can be measured.');
      return;
    }
    const item: JournalEntry = { id: `${Date.now()}`, createdAt: new Date().toISOString(), symbol: draft.symbol.trim().toUpperCase() || 'SIMIDX', side: draft.side, entry, stop, target, exit, setup: draft.setup.trim(), emotion: draft.emotion.trim(), lesson: draft.lesson.trim() };
    update((previous) => ({ ...previous, journal: [item, ...previous.journal].slice(0, 500) }));
    setDraft({ ...draft, entry: '', stop: '', target: '', exit: '', setup: '', emotion: '', lesson: '' });
    setJournalMessage('Entry saved on this device.');
  }

  function saveGoal() {
    const target = Number(goalDraft.target);
    const saved = Number(goalDraft.saved);
    const monthly = Number(goalDraft.monthly);
    const annualRate = Number(goalDraft.annualRate);
    if (!goalDraft.name.trim() || ![target, saved, monthly, annualRate].every(Number.isFinite) || target <= 0 || saved < 0 || monthly < 0 || annualRate < 0 || annualRate > 100) {
      setGoalMessage('Enter a name, a positive target, non-negative amounts, and a rate from 0 to 100.');
      return;
    }
    update((previous) => ({ ...previous, goals: [...previous.goals, { id: `${Date.now()}`, name: goalDraft.name.trim(), target, saved, monthly, annualRate }] }));
    setGoalDraft({ name: '', target: '', saved: '0', monthly: '', annualRate: '10' });
    setGoalMessage('Goal saved on this device.');
  }

  async function testServer() {
    const candidate = url.trim().replace(/\/+$/, '');
    if (!candidate) {
      setApiBase('');
      update((previous) => ({ ...previous, apiUrl: '' }));
      setServerStatus('Server removed. The app works fully offline.');
      return;
    }
    // Release builds block cleartext traffic, so plain HTTP is only usable in development.
    if (!/^https:\/\/[^\s/]+/i.test(candidate) && !(__DEV__ && /^http:\/\/[^\s/]+/i.test(candidate))) {
      setServerStatus('Enter an https:// address.');
      return;
    }
    const previousBase = state.apiUrl;
    setServerStatus('Checking…');
    setApiBase(candidate);
    if (await checkServer()) {
      update((previous) => ({ ...previous, apiUrl: candidate }));
      setUrl(candidate);
      setServerStatus('Server reachable and saved.');
    } else {
      setApiBase(previousBase);
      setServerStatus('Server not reachable, so it was not saved. The app works fully offline without it.');
    }
  }

  function confirmReset() {
    Alert.alert('Erase all local data?', 'This deletes lesson progress, quiz scores, paper trades, journal entries, and goals on this device.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Erase', style: 'destructive', onPress: () => { reset(); setApiBase(defaultState().apiUrl); setUrl(defaultState().apiUrl); } },
    ]);
  }

  const tabs: Array<[Section, string]> = [['progress', 'Progress'], ['journal', 'Journal'], ['goals', 'Goals'], ['glossary', 'Glossary'], ['settings', 'Settings']];

  return (
    <Page title="Me" eyebrow="PROGRESS · JOURNAL · GOALS">
      <View style={styles.segmentRow}>
        {tabs.map(([key, label]) => (
          <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: section === key }} onPress={() => setSection(key)} style={[styles.choice, section === key && styles.selectedChoice]}>
            <Text style={[styles.choiceText, section === key && styles.selectedChoiceText]}>{label}</Text>
          </Pressable>
        ))}
      </View>

      {section === 'progress' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.label}>LEARNING</Text>
            <Text style={styles.value}>{done} / {lessons.length} lessons</Text>
            <Text style={styles.body}>{streak}-day streak · {state.activityDays.length} active days</Text>
            <Text style={styles.footnote}>Quiz accuracy {quizTotal ? Math.round((quizCorrect / quizTotal) * 100) : 0}% across {quizEntries.length} quizzes.</Text>
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Milestones</Text>
            {[
              [done >= 1, 'First lesson completed'],
              [done >= 10, 'Ten lessons completed'],
              [done === lessons.length, 'Full curriculum completed'],
              [state.paper.trades.length >= 1, 'First paper trade'],
              [state.paper.trades.length >= 10, 'Ten paper trades'],
              [state.journal.length >= 3, 'Journaled three trades'],
              [streak >= 7, 'Seven-day streak'],
            ].map(([achieved, label]) => (
              <Text key={String(label)} style={[styles.body, !achieved && { opacity: 0.45 }]}>{achieved ? '✓' : '○'} {label as string}</Text>
            ))}
          </View>
        </>
      ) : null}

      {section === 'journal' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Journal statistics</Text>
            <Text style={styles.body}>{state.journal.length} entries · {closed.length} closed · win rate {closed.length ? Math.round((wins / closed.length) * 100) : 0}% · average {averageR}R</Text>
            <Text style={styles.footnote}>R is profit or loss measured in units of your initial risk (entry minus stop). A trade that makes twice its risk is +2R.</Text>
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>New entry</Text>
            <View style={styles.segmentRow}>
              {(['long', 'short'] as const).map((item) => (
                <Pressable key={item} accessibilityRole="button" onPress={() => setDraft({ ...draft, side: item })} style={[styles.choice, draft.side === item && styles.selectedChoice]}>
                  <Text style={[styles.choiceText, draft.side === item && styles.selectedChoiceText]}>{item}</Text>
                </Pressable>
              ))}
            </View>
            <Field label="Symbol" value={draft.symbol} onChange={(symbol) => setDraft({ ...draft, symbol })} />
            <Field numeric label="Entry (₹)" value={draft.entry} onChange={(entry) => setDraft({ ...draft, entry })} />
            <Field numeric label="Stop-loss (₹)" value={draft.stop} onChange={(stop) => setDraft({ ...draft, stop })} />
            <Field numeric label="Target (₹)" value={draft.target} onChange={(target) => setDraft({ ...draft, target })} />
            <Field numeric label="Exit (₹), leave blank if still open" value={draft.exit} onChange={(exit) => setDraft({ ...draft, exit })} />
            <Field label="Setup (why this trade?)" value={draft.setup} onChange={(setup) => setDraft({ ...draft, setup })} multiline />
            <Field label="Emotion at entry" value={draft.emotion} onChange={(emotion) => setDraft({ ...draft, emotion })} />
            <Field label="Lesson" value={draft.lesson} onChange={(lesson) => setDraft({ ...draft, lesson })} multiline />
            <Pressable accessibilityRole="button" onPress={saveEntry} style={styles.button}><Text style={styles.buttonText}>Save entry</Text></Pressable>
            {journalMessage ? <Text accessibilityLiveRegion="polite" style={styles.footnote}>{journalMessage}</Text> : null}
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Entries</Text>
            {state.journal.length ? state.journal.slice(0, 30).map((item) => {
              const r = rMultiple(item);
              return (
                <View key={item.id} style={styles.lessonBlock}>
                  <Text style={styles.rowTitle}>{item.symbol} · {item.side} · {r === null ? 'open' : `${r > 0 ? '+' : ''}${r}R`}</Text>
                  <Text style={styles.footnote}>{item.createdAt.slice(0, 10)} · entry {rupees(item.entry)} · stop {rupees(item.stop)} · target {rupees(item.target)}{item.exit !== null ? ` · exit ${rupees(item.exit)}` : ''}</Text>
                  {item.setup ? <Text style={styles.body}>Setup: {item.setup}</Text> : null}
                  {item.emotion ? <Text style={styles.footnote}>Emotion: {item.emotion}</Text> : null}
                  {item.lesson ? <Text style={styles.body}>Lesson: {item.lesson}</Text> : null}
                  <Pressable accessibilityRole="button" onPress={() => update((previous) => ({ ...previous, journal: previous.journal.filter((entry) => entry.id !== item.id) }))} style={styles.choice}><Text style={styles.choiceText}>Delete</Text></Pressable>
                </View>
              );
            }) : <Text style={styles.footnote}>No entries yet. Journal your paper trades to see which setups and habits actually work.</Text>}
          </View>
        </>
      ) : null}

      {section === 'goals' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>New goal</Text>
            <Field label="Goal name" value={goalDraft.name} onChange={(name) => setGoalDraft({ ...goalDraft, name })} />
            <Field numeric label="Target amount (₹)" value={goalDraft.target} onChange={(target) => setGoalDraft({ ...goalDraft, target })} />
            <Field numeric label="Already saved (₹)" value={goalDraft.saved} onChange={(saved) => setGoalDraft({ ...goalDraft, saved })} />
            <Field numeric label="Monthly contribution (₹)" value={goalDraft.monthly} onChange={(monthly) => setGoalDraft({ ...goalDraft, monthly })} />
            <Field numeric label="Assumed annual return (%)" value={goalDraft.annualRate} onChange={(annualRate) => setGoalDraft({ ...goalDraft, annualRate })} />
            <Pressable accessibilityRole="button" onPress={saveGoal} style={styles.button}><Text style={styles.buttonText}>Save goal</Text></Pressable>
            {goalMessage ? <Text accessibilityLiveRegion="polite" style={styles.footnote}>{goalMessage}</Text> : null}
          </View>
          {state.goals.map((goal) => {
            const months = monthsToGoal(goal);
            return (
              <View key={goal.id} style={styles.panel}>
                <Text style={styles.sectionTitle}>{goal.name}</Text>
                <Text style={styles.body}>{rupees(goal.saved)} of {rupees(goal.target)} · {rupees(goal.monthly)}/month at {goal.annualRate}%</Text>
                <Text style={styles.footnote}>{months === null ? 'Not reachable within 100 years at these inputs.' : `Estimated ${Math.floor(months / 12)} years ${months % 12} months, assuming the return holds. Real returns vary and can be negative.`}</Text>
                <Pressable accessibilityRole="button" onPress={() => update((previous) => ({ ...previous, goals: previous.goals.filter((item) => item.id !== goal.id) }))} style={styles.choice}><Text style={styles.choiceText}>Delete goal</Text></Pressable>
              </View>
            );
          })}
        </>
      ) : null}

      {section === 'glossary' ? (
        <View style={styles.panel}>
          <TextInput accessibilityLabel="Search glossary" placeholder="Search terms" value={query} onChangeText={setQuery} style={styles.input} />
          {terms.map((item) => (
            <View key={item.term} style={styles.progressRow}>
              <View style={styles.flexText}>
                <Text style={styles.rowTitle}>{item.term}</Text>
                <Text style={styles.footnote}>{item.meaning}</Text>
              </View>
            </View>
          ))}
          {terms.length === 0 ? <Text style={styles.footnote}>No matching terms.</Text> : null}
        </View>
      ) : null}

      {section === 'settings' ? (
        <>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Optional server</Text>
            <Text style={styles.footnote}>Everything above works offline. If you run the Rbuta API, add its address to use daily research, cited library search, and server accounts.</Text>
            <Field label="API address, for example https://api.example.com (leave empty to disconnect)" value={url} onChange={setUrl} />
            <Pressable accessibilityRole="button" onPress={testServer} style={styles.button}><Text style={styles.buttonText}>Save and test</Text></Pressable>
            {serverStatus ? <Text accessibilityLiveRegion="polite" style={styles.footnote}>{serverStatus}</Text> : null}
            <Link href="/server/research" asChild><Pressable accessibilityRole="button" style={styles.choice}><Text style={styles.choiceText}>Daily research</Text></Pressable></Link>
            <Link href="/server/build" asChild><Pressable accessibilityRole="button" style={styles.choice}><Text style={styles.choiceText}>Server calculators and challenges</Text></Pressable></Link>
            <Link href="/server/understand" asChild><Pressable accessibilityRole="button" style={styles.choice}><Text style={styles.choiceText}>Account and cited lessons</Text></Pressable></Link>
            <Link href="/admin-library" asChild><Pressable accessibilityRole="button" style={styles.choice}><Text style={styles.choiceText}>Library admin</Text></Pressable></Link>
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Data on this device</Text>
            <Text style={styles.footnote}>Lesson progress, paper trades, journal, and goals are stored only on this phone. Uninstalling the app removes them.</Text>
            <Pressable accessibilityRole="button" onPress={confirmReset} style={styles.dangerButton}><Text style={styles.buttonText}>Erase all local data</Text></Pressable>
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>About</Text>
            <Text style={styles.footnote}>Rbuta is a personal learning app. It is educational only, is not investment advice, and is not SEBI-registered. All prices are generated by a simulator; no real market data, brokerage, or real-money trading is involved. Regulatory charges and tax rules change; verify current figures independently.</Text>
          </View>
        </>
      ) : null}
    </Page>
  );
}
