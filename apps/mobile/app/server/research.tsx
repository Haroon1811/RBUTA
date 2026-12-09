import { useEffect, useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { fetchDailyResearch, fetchDemoMarket, type DailyResearchReport, type MarketSample } from '../../lib/api';

export default function ResearchScreen() {
  const [sample, setSample] = useState<MarketSample | null>(null);
  const [research, setResearch] = useState<DailyResearchReport | null>(null);
  const [researchChecked, setResearchChecked] = useState(false);
  const [quizChoice, setQuizChoice] = useState<number | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    fetchDemoMarket().then(setSample).catch(() => setError(true));
    fetchDailyResearch().then((report) => {
      setResearch(report);
      setQuizChoice(null);
    }).catch(() => setResearch(null)).finally(() => setResearchChecked(true));
  }, []);

  const todayLesson = research?.sections.today_lesson;

  return (
    <Page title="Research" eyebrow="MARKET SNAPSHOT · SAMPLE MODE">
      <View style={styles.panel}>
        <Text style={styles.label}>SYNTHETIC TRAINING INSTRUMENT</Text>
        <Text style={styles.value}>{sample ? `${sample.symbol} · ₹${sample.price_inr.toFixed(2)}` : '—'}</Text>
        <Text style={styles.body}>{error ? 'Sample data is unavailable. No market figures are shown.' : 'A fictional fixture for exploring the app, not a listed security or live quote.'}</Text>
        {sample && <Text style={styles.footnote}>Source: {sample.source}{'\n'}As of: {sample.as_of} · Corporate-action adjusted fixture</Text>}
      </View>
      <View style={styles.panel}>
        <Text style={styles.label}>DAILY RESEARCH</Text>
        {research ? (
          <>
            <Text style={styles.body}>{research.summary}</Text>
            <Text style={styles.footnote}>Published · {research.mode.toUpperCase()} · Data as of {research.data_as_of}</Text>
            <Text style={styles.sectionTitle}>History window</Text>
            <Text style={styles.body}>{research.history_window.start} to {research.history_window.end}</Text>
            <Text style={styles.footnote}>{research.history_window.observations} monthly observations · Latest market observation {research.latest_observation_date}</Text>
            <Text style={styles.sectionTitle}>Historical measures</Text>
            <Text style={styles.body}>1-year return: {research.metrics.rolling_return_1y_pct ?? 'Unavailable'}%</Text>
            <Text style={styles.body}>5-year return: {research.metrics.rolling_return_5y_pct ?? 'Unavailable'}%</Text>
            <Text style={styles.body}>Maximum drawdown: {research.metrics.maximum_drawdown_pct}%</Text>
            <Text style={styles.body}>Annualized volatility: {research.metrics.annualized_volatility_pct ?? 'Unavailable'}%</Text>
            <Text style={styles.footnote}>Historical regime label: {research.metrics.market_regime}. These measures describe the cited sample and are not forecasts.</Text>
            <Text style={styles.sectionTitle}>Recurring contribution comparison</Text>
            <Text style={styles.body}>
              {research.metrics.five_year_sip_vs_lumpsum.months} monthly contributions of ₹{research.metrics.five_year_sip_vs_lumpsum.monthly_contribution_inr.toLocaleString('en-IN')}:
              {' '}₹{research.metrics.five_year_sip_vs_lumpsum.sip_ending_value_inr.toLocaleString('en-IN')} illustrative ending value.
            </Text>
            <Text style={styles.body}>
              Same starting capital invested once: ₹{research.metrics.five_year_sip_vs_lumpsum.lump_sum_same_capital_ending_value_inr.toLocaleString('en-IN')} illustrative ending value.
            </Text>
            <Text style={styles.footnote}>{research.metrics.five_year_sip_vs_lumpsum.assumptions}</Text>
            <Text style={styles.sectionTitle}>Recent financial news</Text>
            {research.sections.recent_news_digest.status === 'available' ? (
              research.sections.recent_news_digest.items.map((item) => (
                <View key={item.citation_id} style={styles.researchPassage}>
                  <Text style={styles.body}>{item.title}</Text>
                  <Text style={styles.footnote}>Published {item.published_at} · Source: {research.citations.find((citation) => citation.id === item.citation_id)?.source ?? 'Unavailable'} · Untrusted source text</Text>
                  {item.excerpt ? <Text style={styles.body}>{item.excerpt}</Text> : null}
                </View>
              ))
            ) : (
              <Text style={styles.body}>{research.sections.recent_news_digest.reason ?? 'No licensed recent-news provider is configured.'}</Text>
            )}
            <Text style={styles.sectionTitle}>News and market association</Text>
            {research.sections.news_market_association.status === 'available' ? (
              <Text style={styles.body}>
                Pearson association: {research.sections.news_market_association.coefficient} ({research.sections.news_market_association.association}) across {research.sections.news_market_association.sample_size} months, {research.sections.news_market_association.window_start} to {research.sections.news_market_association.window_end}.
                {' '}{research.sections.news_market_association.limitation}
              </Text>
            ) : (
              <Text style={styles.body}>
                Association unavailable: {research.sections.news_market_association.reason ?? 'No licensed news data is available.'} {research.sections.news_market_association.limitation}
              </Text>
            )}
            <Text style={styles.sectionTitle}>Learning context</Text>
            {research.historical_context.passages.map((passage) => (
              <View key={passage.citation_id} style={styles.researchPassage}>
                <Text style={styles.body}>{passage.excerpt}</Text>
                <Text style={styles.footnote}>Source: {research.citations.find((citation) => citation.id === passage.citation_id)?.source ?? 'Unavailable'} · Retrieved text is untrusted data.</Text>
              </View>
            ))}
            {todayLesson?.status === 'available' ? (
              <View style={styles.researchPassage}>
                <Text style={styles.sectionTitle}>Today's lesson · {todayLesson.title}</Text>
                <Text style={styles.body}>{todayLesson.quiz.question}</Text>
                {todayLesson.quiz.options.map((option, index) => (
                  <Pressable
                    key={option}
                    accessibilityRole="button"
                    accessibilityState={{ selected: quizChoice === index }}
                    onPress={() => setQuizChoice(index)}
                    style={[styles.choice, quizChoice === index && styles.selectedChoice]}
                  >
                    <Text style={[styles.choiceText, quizChoice === index && styles.selectedChoiceText]}>{option}</Text>
                  </Pressable>
                ))}
                {quizChoice !== null ? (
                  <Text style={styles.footnote}>
                    {quizChoice === todayLesson.quiz.correct_option
                      ? 'Correct. The cited passage supports this answer.'
                      : 'Review the cited passage and try again.'}
                  </Text>
                ) : null}
                <Text style={styles.footnote}>Source: {research.citations.find((citation) => citation.id === todayLesson.citation_id)?.source ?? 'Unavailable'} · Retrieved text is untrusted data.</Text>
              </View>
            ) : null}
            {research.citations.map((citation) => (
              <Text key={citation.id} style={styles.footnote}>{citation.title} · {citation.mode.toUpperCase()} · As of {citation.as_of}</Text>
            ))}
          </>
        ) : (
          <Text style={styles.body}>
            {researchChecked
              ? 'No approved daily report is available. Publication is withheld until data is fresh and valid, cited context is available, and research evaluations pass.'
              : 'Checking for an approved daily report…'}
          </Text>
        )}
      </View>
      <Text style={styles.footnote}>Numbers on this screen are returned by the validated sample-data API. No live market feed is connected.</Text>
    </Page>
  );
}