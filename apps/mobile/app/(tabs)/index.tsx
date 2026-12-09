import { Link } from 'expo-router';
import { Pressable, Text, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { allLessons, CURRICULUM } from '../../lib/curriculum';
import { currentStreak, useStore } from '../../lib/store';

export default function LearnScreen() {
  const { state } = useStore();
  const lessons = allLessons();
  const done = lessons.filter((lesson) => state.completedLessons[lesson.id]).length;
  const next = lessons.find((lesson) => !state.completedLessons[lesson.id]);
  const streak = currentStreak(state.activityDays);

  return (
    <Page title="Learn" eyebrow="MARKETS · TRADING · RISK">
      <View style={styles.panel}>
        <Text style={styles.label}>YOUR PROGRESS</Text>
        <Text style={styles.value}>{done} / {lessons.length} lessons</Text>
        <Text style={styles.footnote}>{streak ? `${streak}-day learning streak` : 'Complete a lesson or trade today to start a streak.'}</Text>
        {next ? (
          <Link href={{ pathname: '/lesson/[id]', params: { id: next.id } }} asChild>
            <Pressable accessibilityRole="button" style={styles.button}>
              <Text style={styles.buttonText}>{done ? 'Continue' : 'Start'}: {next.title}</Text>
            </Pressable>
          </Link>
        ) : <Text style={styles.body}>All lessons complete. Revisit any lesson, or practise in Trade and Charts.</Text>}
      </View>

      {CURRICULUM.map((module) => {
        const moduleDone = module.lessons.filter((lesson) => state.completedLessons[lesson.id]).length;
        return (
          <View key={module.id} style={styles.panel}>
            <Text style={styles.label}>{module.level.toUpperCase()} · {moduleDone}/{module.lessons.length} DONE</Text>
            <Text style={styles.sectionTitle}>{module.title}</Text>
            <Text style={styles.footnote}>{module.summary}</Text>
            {module.lessons.map((lesson) => {
              const complete = Boolean(state.completedLessons[lesson.id]);
              const quiz = state.quizResults[lesson.id];
              return (
                <Link key={lesson.id} href={{ pathname: '/lesson/[id]', params: { id: lesson.id } }} asChild>
                  <Pressable accessibilityRole="button" style={styles.progressRow}>
                    <View style={styles.flexText}>
                      <Text style={styles.rowTitle}>{complete ? '✓ ' : ''}{lesson.title}</Text>
                      <Text style={styles.footnote}>{lesson.minutes} min{quiz ? ` · quiz ${quiz.correct}/${quiz.total}` : ''}</Text>
                    </View>
                    <Text style={styles.footnote}>›</Text>
                  </Pressable>
                </Link>
              );
            })}
          </View>
        );
      })}
      <Text style={styles.footnote}>Curriculum is written for this app and works fully offline. Regulatory rates and rules change; confirm current figures with SEBI, the exchanges, or your broker before relying on them.</Text>
    </Page>
  );
}
