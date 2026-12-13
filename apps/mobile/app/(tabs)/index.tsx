import { Link, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import { fetchOfficialCurriculumUpdates } from '../../lib/api';
import { allLessons, CURRICULUM, CURRICULUM_LEVELS, LEVEL_DESCRIPTIONS, VIDEO_LESSONS_BY_LEVEL } from '../../lib/curriculum';
import { currentStreak, useStore } from '../../lib/store';

export default function LearnScreen() {
  const { state, setCurriculumUpdates } = useStore();
  const [updatesStatus, setUpdatesStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [videoError, setVideoError] = useState<string | null>(null);
  const lessons = allLessons();
  const done = lessons.filter((lesson) => state.completedLessons[lesson.id]).length;
  const next = lessons.find((lesson) => !state.completedLessons[lesson.id]);
  const streak = currentStreak(state.activityDays);

  useFocusEffect(useCallback(() => {
    let active = true;
    if (!state.apiUrl.trim()) {
      setUpdatesStatus('offline');
      setSourceError(null);
      return () => { active = false; };
    }

    fetchOfficialCurriculumUpdates()
      .then((feed) => {
        if (!active) return;
        setCurriculumUpdates(feed.updates, feed.synced_at, feed.sources);
        setUpdatesStatus('online');
        setSourceError(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setUpdatesStatus('offline');
        setSourceError(error instanceof Error ? error.message : 'Official source updates could not be refreshed.');
      });

    return () => { active = false; };
  }, [state.apiUrl, setCurriculumUpdates]));

  async function openCircular(url: string) {
    try {
      await Linking.openURL(url);
      setSourceError(null);
    } catch (error) {
      setSourceError(error instanceof Error ? `Could not open official source: ${error.message}` : 'Could not open official source.');
    }
  }

  async function openVideoSearch(channelHandle: string, searchTerms: string) {
    const query = encodeURIComponent(`${channelHandle} ${searchTerms}`);
    try {
      await Linking.openURL(`https://www.youtube.com/results?search_query=${query}`);
      setVideoError(null);
    } catch (error) {
      setVideoError(error instanceof Error ? `Could not open YouTube: ${error.message}` : 'Could not open YouTube.');
    }
  }

  return (
    <Page title="Learn" eyebrow="FINANCE · MARKETS · RISK · RESEARCH">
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

      {CURRICULUM_LEVELS.map((level, index) => {
        const modules = CURRICULUM.filter((module) => module.level === level);
        if (!modules.length) return null;
        const stageLessons = modules.flatMap((module) => module.lessons);
        const stageDone = stageLessons.filter((lesson) => state.completedLessons[lesson.id]).length;
        return (
          <View key={level}>
            <View style={styles.panel}>
              <Text style={styles.label}>STAGE {index + 1} · {stageDone}/{stageLessons.length} DONE</Text>
              <Text style={styles.sectionTitle}>{level}</Text>
              <Text style={styles.footnote}>{LEVEL_DESCRIPTIONS[level]}</Text>
            </View>
            {modules.map((module) => (
              <View key={module.id} style={styles.panel}>
                <Text style={styles.label}>{module.lessons.filter((lesson) => state.completedLessons[lesson.id]).length}/{module.lessons.length} DONE</Text>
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
            ))}
            <View style={styles.panel}>
              <Text style={styles.label}>CURATED · YOUTUBE</Text>
              <Text style={styles.sectionTitle}>Video lessons for {level}</Text>
              <Text style={styles.footnote}>Selected from established educational channels. Links open YouTube search results for the channel and topic; video availability and network access may vary.</Text>
              {VIDEO_LESSONS_BY_LEVEL[level].map((video) => (
                <Pressable
                  key={`${video.provider}-${video.title}`}
                  accessibilityRole="link"
                  onPress={() => { void openVideoSearch(video.channelHandle, video.searchTerms); }}
                  style={styles.citation}
                >
                  <Text style={styles.rowTitle}>{video.title}</Text>
                  <Text style={styles.footnote}>{video.provider} · Search YouTube ›</Text>
                  <Text style={styles.footnote}>{video.offlineNote}</Text>
                </Pressable>
              ))}
              <Text style={styles.footnote}>Recommendation titles and Rbuta-authored study notes are included in the app for offline use. YouTube videos are not downloaded or cached.</Text>
            </View>
          </View>
        );
      })}
      {videoError ? <Text accessibilityRole="alert" style={styles.message}>{videoError}</Text> : null}
      <View style={styles.panel}>
        <Text style={styles.label}>DYNAMIC · OFFICIAL SOURCES</Text>
        <Text style={styles.sectionTitle}>Circular study updates</Text>
        <Text style={styles.body}>New RBI and SEBI circulars and NISM education updates appear here after the server refreshes its approved official listings.</Text>
        <Text style={styles.footnote}>Only listing metadata and a fixed study prompt are cached. The official documents are not copied or interpreted.</Text>
        <Text style={styles.footnote}>For full cited lessons, use the online lesson finder; it searches the rights-cleared library.</Text>
        <Link href="/server/understand" asChild>
          <Pressable accessibilityRole="button" style={styles.choice}>
            <Text style={styles.choiceText}>Find cited online lessons</Text>
          </Pressable>
        </Link>
        <Text style={styles.footnote}>
          {updatesStatus === 'checking'
            ? 'Checking for updates…'
            : updatesStatus === 'online'
              ? `Connected · last source sync ${state.curriculumUpdatesSyncedAt ?? 'not yet reported'}`
              : state.curriculumUpdates.length
                ? 'Offline or server unavailable · showing saved update titles and study prompts.'
                : 'Offline or server unavailable · no saved source updates yet.'}
        </Text>
        {state.curriculumUpdateSources.filter((source) => source.error).map((source) => (
          <Text key={source.authority} accessibilityRole="alert" style={styles.message}>
            {source.authority} listing did not refresh; any saved items may be out of date.
          </Text>
        ))}
        {state.curriculumUpdates.map((item) => (
          <Pressable
            key={item.id}
            accessibilityRole="link"
            onPress={() => { void openCircular(item.source_url); }}
            style={styles.citation}
          >
            <Text style={styles.label}>{item.authority} · {item.published_at ?? 'Date not listed'}</Text>
            <Text style={styles.rowTitle}>{item.title}</Text>
            <Text style={styles.footnote}>Study the original: identify who it applies to, its effective date, required actions, and any earlier rules it changes.</Text>
            <Text style={styles.footnote}>Open official source ›</Text>
          </Pressable>
        ))}
        {!state.curriculumUpdates.length ? (
          <Text style={styles.footnote}>Your bundled lessons remain available offline. Source updates are metadata and study prompts; original circular documents are opened from the regulator and are not copied into the app.</Text>
        ) : null}
        {sourceError ? <Text accessibilityRole="alert" style={styles.message}>{sourceError}</Text> : null}
      </View>
      <Text style={styles.footnote}>This Rbuta-authored, master’s-inspired self-study curriculum works offline; it is not an accredited degree or institutional syllabus. Regulatory rates and rules change; confirm current figures with SEBI, the exchanges, or your broker before relying on them.</Text>
    </Page>
  );
}
