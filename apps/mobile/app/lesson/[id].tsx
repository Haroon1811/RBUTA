import { Link, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { allLessons, findLesson } from '../../lib/curriculum';
import { useStore } from '../../lib/store';

export default function LessonRoute() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <LessonView key={String(id)} id={String(id)} />;
}

function LessonView({ id }: { id: string }) {
  const { state, update } = useStore();
  const lesson = findLesson(id);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [submitted, setSubmitted] = useState(false);
  const [sourceError, setSourceError] = useState<string | null>(null);

  async function openSource(url: string) {
    try {
      await Linking.openURL(url);
      setSourceError(null);
    } catch (error) {
      setSourceError(error instanceof Error ? `Could not open source: ${error.message}` : 'Could not open source.');
    }
  }

  if (!lesson) {
    return <Page title="Lesson" eyebrow="NOT FOUND"><Text style={styles.body}>This lesson does not exist.</Text></Page>;
  }

  const lessons = allLessons();
  const index = lessons.findIndex((item) => item.id === lesson.id);
  const following = lessons[index + 1];
  const correct = lesson.quiz.filter((question, i) => answers[i] === question.answer).length;
  const complete = Boolean(state.completedLessons[lesson.id]);
  const allAnswered = lesson.quiz.every((_, i) => answers[i] !== undefined);

  function submit() {
    setSubmitted(true);
    update((previous) => ({
      ...previous,
      quizResults: { ...previous.quizResults, [lesson!.id]: { correct, total: lesson!.quiz.length, at: new Date().toISOString() } },
      completedLessons: correct >= Math.ceil(lesson!.quiz.length / 2)
        ? { ...previous.completedLessons, [lesson!.id]: previous.completedLessons[lesson!.id] ?? new Date().toISOString() }
        : previous.completedLessons,
    }));
  }

  return (
    <Page title={lesson.title} eyebrow={`${lesson.moduleTitle.toUpperCase()} · ${lesson.minutes} MIN`}>
      <Stack.Screen options={{ title: lesson.moduleTitle }} />
      <View style={styles.panel}>
        {lesson.body.map((paragraph, i) => <Text key={i} style={styles.body}>{paragraph}</Text>)}
      </View>
      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Key points</Text>
        {lesson.keyPoints.map((point) => <Text key={point} style={styles.body}>• {point}</Text>)}
      </View>
      {lesson.practice ? (
        <View style={[styles.panel, styles.researchPassage]}>
          <Text style={styles.label}>TRY IT</Text>
          <Text style={styles.body}>{lesson.practice}</Text>
        </View>
      ) : null}
      {lesson.sources?.length ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>Sources & further reading</Text>
          <Text style={styles.footnote}>Summaries are written by Rbuta. Open the original source for its full context; linked books are not hosted in this app.</Text>
          {lesson.sources.map((source) => (
            <Pressable
              key={source.url}
              accessibilityRole="link"
              onPress={() => { void openSource(source.url); }}
              style={styles.citation}
            >
              {source.kind === 'book' ? <Text style={styles.label}>HISTORICAL BOOK · CHECK LOCAL COPYRIGHT STATUS</Text> : null}
              <Text style={styles.rowTitle}>{source.title}</Text>
              <Text style={styles.footnote}>{source.publisher}</Text>
              <Text style={styles.footnote}>{source.note}</Text>
              <Text style={styles.footnote}>{source.url}</Text>
            </Pressable>
          ))}
          {sourceError ? <Text accessibilityRole="alert" style={styles.message}>{sourceError}</Text> : null}
        </View>
      ) : null}

      <View style={styles.panel}>
        <Text style={styles.sectionTitle}>Check your understanding</Text>
        {lesson.quiz.map((question, qi) => (
          <View key={question.question} style={styles.lessonBlock}>
            <Text style={styles.rowTitle}>{qi + 1}. {question.question}</Text>
            {question.options.map((option, oi) => {
              const selected = answers[qi] === oi;
              const right = submitted && oi === question.answer;
              const wrong = submitted && selected && oi !== question.answer;
              return (
                <Pressable
                  key={option}
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  disabled={submitted}
                  onPress={() => setAnswers((previous) => ({ ...previous, [qi]: oi }))}
                  style={[styles.choice, selected && styles.selectedChoice, right && { borderColor: '#176b52', borderWidth: 2 }, wrong && { borderColor: '#b44838', borderWidth: 2 }]}
                >
                  <Text style={[styles.choiceText, selected && styles.selectedChoiceText]}>{option}</Text>
                </Pressable>
              );
            })}
            {submitted ? <Text style={styles.footnote}>{answers[qi] === question.answer ? 'Correct. ' : 'Not quite. '}{question.explanation}</Text> : null}
          </View>
        ))}
        {!submitted ? (
          <Pressable accessibilityRole="button" disabled={!allAnswered} onPress={submit} style={[styles.button, !allAnswered && styles.disabledButton]}>
            <Text style={styles.buttonText}>Submit answers</Text>
          </Pressable>
        ) : (
          <View style={styles.lessonBlock}>
            <Text style={styles.value}>{correct} / {lesson.quiz.length}</Text>
            <Text style={styles.body}>{complete ? 'Lesson marked complete.' : 'Review the explanations and retry to complete this lesson.'}</Text>
            <Pressable accessibilityRole="button" onPress={() => { setAnswers({}); setSubmitted(false); }} style={styles.choice}><Text style={styles.choiceText}>Retry quiz</Text></Pressable>
          </View>
        )}
        {!submitted && complete ? <Text style={styles.footnote}>Completed earlier. You can retake the quiz to refresh your score.</Text> : null}
      </View>

      {following ? (
        <Link href={{ pathname: '/lesson/[id]', params: { id: following.id } }} replace asChild>
          <Pressable accessibilityRole="button" style={styles.button}><Text style={styles.buttonText}>Next: {following.title}</Text></Pressable>
        </Link>
      ) : null}
    </Page>
  );
}
