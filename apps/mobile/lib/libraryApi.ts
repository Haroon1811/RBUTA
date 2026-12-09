import { File } from 'expo-file-system';

import { apiBase } from './api';

export type SourceKind = 'book' | 'article' | 'transcript';
export type TrustLevel = 'curated' | 'official' | 'educational' | 'news' | 'unreviewed';

export type LibrarySource = {
  id: string;
  source_type: SourceKind;
  title: string;
  author: string | null;
  source_url: string | null;
  filename: string | null;
  language: string;
  license_name: string | null;
  rights_confirmed: number;
  trust_level: TrustLevel;
  mode: 'live' | 'sample' | 'unavailable';
  status: string;
  as_of: string;
};

export type IngestionJob = {
  id: string;
  source_id: string;
  title: string;
  status: 'queued' | 'processing' | 'completed' | 'failed';
  attempts: number;
  error: string | null;
};

export type ConnectorStatus = {
  name: string;
  port: string;
  source_type: SourceKind;
  mode: 'live' | 'sample' | 'unavailable';
  status: string;
  source_count: number;
  as_of: string | null;
};

export type ChunkPreview = {
  ordinal: number;
  page: number | null;
  preview: string;
  title: string;
  source: string;
  license: string;
  trust_level: TrustLevel;
  as_of: string;
  mode: string;
  untrusted_text: true;
};

export type LibrarySearchResult = {
  answer: string;
  confidence: 'low' | 'medium';
  sources: Array<Record<string, string | number | boolean | null>>;
  as_of: string | null;
  mode: 'live' | 'sample' | 'unavailable';
};

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: {
      'X-Library-Admin-Token': token,
      ...(init?.headers ?? {}),
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return body as T;
}

export async function fetchLibraryAdminStatus(token: string) {
  return request<{ connectors: ConnectorStatus[] }>('/v1/library/admin/status', token);
}

export async function fetchLibrarySources(token: string) {
  return request<{ sources: LibrarySource[] }>('/v1/library/sources', token);
}

export async function fetchIngestionJobs(token: string) {
  return request<{ jobs: IngestionJob[] }>('/v1/library/jobs', token);
}

export async function submitManualSource(
  token: string,
  payload: {
    source_type: SourceKind;
    title: string;
    content?: string;
    source_url?: string;
    author?: string;
    language: string;
    license_name?: string;
    rights_confirmed: boolean;
    trust_level: TrustLevel;
  },
) {
  return request<LibrarySource>('/v1/library/manual', token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function uploadManualFile(
  token: string,
  file: { name: string; uri: string },
  payload: {
    source_type: SourceKind;
    title: string;
    language: string;
    license_name: string;
    rights_confirmed: boolean;
    trust_level: TrustLevel;
  },
) {
  const base64 = await new File(file.uri).base64();
  return request<LibrarySource>('/v1/library/manual/file', token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, filename: file.name, data_base64: base64 }),
  });
}

export async function processIngestionQueue(token: string) {
  return request<{ jobs: IngestionJob[]; processed: number }>('/v1/library/jobs/process', token, {
    method: 'POST',
  });
}

export async function fetchChunkPreview(token: string, sourceId: string) {
  return request<{ chunks: ChunkPreview[] }>(`/v1/library/sources/${encodeURIComponent(sourceId)}/chunks`, token);
}

export async function retryIngestionJob(token: string, jobId: string) {
  return request<{ status: string }>(`/v1/library/jobs/${encodeURIComponent(jobId)}/retry`, token, {
    method: 'POST',
  });
}

export async function searchLibrary(token: string, query: string) {
  return request<LibrarySearchResult>(`/v1/library/search?q=${encodeURIComponent(query)}`, token);
}