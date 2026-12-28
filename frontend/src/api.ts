import { authentication } from '@apache-superset/core';

export interface Model {
  model_id: string;
  name: string;
}

export interface SourceTable {
  id: number;
  table: string;
  database_id: number;
  catalog: string | null;
  schema: string | null;
  scope: string;
}

export interface ModelTableSummary {
  name: string;
  column_count: number;
  columns: string[];
  primary_key: string[];
  measures: string[];
  calculated_columns: string[];
  row_count?: number;
}

export interface ModelRelationshipSummary {
  from_table: string;
  from_columns: string[];
  to_table: string;
  to_columns: string[];
  cardinality?: string;
}

export interface ModelSummary {
  model_id: string;
  name: string;
  status: string;
  updated_at?: string | null;
  tables: ModelTableSummary[];
  relationships: ModelRelationshipSummary[];
  review_url: string;
}

export interface Target {
  id: number;
  label: string;
  database_id: number;
  catalog: string | null;
  schema: string | null;
  sql: string;
  related_sql?: string[];
}

export interface Result {
  targets?: Target[];
  dashboard_spec?: { charts: { title: string }[]; dashboards: { title: string }[] };
  related_results?: { interpretation?: string; assumptions?: string[] }[];
  visualization_task?: string;
  model_id: string;
  status: 'ready' | 'needs_clarification';
  interpretation?: string;
  assumptions?: string[];
  questions?: string[];
}

export interface QueryLog {
  timestamp: string;
  message: string;
  severity: 'INFO' | 'WARNING' | 'ERROR';
}

type Job<T> = { logs?: QueryLog[] } & (
  | { status: 'running' | 'accepted' | 'pending' | 'queued' | 'started' }
  | { status: 'failed'; error?: string }
  | { status: 'completed'; result: T });

let unloading = false;
if (typeof window !== 'undefined') {
  window.addEventListener('beforeunload', () => {
    unloading = true;
  });
}

export function isAbortOrUnload(cause: unknown, signal: AbortSignal): boolean {
  return unloading || signal.aborted || (cause instanceof DOMException && cause.name === 'AbortError');
}

export async function request<T>(path: string, signal: AbortSignal, payload?: object): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (payload) {
    const token = await authentication.getCSRFToken();
    if (!token) throw new Error('Refresh Superset to renew your session.');
    headers['X-CSRFToken'] = token;
    headers['Content-Type'] = 'application/json';
  }
  let response: Response;
  try {
    response = await fetch('/extensions/byte-genie/superset-genie/' + path, {
      method: payload ? 'POST' : 'GET',
      body: payload ? JSON.stringify(payload) : undefined,
      headers,
      signal,
      credentials: 'same-origin',
      cache: 'no-store',
    });
  } catch (cause) {
    if (unloading) throw new DOMException('Page unloading', 'AbortError');
    throw cause;
  }
  if (response.status === 401 || response.redirected) throw new Error('Sign in to Superset again.');
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(typeof data?.message === 'string' ? data.message : 'Could not reach ByteGenie.');
  }
  return data;
}

export async function listModels(signal: AbortSignal) {
  const { models } = await request<{ models: Model[] }>('models', signal);
  if (!Array.isArray(models)) throw new Error('No model catalog returned.');
  return models;
}

export async function getModelSummary(modelId: string, signal: AbortSignal) {
  return request<ModelSummary>('models/' + encodeURIComponent(modelId), signal);
}

export async function listSources(signal: AbortSignal) {
  const { sources } = await request<{ sources: SourceTable[] }>('sources', signal);
  if (!Array.isArray(sources)) throw new Error('No Superset datasets returned.');
  return sources;
}

export async function buildModel(
  name: string,
  datasetIds: number[],
  rules: string,
  signal: AbortSignal,
) {
  const job = await request<{ status: string; task_id: string }>('build', signal, {
    name,
    dataset_ids: datasetIds,
    ...(rules ? { rules } : {}),
  });
  if (job.status !== 'accepted' || !/^[a-zA-Z0-9]{1,128}$/.test(job.task_id || '')) {
    throw new Error('No valid build task ID returned.');
  }
  return job.task_id;
}

export async function readBuild(id: string, signal: AbortSignal) {
  const job = await request<Job<ModelSummary>>('builds/' + encodeURIComponent(id), signal);
  const logs = job.logs;
  if (job.status === 'failed') return { logs, error: job.error || 'Semantic model build failed.' };
  if (job.status !== 'completed') return { logs, running: true };
  if (!job.result?.model_id) {
    return { logs, error: 'Semantic model discovery did not return a model.' };
  }
  return { logs, result: job.result };
}

export async function plan(model: string, question: string, allow: boolean, signal: AbortSignal, guidance: string) {
  const job = await request<{ status: string; task_id: string }>('plan', signal, {
    model_id: model, question, allow_assumptions: allow,
    ...(guidance ? { presentation_guidance: guidance } : {}),
  });
  if (job.status !== 'accepted' || !/^[a-zA-Z0-9]{1,128}$/.test(job.task_id || '')) {
    throw new Error('No valid task ID returned. Check the task before submitting again.');
  }
  return job.task_id;
}

export async function readPlan(id: string, model: string, signal: AbortSignal) {
  const job = await request<Job<Result>>('plans/' + encodeURIComponent(id), signal);
  const logs = job.logs;
  if (job.status === 'failed') return { logs, error: job.error || 'Analysis failed.' };
  if (job.status !== 'completed') return { logs, running: true };
  if (!job.result || job.result.model_id !== model) {
    throw new Error('Unexpected analysis result for this model.');
  }
  if (job.result.status !== 'needs_clarification' &&
      (job.result.status !== 'ready' || !job.result.targets?.length)) {
    return { logs, error: 'No matching SQL Lab dataset was returned.' };
  }
  if (job.result.dashboard_spec) job.result.visualization_task = id;
  return { logs, result: job.result };
}
