import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  buildModel,
  isAbortOrUnload,
  listSources,
  ModelSummary,
  QueryLog,
  readBuild,
  SourceTable,
} from './api';
import { ModelSummaryCard } from './ModelSummary';
import { QueryProgress, Report } from './QueryProgress';

type BuildPhase = 'ready' | 'sending' | 'waiting';

export function ModelBuilder({
  initialTask = '',
  initialStartedAt = null,
  onTaskChange,
  onBack,
  onUseModel,
}: {
  initialTask?: string;
  initialStartedAt?: number | null;
  onTaskChange: (task: string, startedAt: number | null) => void;
  onBack: () => void;
  onUseModel: (modelId: string) => void;
}) {
  const [sources, setSources] = useState<SourceTable[]>([]);
  const [loadingSources, setLoadingSources] = useState(true);
  const [scope, setScope] = useState('');
  const [filter, setFilter] = useState('');
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [name, setName] = useState('');
  const [rules, setRules] = useState('');
  const [task, setTask] = useState(initialTask);
  const [phase, setPhase] = useState<BuildPhase>(() => (initialTask ? 'waiting' : 'ready'));
  const [startedAt, setStartedAt] = useState<number | null>(() =>
    initialTask ? (initialStartedAt ?? Date.now()) : null,
  );
  const [elapsed, setElapsed] = useState(() =>
    initialStartedAt ? Math.max(0, Math.floor((Date.now() - initialStartedAt) / 1000)) : 0,
  );
  const [logs, setLogs] = useState<QueryLog[]>([]);
  const [created, setCreated] = useState<ModelSummary | null>(null);
  const [error, setError] = useState('');

  const report = useCallback<Report>((message, severity = 'INFO') => {
    const entry: QueryLog = { message, severity, timestamp: new Date().toISOString() };
    setLogs(prev => [...prev.slice(-399), entry]);
  }, []);

  const scopes = useMemo(() => Array.from(new Set(sources.map(s => s.scope))), [sources]);
  const scopeTables = useMemo(
    () => sources.filter(s => s.scope === scope),
    [sources, scope],
  );
  const visibleTables = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return q ? scopeTables.filter(s => s.table.toLowerCase().includes(q)) : scopeTables;
  }, [scopeTables, filter]);

  const busy = loadingSources || phase !== 'ready';

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoadingSources(true);
    listSources(signal)
      .then(items => {
        if (signal.aborted) return;
        setSources(items);
        const firstScope = items[0]?.scope || '';
        setScope(prev => (items.some(i => i.scope === prev) ? prev : firstScope));
        setLoadingSources(false);
      })
      .catch(cause => {
        if (isAbortOrUnload(cause, signal)) return;
        setError(cause instanceof Error ? cause.message : 'Could not load Superset datasets.');
        setLoadingSources(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if ((phase !== 'sending' && phase !== 'waiting') || startedAt == null) return;
    const update = () => setElapsed(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [phase, startedAt]);

  useEffect(() => {
    if (phase !== 'waiting' || !task) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    let transientFailures = 0;

    async function pollBuild() {
      try {
        const response = await readBuild(task, signal);
        if (signal.aborted) return;
        transientFailures = 0;
        if (response.logs?.length) setLogs(response.logs);
        if (response.running) {
          timer = window.setTimeout(pollBuild, 2500);
          return;
        }
        if (response.error) {
          report('Semantic model build failed.', 'ERROR');
          setError(response.error);
        } else if (response.result) {
          report('Semantic model ready.');
          setCreated(response.result);
        }
        setPhase('ready');
        setTask('');
        setStartedAt(null);
        onTaskChange('', null);
      } catch (cause) {
        if (isAbortOrUnload(cause, signal)) return;
        if (transientFailures < 4) {
          transientFailures += 1;
          timer = window.setTimeout(pollBuild, 2500);
          return;
        }
        report('Could not read build progress.', 'ERROR');
        setError(cause instanceof Error ? cause.message : 'Could not load build status.');
        setPhase('ready');
        setTask('');
        setStartedAt(null);
        onTaskChange('', null);
      }
    }
    void pollBuild();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [phase, task, report, onTaskChange]);

  function toggleTable(id: number) {
    setCreated(null);
    setError('');
    setSelectedIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]));
  }

  function changeScope(nextScope: string) {
    setScope(nextScope);
    setSelectedIds([]);
    setFilter('');
    setCreated(null);
    setError('');
  }

  function selectAllVisible() {
    setCreated(null);
    setError('');
    setSelectedIds(prev => {
      const merged = new Set(prev);
      visibleTables.slice(0, 50).forEach(t => merged.add(t.id));
      return Array.from(merged).slice(0, 50);
    });
  }

  async function runBuild() {
    if (busy || !name.trim() || !selectedIds.length) return;
    setLogs([]);
    setCreated(null);
    setError('');
    const now = Date.now();
    setStartedAt(now);
    setElapsed(0);
    report(`Exporting ${selectedIds.length} Superset table(s) and starting discovery.`);
    setPhase('sending');
    try {
      const id = await buildModel(name.trim(), selectedIds, rules.trim(), new AbortController().signal);
      report('Discovering schema, keys, and relationships in ByteGenie.');
      setTask(id);
      setPhase('waiting');
      onTaskChange(id, now);
    } catch (cause) {
      report('Semantic model submission failed.', 'ERROR');
      setError(cause instanceof Error ? cause.message : 'Could not start semantic model discovery.');
      setPhase('ready');
      setStartedAt(null);
      onTaskChange('', null);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    void runBuild();
  }

  function handleShortcut(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault();
      void runBuild();
    }
  }

  return (
    <section className="model-builder" aria-label="Build semantic model">
      <div className="builder-bar">
        <h3>Build semantic model</h3>
        <button type="button" disabled={phase === 'sending'} onClick={onBack}>
          ← Back to query
        </button>
      </div>
      <form onSubmit={submit}>
        <label htmlFor="bg-source-scope">Superset connection</label>
        <select
          id="bg-source-scope"
          value={scope}
          disabled={busy || scopes.length <= 1}
          onChange={e => changeScope(e.target.value)}
        >
          {!scopes.length && (
            <option value="">
              {loadingSources ? 'Loading Superset datasets…' : 'No eligible Superset datasets'}
            </option>
          )}
          {scopes.map(s => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>

        <div className="field-row">
          <span className="group-label" id="bg-tables-label">
            Superset tables <small>({selectedIds.length} selected)</small>
          </span>
          <div className="inline-actions">
            <button
              type="button"
              disabled={busy || !visibleTables.length}
              onClick={selectAllVisible}
            >
              Select all
            </button>
            <button
              type="button"
              disabled={busy || !selectedIds.length}
              onClick={() => { setSelectedIds([]); setError(''); }}
            >
              Clear
            </button>
          </div>
        </div>
        {scopeTables.length > 5 && (
          <input
            id="bg-table-filter"
            aria-label="Filter tables"
            type="text"
            disabled={busy}
            value={filter}
            onChange={e => setFilter(e.target.value)}
            placeholder="Filter tables…"
          />
        )}
        <div className="table-picker" role="group" aria-labelledby="bg-tables-label">
          {visibleTables.length === 0 && (
            <p className="empty-hint">
              {loadingSources ? 'Loading tables…' : 'No matching physical Superset datasets.'}
            </p>
          )}
          {visibleTables.map(item => (
            <label key={item.id} className="check">
              <input
                type="checkbox"
                disabled={busy}
                checked={selectedIds.includes(item.id)}
                onChange={() => toggleTable(item.id)}
              />
              <span>{item.table}</span>
            </label>
          ))}
        </div>

        <label htmlFor="bg-build-name">Model name</label>
        <input
          id="bg-build-name"
          type="text"
          maxLength={128}
          disabled={busy}
          value={name}
          onChange={e => { setCreated(null); setError(''); setName(e.target.value); }}
          placeholder="e.g. Customer Operations"
        />

        <label htmlFor="bg-build-rules">
          Business rules <small>(optional)</small>
        </label>
        <textarea
          id="bg-build-rules"
          rows={3}
          maxLength={16384}
          disabled={busy}
          aria-keyshortcuts="Control+Enter Meta+Enter"
          value={rules}
          onChange={e => { setCreated(null); setError(''); setRules(e.target.value); }}
          onKeyDown={handleShortcut}
          placeholder="Define custom metrics, active record filters, or join preferences."
        />

        {phase !== 'waiting' && (
          <button
            className="primary"
            title="Build semantic model (Ctrl/Cmd + Enter)"
            disabled={busy || !name.trim() || !selectedIds.length}
          >
            {phase === 'sending' ? `Uploading tables… (${elapsed}s)` : 'Create semantic model'}
          </button>
        )}
      </form>

      <div role="status">
        {phase === 'sending' && <>Exporting and uploading Superset tables… ({elapsed}s)</>}
        {phase === 'waiting' && (
          <>
            Building semantic model… ({elapsed}s){' '}
            <button
              type="button"
              onClick={() => {
                setLogs([]);
                setError('');
                setTask('');
                setStartedAt(null);
                setPhase('ready');
                onTaskChange('', null);
              }}
            >
              Cancel
            </button>
          </>
        )}
      </div>

      {logs.length > 0 && (
        <QueryProgress
          logs={logs}
          title="Discovery Progress Logs"
          label="Discovery progress"
          eventsLabel="Discovery events"
          id="bg-build-log"
        />
      )}
      {error && <p role="alert">{error}</p>}

      {created && (
        <section className="results" aria-label="Created semantic model">
          <h3>Semantic model ready: {created.name}</h3>
          <ModelSummaryCard summary={created} />
          <button
            type="button"
            className="primary"
            onClick={() => onUseModel(created.model_id)}
          >
            Use this model
          </button>
        </section>
      )}
    </section>
  );
}
