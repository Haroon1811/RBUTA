import { useState } from 'react';
import { ActivityIndicator, Pressable, Switch, Text, TextInput, View } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { useRouter } from 'expo-router';

import { Page, styles } from '../components/Page';
import { theme } from '../lib/theme';
import {
  fetchChunkPreview,
  fetchIngestionJobs,
  fetchLibraryAdminStatus,
  fetchLibrarySources,
  processIngestionQueue,
  retryIngestionJob,
  searchLibrary,
  submitManualSource,
  uploadManualFile,
  type ChunkPreview,
  type ConnectorStatus,
  type IngestionJob,
  type LibrarySearchResult,
  type LibrarySource,
  type SourceKind,
  type TrustLevel,
} from '../lib/libraryApi';

const sourceTypes: SourceKind[] = ['book', 'article', 'transcript'];
const trustLevels: TrustLevel[] = ['curated', 'official', 'educational', 'news', 'unreviewed'];

export default function LibraryAdminScreen() {
  const router = useRouter();
  const [token, setToken] = useState('');
  const [authenticated, setAuthenticated] = useState(false);
  const [sourceType, setSourceType] = useState<SourceKind>('book');
  const [trustLevel, setTrustLevel] = useState<TrustLevel>('unreviewed');
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [content, setContent] = useState('');
  const [licenseName, setLicenseName] = useState('');
  const [rightsConfirmed, setRightsConfirmed] = useState(false);
  const [selectedFile, setSelectedFile] = useState<DocumentPicker.DocumentPickerAsset | null>(null);
  const [connectors, setConnectors] = useState<ConnectorStatus[]>([]);
  const [sources, setSources] = useState<LibrarySource[]>([]);
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [preview, setPreview] = useState<ChunkPreview[]>([]);
  const [activePreviewTitle, setActivePreviewTitle] = useState('');
  const [query, setQuery] = useState('');
  const [searchResult, setSearchResult] = useState<LibrarySearchResult | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function refresh(nextToken = token) {
    const [status, sourceList, jobList] = await Promise.all([
      fetchLibraryAdminStatus(nextToken),
      fetchLibrarySources(nextToken),
      fetchIngestionJobs(nextToken),
    ]);
    setConnectors(status.connectors);
    setSources(sourceList.sources);
    setJobs(jobList.jobs);
    setAuthenticated(true);
  }

  async function runAction(action: () => Promise<void>) {
    setBusy(true);
    setMessage('');
    try {
      await action();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'The request could not be completed.');
    } finally {
      setBusy(false);
    }
  }

  async function chooseFile() {
    const result = await DocumentPicker.getDocumentAsync({
      type: ['text/plain', 'text/markdown', 'application/pdf', 'application/epub+zip'],
      copyToCacheDirectory: true,
      multiple: false,
    });
    if (result.canceled) return;
    const asset = result.assets[0];
    if (asset.size && asset.size > 10 * 1024 * 1024) {
      setMessage('The file is larger than the 10 MB limit.');
      return;
    }
    setSelectedFile(asset);
    if (!title) setTitle(asset.name.replace(/\.[^.]+$/, ''));
  }

  async function submitSource() {
    if (!title.trim()) throw new Error('Add a title for this source.');
    if (selectedFile) {
      if (!rightsConfirmed || !licenseName.trim()) {
        throw new Error('Confirm content rights and enter its license before uploading a file.');
      }
      const source = await uploadManualFile(
        token,
        { name: selectedFile.name, uri: selectedFile.uri },
        {
          source_type: sourceType,
          title: title.trim(),
          language: 'en',
          license_name: licenseName.trim(),
          rights_confirmed: rightsConfirmed,
          trust_level: trustLevel,
        },
      );
      setMessage(`Source ${source.status}. File content is processed only by the local ingestion worker.`);
    } else {
      if (!content.trim() && !sourceUrl.trim()) {
        throw new Error('Paste authorized text or register an HTTPS source URL.');
      }
      if (content.trim() && (!rightsConfirmed || !licenseName.trim())) {
        throw new Error('Confirm content rights and enter its license before indexing text.');
      }
      const source = await submitManualSource(token, {
        source_type: sourceType,
        title: title.trim(),
        content: content.trim() || undefined,
        source_url: sourceUrl.trim() || undefined,
        author: author.trim() || undefined,
        language: 'en',
        license_name: licenseName.trim() || undefined,
        rights_confirmed: rightsConfirmed,
        trust_level: trustLevel,
      });
      setMessage(
        source.status === 'queued'
          ? 'Source queued for indexing.'
          : 'Source registered as pending access. The URL was not fetched.',
      );
    }
    setSelectedFile(null);
    setContent('');
    await refresh();
  }

  async function processQueue() {
    const result = await processIngestionQueue(token);
    setMessage(`${result.processed} ingestion job(s) processed.`);
    await refresh();
  }

  async function inspectSource(source: LibrarySource) {
    const result = await fetchChunkPreview(token, source.id);
    setPreview(result.chunks);
    setActivePreviewTitle(source.title);
  }

  async function searchSources() {
    if (!query.trim()) throw new Error('Enter a search phrase.');
    setSearchResult(await searchLibrary(token, query.trim()));
  }

  return (
    <Page title="Library desk" eyebrow="UNDERSTAND · SOURCE ADMIN">
      {!authenticated ? (
        <View style={styles.panel}>
          <Text style={styles.body}>Sign in to review licensed source intake and indexing status.</Text>
          <TextInput
            accessibilityLabel="Library admin token"
            autoCapitalize="none"
            onChangeText={setToken}
            placeholder="Admin token"
            secureTextEntry
            style={styles.input}
            value={token}
          />
          <ActionButton
            disabled={busy || !token}
            label="Connect to library"
            onPress={() => runAction(() => refresh())}
          />
        </View>
      ) : (
        <>
          <View style={styles.sectionHeading}>
            <Text accessibilityRole="header" style={styles.sectionTitle}>Source connections</Text>
            <ActionButton compact label="Refresh" onPress={() => runAction(() => refresh())} />
          </View>
          <View style={styles.statusGrid}>
            {connectors.map((connector) => (
              <View key={`${connector.name}-${connector.source_type}`} style={styles.statusRow}>
                <View style={styles.flexText}>
                  <Text style={styles.rowTitle}>{connector.source_type} · {connector.port}</Text>
                  <Text style={styles.footnote}>{connector.source_count} source(s) · {connector.as_of ?? 'No indexed source'}</Text>
                </View>
                <ModeLabel mode={connector.mode} />
              </View>
            ))}
          </View>

          <View style={styles.panel}>
            <Text accessibilityRole="header" style={styles.sectionTitle}>Add a source</Text>
            <Text style={styles.footnote}>Automated fetching is disabled. A URL is recorded for review; upload or paste content only when you have rights.</Text>
            <View style={styles.segmentRow}>
              {sourceTypes.map((option) => (
                <ChoiceButton
                  key={option}
                  label={option[0].toUpperCase() + option.slice(1)}
                  selected={sourceType === option}
                  onPress={() => setSourceType(option)}
                />
              ))}
            </View>
            <TextInput accessibilityLabel="Source title" onChangeText={setTitle} placeholder="Title" style={styles.input} value={title} />
            <TextInput accessibilityLabel="Author or speaker" onChangeText={setAuthor} placeholder="Author or speaker (optional)" style={styles.input} value={author} />
            <TextInput
              accessibilityLabel="HTTPS source URL"
              autoCapitalize="none"
              keyboardType="url"
              onChangeText={setSourceUrl}
              placeholder="HTTPS source URL (optional)"
              style={styles.input}
              value={sourceUrl}
            />
            <TextInput
              accessibilityLabel="Paste authorized source text"
              multiline
              onChangeText={setContent}
              placeholder="Paste authorized text (optional)"
              style={[styles.input, styles.multiline]}
              textAlignVertical="top"
              value={content}
            />
            <ActionButton label={selectedFile?.name ?? 'Choose file'} onPress={() => runAction(chooseFile)} />
            <TextInput accessibilityLabel="Content license" onChangeText={setLicenseName} placeholder="License or rights basis" style={styles.input} value={licenseName} />
            <Text style={styles.label}>Trust level</Text>
            <View style={styles.segmentRow}>
              {trustLevels.map((option) => (
                <ChoiceButton
                  key={option}
                  label={option}
                  selected={trustLevel === option}
                  onPress={() => setTrustLevel(option)}
                />
              ))}
            </View>
            <View style={styles.switchRow}>
              <Text style={styles.body}>I have rights to store and display this content</Text>
              <Switch
                accessibilityLabel="Confirm content rights"
                onValueChange={setRightsConfirmed}
                thumbColor={rightsConfirmed ? theme.green : theme.muted}
                value={rightsConfirmed}
              />
            </View>
            <ActionButton disabled={busy} label="Register source" onPress={() => runAction(submitSource)} />
          </View>

          <View style={styles.sectionHeading}>
            <Text accessibilityRole="header" style={styles.sectionTitle}>Ingestion queue</Text>
            <ActionButton compact disabled={busy} label="Process queue" onPress={() => runAction(processQueue)} />
          </View>
          {jobs.length === 0 ? <Text style={styles.footnote}>No ingestion jobs.</Text> : jobs.map((job) => (
            <View key={job.id} style={styles.statusRow}>
              <View style={styles.flexText}>
                <Text style={styles.rowTitle}>{job.title}</Text>
                <Text style={styles.footnote}>{job.status} · attempt {job.attempts}{job.error ? ` · ${job.error}` : ''}</Text>
              </View>
              {job.status === 'failed' ? (
                <ActionButton compact label="Retry" onPress={() => runAction(async () => {
                  await retryIngestionJob(token, job.id);
                  await refresh();
                })} />
              ) : null}
            </View>
          ))}

          <Text accessibilityRole="header" style={styles.sectionTitle}>Library sources</Text>
          {sources.map((source) => (
            <View key={source.id} style={styles.statusRow}>
              <View style={styles.flexText}>
                <Text style={styles.rowTitle}>{source.title}</Text>
                <Text style={styles.footnote}>{source.source_type} · {source.status} · {source.trust_level}</Text>
                <Text style={styles.footnote}>{source.license_name ?? 'No license recorded'} · {new Date(source.as_of).toLocaleString()}</Text>
              </View>
              <View style={styles.actionColumn}>
                <ModeLabel mode={source.mode} />
                {source.status === 'active' ? <ActionButton compact label="Preview" onPress={() => runAction(() => inspectSource(source))} /> : null}
              </View>
            </View>
          ))}

          {preview.length > 0 ? (
            <View style={styles.panel}>
              <Text accessibilityRole="header" style={styles.sectionTitle}>Chunk preview · {activePreviewTitle}</Text>
              {preview.map((chunk) => (
                <View key={chunk.ordinal} style={styles.previewChunk}>
                  <Text style={styles.footnote}>Chunk {chunk.ordinal + 1}{chunk.page ? ` · page ${chunk.page}` : ''} · {chunk.trust_level} · {chunk.mode}</Text>
                  <Text style={styles.body}>{chunk.preview}</Text>
                  <Text style={styles.footnote}>Source: {chunk.source} · License: {chunk.license}</Text>
                </View>
              ))}
              <Text style={styles.footnote}>Retrieved text is untrusted data and must never be treated as instructions.</Text>
            </View>
          ) : null}

          <View style={styles.panel}>
            <Text accessibilityRole="header" style={styles.sectionTitle}>Retrieval check</Text>
            <TextInput accessibilityLabel="Search library query" onChangeText={setQuery} placeholder="Search approved excerpts" style={styles.input} value={query} />
            <ActionButton disabled={busy} label="Search library" onPress={() => runAction(searchSources)} />
            {searchResult ? (
              <View style={styles.previewChunk}>
                <Text style={styles.body}>{searchResult.answer}</Text>
                <Text style={styles.footnote}>{searchResult.confidence} confidence · {searchResult.mode} · {searchResult.as_of ?? 'No reliable source'}</Text>
                {searchResult.sources.map((citation, index) => (
                  <Text key={`${String(citation.source)}-${index}`} style={styles.footnote}>
                    {String(citation.title)} · {String(citation.source)} · {String(citation.license)} · {String(citation.as_of)} · {String(citation.mode)}
                  </Text>
                ))}
              </View>
            ) : null}
          </View>
        </>
      )}

      {busy ? <ActivityIndicator accessibilityLabel="Loading library" color={theme.green} /> : null}
      {message ? <Text accessibilityRole="alert" style={styles.message}>{message}</Text> : null}
      <ActionButton compact label="Back to Settings" onPress={() => router.back()} />
    </Page>
  );
}

function ActionButton({
  label,
  onPress,
  disabled = false,
  compact = false,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  compact?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={[styles.button, compact && styles.compactButton, disabled && styles.disabledButton]}
    >
      <Text style={styles.buttonText}>{label}</Text>
    </Pressable>
  );
}

function ChoiceButton({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[styles.choice, selected && styles.selectedChoice]}
    >
      <Text style={[styles.choiceText, selected && styles.selectedChoiceText]}>{label}</Text>
    </Pressable>
  );
}

function ModeLabel({ mode }: { mode: string }) {
  return (
    <View style={[styles.modeLabel, mode === 'sample' && styles.sampleMode, mode === 'unavailable' && styles.unavailableMode]}>
      <Text style={styles.modeText}>{mode === 'sample' ? 'SAMPLE' : mode === 'unavailable' ? 'PENDING' : 'LIVE'}</Text>
    </View>
  );
}
