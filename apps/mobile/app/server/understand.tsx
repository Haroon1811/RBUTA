import { useEffect, useState } from 'react';
import { Alert, Pressable, Switch, Text, TextInput, View } from 'react-native';

import { Page, styles } from '../../components/Page';
import {
  acceptPrivacyNotice,
  deleteLearnerAccount,
  exportLearnerData,
  fetchLearningPathway,
  fetchLearningProgress,
  fetchPrivacyNotice,
  loginLearner,
  logoutLearner,
  registerLearner,
  updateLearningProgress,
  type LearningPathway,
  type LearningProgress,
  type PrivacyNotice,
} from '../../lib/api';
import { useSession } from '../../lib/session';

export default function UnderstandScreen() {
  const [notice, setNotice] = useState<PrivacyNotice | null>(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [deletePassword, setDeletePassword] = useState('');
  const [acceptedNotice, setAcceptedNotice] = useState(false);
  const [registerMode, setRegisterMode] = useState(true);
  const [newsOnly, setNewsOnly] = useState(false);
  const { session, setSession } = useSession();
  const [topic, setTopic] = useState('');
  const [pathway, setPathway] = useState<LearningPathway | null>(null);
  const [pathwayNewsOnly, setPathwayNewsOnly] = useState(false);
  const [progress, setProgress] = useState<LearningProgress[]>([]);
  const [exportText, setExportText] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchPrivacyNotice().then(setNotice).catch(() => setMessage('Privacy notice is unavailable.'));
  }, []);

  async function authenticate() {
    if (!notice) return;
    setBusy(true);
    setMessage('');
    try {
      const result = registerMode
        ? await registerLearner(email, password, notice.version)
        : await loginLearner(email, password);
      setSession(result);
      setPassword('');
      setProgress(await fetchLearningProgress(result.access_token));
      setMessage('Signed in.');
    } catch {
      setMessage(registerMode ? 'Could not create the account.' : 'Could not sign in.');
    } finally {
      setBusy(false);
    }
  }

  async function acceptCurrentNotice() {
    if (!session || !notice || !acceptedNotice) return;
    setBusy(true);
    setMessage('');
    try {
      const account = await acceptPrivacyNotice(session.access_token, notice.version);
      setSession({ ...session, account });
      setAcceptedNotice(false);
      setMessage('Privacy notice accepted.');
    } catch {
      setMessage('The privacy notice could not be accepted.');
    } finally {
      setBusy(false);
    }
  }

  async function loadPathway() {
    if (!session || topic.trim().length < 2) return;
    setBusy(true);
    setMessage('');
    try {
      const result = await fetchLearningPathway(session.access_token, topic.trim(), newsOnly);
      setPathway(result);
      setPathwayNewsOnly(newsOnly);
    } catch {
      setMessage('The lesson could not be loaded.');
    } finally {
      setBusy(false);
    }
  }

  async function saveProgress(status: LearningProgress['status']) {
    if (!session || !pathway || pathway.lesson.sources.length === 0) return;
    setBusy(true);
    try {
      await updateLearningProgress(session.access_token, pathway.topic, status);
      setProgress(await fetchLearningProgress(session.access_token));
      setPathway(await fetchLearningPathway(session.access_token, pathway.topic, pathwayNewsOnly));
      setMessage(status === 'completed' ? 'Lesson marked complete.' : 'Progress saved.');
    } catch {
      setMessage('Progress could not be saved without a cited lesson.');
    } finally {
      setBusy(false);
    }
  }

  async function showExport() {
    if (!session) return;
    setBusy(true);
    try {
      const accountData = await exportLearnerData(session.access_token);
      setExportText(JSON.stringify(accountData, null, 2));
      setMessage('Account export is ready below.');
    } catch {
      setMessage('Account export is unavailable.');
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    if (!session) return;
    setBusy(true);
    try {
      await logoutLearner(session.access_token);
    } catch {
      setMessage('The session could not be revoked.');
    }
    setSession(null);
    setPathway(null);
    setProgress([]);
    setExportText('');
    setBusy(false);
  }

  function confirmAccountDeletion() {
    if (!session || !deletePassword) return;
    Alert.alert(
      'Delete account?',
      'This permanently removes the account, sessions, and learning progress.',
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Delete', style: 'destructive', onPress: () => void performAccountDeletion() },
      ],
    );
  }

  async function performAccountDeletion() {
    if (!session || !deletePassword) return;
    setBusy(true);
    try {
      await deleteLearnerAccount(session.access_token, deletePassword);
      setSession(null);
      setPathway(null);
      setProgress([]);
      setExportText('');
      setDeletePassword('');
      setMessage('Account and sessions deleted.');
    } catch {
      setMessage('Account deletion failed. Check the password and try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title="Understand" eyebrow="SOURCE-LED LEARNING">
      {!session ? (
        <View style={styles.panel}>
          <View style={styles.segmentRow}>
            <Pressable onPress={() => setRegisterMode(true)} style={[styles.choice, registerMode && styles.selectedChoice]}>
              <Text style={[styles.choiceText, registerMode && styles.selectedChoiceText]}>Create account</Text>
            </Pressable>
            <Pressable onPress={() => setRegisterMode(false)} style={[styles.choice, !registerMode && styles.selectedChoice]}>
              <Text style={[styles.choiceText, !registerMode && styles.selectedChoiceText]}>Sign in</Text>
            </Pressable>
          </View>
          <TextInput autoCapitalize="none" autoComplete="email" keyboardType="email-address" placeholder="Email" value={email} onChangeText={setEmail} style={styles.input} />
          <TextInput autoComplete={registerMode ? 'new-password' : 'current-password'} placeholder="Password" secureTextEntry value={password} onChangeText={setPassword} style={styles.input} />
          {registerMode && notice ? (
            <View style={styles.noticeBox}>
              <Text style={styles.body}>Privacy notice {notice.version}</Text>
              <Text style={styles.footnote}>{notice.data_collected.join(' · ')}</Text>
              <Text style={styles.footnote}>{notice.retention} {notice.account_deletion}</Text>
              <Text style={styles.footnote}>{notice.shared_library}</Text>
              <Text style={styles.footnote}>{notice.limitations}</Text>
              <View style={styles.switchRow}>
                <Text style={styles.label}>I accept this notice</Text>
                <Switch value={acceptedNotice} onValueChange={setAcceptedNotice} />
              </View>
            </View>
          ) : null}
          <Pressable
            accessibilityRole="button"
            disabled={busy || (registerMode && !acceptedNotice)}
            onPress={authenticate}
            style={[styles.button, (busy || (registerMode && !acceptedNotice)) && styles.disabledButton]}
          >
            <Text style={styles.buttonText}>{busy ? 'Please wait' : registerMode ? 'Create account' : 'Sign in'}</Text>
          </Pressable>
          <Text style={styles.footnote}>The access token is kept in memory on this device and is not saved across app restarts.</Text>
        </View>
      ) : session.account.privacy_notice_version !== notice?.version ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>Updated privacy notice</Text>
          {notice ? (
            <>
              <Text style={styles.body}>Privacy notice {notice.version}</Text>
              <Text style={styles.footnote}>{notice.data_collected.join(' · ')}</Text>
              <Text style={styles.footnote}>{notice.retention} {notice.account_deletion}</Text>
              <Text style={styles.footnote}>{notice.shared_library}</Text>
              <Text style={styles.footnote}>{notice.limitations}</Text>
              <View style={styles.switchRow}>
                <Text style={styles.label}>I accept this notice</Text>
                <Switch value={acceptedNotice} onValueChange={setAcceptedNotice} />
              </View>
              <Pressable
                accessibilityRole="button"
                disabled={busy || !acceptedNotice}
                onPress={acceptCurrentNotice}
                style={[styles.button, (busy || !acceptedNotice) && styles.disabledButton]}
              >
                <Text style={styles.buttonText}>{busy ? 'Please wait' : 'Accept notice'}</Text>
              </Pressable>
            </>
          ) : (
            <Text style={styles.footnote}>The current privacy notice is unavailable.</Text>
          )}
          <Pressable accessibilityRole="button" onPress={signOut} style={styles.choice}>
            <Text style={styles.choiceText}>Sign out</Text>
          </Pressable>
        </View>
      ) : (
        <>
          <View style={styles.panel}>
            <Text style={styles.label}>{session.account.email}</Text>
            <Text style={styles.sectionTitle}>Find a cited lesson</Text>
            <TextInput placeholder="Topic, for example market risk" value={topic} onChangeText={setTopic} style={styles.input} />
            <View style={styles.segmentRow}>
              <Text style={styles.body}>Search historical news articles only</Text>
              <Switch
                accessibilityLabel="Search historical news articles only"
                value={newsOnly}
                onValueChange={setNewsOnly}
              />
            </View>
            <Text style={styles.footnote}>
              Searches only rights-cleared articles added to the library and marked as news. No live news provider is connected.
            </Text>
            <Pressable accessibilityRole="button" disabled={busy || topic.trim().length < 2} onPress={loadPathway} style={[styles.button, (busy || topic.trim().length < 2) && styles.disabledButton]}>
              <Text style={styles.buttonText}>{newsOnly ? 'Search historical news' : 'Find lesson'}</Text>
            </Pressable>
            {pathway ? (
              <View style={styles.lessonBlock}>
                <Text style={styles.body}>{pathway.lesson.answer}</Text>
                {pathway.lesson.sources.map((source, index) => (
                  <View key={`${source.source}-${index}`} style={styles.citation}>
                    <Text style={styles.rowTitle}>{source.title}</Text>
                    <Text selectable style={styles.footnote}>{source.source}{source.page ? ` · page ${source.page}` : ''} · ${source.as_of} · ${source.mode}</Text>
                  </View>
                ))}
                <Text style={styles.footnote}>Confidence: {pathway.lesson.confidence} · {pathway.generation}</Text>
                <View style={styles.segmentRow}>
                  <Pressable accessibilityRole="button" disabled={busy || pathway.lesson.sources.length === 0} onPress={() => saveProgress('started')} style={[styles.choice, pathway.lesson.sources.length === 0 && styles.disabledButton]}>
                    <Text style={styles.choiceText}>Mark started</Text>
                  </Pressable>
                  <Pressable accessibilityRole="button" disabled={busy || pathway.lesson.sources.length === 0} onPress={() => saveProgress('completed')} style={[styles.choice, pathway.lesson.sources.length === 0 && styles.disabledButton]}>
                    <Text style={styles.choiceText}>Mark complete</Text>
                  </Pressable>
                </View>
              </View>
            ) : null}
          </View>
          <View style={styles.panel}>
            <Text style={styles.sectionTitle}>Learning progress</Text>
            {progress.length ? progress.map((item) => (
              <View key={item.topic} style={styles.progressRow}>
                <Text style={styles.body}>{item.topic}</Text>
                <Text style={styles.modeText}>{item.status}</Text>
              </View>
            )) : <Text style={styles.footnote}>No topics tracked yet.</Text>}
            <Pressable accessibilityRole="button" onPress={showExport} style={styles.choice}>
              <Text style={styles.choiceText}>Export account data</Text>
            </Pressable>
            {exportText ? <Text selectable style={styles.exportText}>{exportText}</Text> : null}
            <Pressable accessibilityRole="button" onPress={signOut} style={styles.choice}>
              <Text style={styles.choiceText}>Sign out</Text>
            </Pressable>
            <TextInput placeholder="Password to confirm deletion" secureTextEntry value={deletePassword} onChangeText={setDeletePassword} style={styles.input} />
            <Pressable accessibilityRole="button" disabled={busy || !deletePassword} onPress={confirmAccountDeletion} style={[styles.dangerButton, (busy || !deletePassword) && styles.disabledButton]}>
              <Text style={styles.buttonText}>Delete account</Text>
            </Pressable>
          </View>
        </>
      )}
      {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
    </Page>
  );
}