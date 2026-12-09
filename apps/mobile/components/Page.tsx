import type { PropsWithChildren } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { theme } from '../lib/theme';

export function Page({ title, eyebrow, children }: PropsWithChildren<{ title: string; eyebrow: string }>) {
  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <View style={styles.topline}><Text style={styles.brand}>RBUTA</Text><Text style={styles.tag}>LEARN BY DOING</Text></View>
      <Text style={styles.eyebrow}>{eyebrow}</Text>
      <Text accessibilityRole="header" style={styles.title}>{title}</Text>
      {children}
      <Text style={styles.disclaimer}>Educational only · Not investment advice · Simulated trading, no real money</Text>
    </ScrollView>
  );
}

export const styles = StyleSheet.create({
  scroll: { flex: 1, backgroundColor: theme.paper },
  content: { paddingHorizontal: 22, paddingTop: 24, paddingBottom: 28, gap: 18, maxWidth: 720, width: '100%', alignSelf: 'center' },
  topline: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', borderBottomWidth: 1, borderColor: theme.line, paddingBottom: 14 },
  brand: { color: theme.ink, fontSize: 13, fontWeight: '900', letterSpacing: 1.5 },
  tag: { color: theme.muted, fontSize: 10, fontWeight: '700', letterSpacing: 1 },
  eyebrow: { color: theme.green, fontSize: 11, fontWeight: '800', letterSpacing: 1 },
  title: { color: theme.ink, fontSize: 34, lineHeight: 40, fontFamily: 'Georgia', fontWeight: '700' },
  panel: { backgroundColor: theme.white, borderWidth: 1, borderColor: theme.line, padding: 18, gap: 10 },
  label: { color: theme.muted, fontSize: 12, fontWeight: '700' },
  value: { color: theme.ink, fontSize: 28, fontWeight: '800' },
  body: { color: theme.ink, fontSize: 15, lineHeight: 22 },
  footnote: { color: theme.muted, fontSize: 12, lineHeight: 18 },
  disclaimer: { color: theme.muted, fontSize: 11, lineHeight: 16, borderTopWidth: 1, borderColor: theme.line, paddingTop: 14 },
  input: { borderWidth: 1, borderColor: theme.line, padding: 12, color: theme.ink, fontSize: 16, backgroundColor: theme.white },
  button: { backgroundColor: theme.ink, paddingVertical: 13, alignItems: 'center' },
  buttonText: { color: theme.white, fontWeight: '700' },
  sectionHeading: { alignItems: 'center', flexDirection: 'row', justifyContent: 'space-between', gap: 12 },
  sectionTitle: { color: theme.ink, fontSize: 18, fontWeight: '800' },
  statusGrid: { borderColor: theme.line, borderTopWidth: 1 },
  statusRow: { alignItems: 'center', borderBottomColor: theme.line, borderBottomWidth: 1, flexDirection: 'row', gap: 12, paddingVertical: 12 },
  flexText: { flex: 1, gap: 3 },
  rowTitle: { color: theme.ink, fontSize: 14, fontWeight: '700' },
  segmentRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  switchRow: { alignItems: 'center', flexDirection: 'row', gap: 12, justifyContent: 'space-between' },
  actionColumn: { alignItems: 'flex-end', gap: 8 },
  previewChunk: { borderTopColor: theme.line, borderTopWidth: 1, gap: 8, paddingTop: 12 },
  compactButton: { minWidth: 84, paddingHorizontal: 10, paddingVertical: 9 },
  disabledButton: { opacity: 0.45 },
  choice: { borderColor: theme.line, borderWidth: 1, paddingHorizontal: 10, paddingVertical: 8 },
  selectedChoice: { backgroundColor: theme.ink, borderColor: theme.ink },
  choiceText: { color: theme.ink, fontSize: 12, fontWeight: '600' },
  selectedChoiceText: { color: theme.white },
  modeLabel: { backgroundColor: '#e5eee8', borderColor: '#b7cfc0', borderWidth: 1, minWidth: 76, paddingHorizontal: 8, paddingVertical: 5 },
  sampleMode: { backgroundColor: '#fff2d6', borderColor: '#e5c779' },
  unavailableMode: { backgroundColor: '#fbe9e5', borderColor: '#dfada2' },
  modeText: { color: theme.ink, fontSize: 10, fontWeight: '800', textAlign: 'center' },
  multiline: { minHeight: 112 },
  message: { color: theme.coral, fontSize: 14, lineHeight: 20 },
  researchPassage: { borderLeftColor: theme.green, borderLeftWidth: 3, gap: 6, paddingLeft: 12, paddingVertical: 6 },
  noticeBox: { borderColor: theme.line, borderWidth: 1, gap: 9, padding: 12 },
  lessonBlock: { borderTopColor: theme.line, borderTopWidth: 1, gap: 12, paddingTop: 14 },
  citation: { borderLeftColor: theme.green, borderLeftWidth: 3, gap: 4, paddingLeft: 10, paddingVertical: 4 },
  progressRow: { alignItems: 'center', borderBottomColor: theme.line, borderBottomWidth: 1, flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 10 },
  exportText: { backgroundColor: theme.paper, color: theme.ink, fontFamily: 'monospace', fontSize: 11, lineHeight: 16, padding: 10 },
  dangerButton: { backgroundColor: theme.coral, paddingVertical: 13, alignItems: 'center' },
});