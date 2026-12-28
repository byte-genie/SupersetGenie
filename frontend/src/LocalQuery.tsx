import React, { useEffect, useRef, useState } from 'react';
import { sqlLab } from '@apache-superset/core';
import type { Target } from './api';
import type { Report } from './QueryProgress';
import { Visualizations, Naming } from './Visualizations';
import { QueryText } from './SqlView';

function activeTab(id: string, target: Target) {
  const tab = sqlLab.getCurrentTab();
  if (!tab || tab.id !== id || tab.databaseId !== target.database_id ||
      (tab.catalog ?? null) !== target.catalog || (tab.schema ?? null) !== target.schema) {
    throw new Error('Select the generated SQL Lab tab and its original connection before running.');
  }
  return tab;
}

async function findReusableTab(target: Target) {
  for (const candidate of sqlLab.getTabs()) {
    if (candidate.databaseId === target.database_id &&
        (candidate.catalog ?? null) === target.catalog &&
        (candidate.schema ?? null) === target.schema) {
      try {
        const editor = await candidate.getEditor();
        if (editor.getValue() === target.sql) return candidate;
      } catch {
        // Ignore inaccessible editors and continue searching.
      }
    }
  }
  return undefined;
}

async function openTab(target: Target, title: string, reuseExisting = false) {
  if (reuseExisting) {
    const match = await findReusableTab(target);
    if (match) return match;
  }
  const existing = new Set(sqlLab.getTabs().map(tab => tab.id));
  const tab = await sqlLab.createTab({
    title, sql: target.sql, databaseId: target.database_id,
    catalog: target.catalog, schema: target.schema,
  });
  if (existing.has(tab.id) || sqlLab.getCurrentTab()?.id !== tab.id) {
    throw new Error('SQL Lab did not activate the new tab.');
  }
  // Superset 6.1 can inherit the previous tab's catalog or schema for null options.
  if (tab.catalog !== target.catalog) await sqlLab.setCatalog(target.catalog);
  if (sqlLab.getCurrentTab()?.id === tab.id && sqlLab.getCurrentTab()?.schema !== target.schema) {
    await sqlLab.setSchema(target.schema);
  }
  return activeTab(tab.id, target);
}

function EditorQuery({ target, title, report, visualTask, naming, restored }: {
  target: Target; title: string; report: Report; visualTask?: string; naming: Naming; restored?: boolean;
}) {
  const [visualRun, setVisualRun] = useState<string>();
  const opening = useRef<Promise<sqlLab.Tab>>();
  const [tab, setTab] = useState<sqlLab.Tab>();
  const [phase, setPhase] = useState<'opening' | 'ready' | 'running' | 'submitted' | 'failed'>('opening');
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    opening.current ??= openTab(target, title, restored);
    opening.current.then(created => {
      if (current) {
        if (!restored) report('Opened the query in SQL Lab.');
        setTab(created);
        setPhase('ready');
      }
    }).catch(() => {
      if (current) {
        report('Could not open the SQL Lab tab.', 'ERROR');
        setPhase('failed');
      }
    });
    return () => { current = false; };
  }, [target, title, report, restored]);

  useEffect(() => {
    if (!tab) return;
    const running = new Set<string>();
    function finish(query: sqlLab.QueryContext, message: string, severity: 'INFO' | 'WARNING' | 'ERROR') {
      if (!running.delete(query.clientId)) return false;
      if (severity !== 'INFO') setPhase('ready');
      report(message, severity);
      return true;
    }
    const subscriptions = [
      sqlLab.onDidQueryRun(query => {
        // Superset 6.1 scopes the subscription to the editor's immutable ID.
        // After autosave query.tab.id is the database tabViewId, while the
        // current editor keeps its original ID. Pair events by clientId.
        if (sqlLab.getCurrentTab()?.id !== tab.id || running.has(query.clientId)) return;
        running.add(query.clientId);
        report('Running query in SQL Lab.');
      }),
      sqlLab.onDidQuerySuccess(query => {
        if (!finish(query, 'Query completed in SQL Lab.', 'INFO') || !visualTask || visualRun) return;
        // Both Run buttons emit this event. SQL Lab can append its row limit.
        // The server checks the original SQL, user and connection before writing.
        const executed = query.executedSql?.trim();
        const sql = target.sql.trim();
        if (query.ctas || query.tab.databaseId !== target.database_id ||
            (query.tab.catalog ?? null) !== target.catalog || (query.tab.schema ?? null) !== target.schema ||
            (executed && executed !== sql && !(executed.startsWith(sql) &&
              /^\s+LIMIT\s+\d+;?$/i.test(executed.slice(sql.length))))) {
          report('Visualizations skipped. Run the full generated query on its original connection.', 'WARNING');
          return;
        }
        setVisualRun(previous => previous ?? query.clientId);
      }),
      sqlLab.onDidQueryStop(query => finish(query, 'Query stopped in SQL Lab.', 'WARNING')),
      sqlLab.onDidQueryFail(query => finish(query, 'Query failed. See SQL Lab for details.', 'ERROR')),
    ];
    return () => subscriptions.forEach(subscription => subscription.dispose());
  }, [tab, report, target, visualTask, visualRun]);

  async function run() {
    if (!tab || phase !== 'ready') return;
    setPhase('running');
    setError('');
    try {
      const selected = activeTab(tab.id, target);
      const editor = await selected.getEditor();
      await sqlLab.setActivePanel('Results');
      activeTab(tab.id, target);
      if (editor.getValue() !== target.sql) {
        throw new Error('The SQL changed. Review your edits and use Run in SQL Lab.');
      }
      // Pin the reviewed SQL even if text is selected in the editor.
      await sqlLab.executeQuery({ sql: target.sql });
      setPhase('submitted');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start the SQL Lab query.');
      setPhase('ready');
    }
  }

  if (phase === 'failed') return <>
    <p role="alert">Could not open the matching SQL Lab tab. Check the connection or copy the SQL.</p>
    <QueryText query={target.sql} />
  </>;
  if (phase === 'opening') return <p role="status">Opening SQL Lab…</p>;
  if (visualTask && visualRun) return <Visualizations task={visualTask} target={target}
    clientId={visualRun} report={report} naming={naming} />;
  if (phase === 'submitted') return <p role="status">Query submitted. See Results in SQL Lab.</p>;
  return <>
    <p>Review the query in the new SQL Lab tab. Results stay in Superset.</p>
    <button type="button" className="primary" disabled={phase === 'running' || !naming.valid} onClick={run}>
      {phase === 'running' ? 'Starting query…' : visualTask ? 'Visualize data' : 'Run in Superset'}
    </button>
    {error && <p role="alert">{error}</p>}
  </>;
}

export function LocalQuery({ targets, title, report, visualTask, dashboards, restored }: {
  dashboards?: { title: string }[];
  targets: Target[]; title: string; report: Report; visualTask?: string; restored?: boolean;
}) {
  const [names, setNames] = useState(() => dashboards?.map(board => board.title) ?? []);
  const [saving, setSaving] = useState(false);
  const valid = names.every(name => name.trim().length > 0 && name.length <= 255);
  const naming = { names, valid, setSaving };
  const [id, setId] = useState(targets.length === 1 ? String(targets[0].id) : '');
  const target = targets.find(item => String(item.id) === id);
  return <section className="sql" aria-label="Local execution">
    <label htmlFor="bg-target">Superset dataset</label>
    <select id="bg-target" disabled={saving} value={id} onChange={e => setId(e.target.value)}>
      {targets.length > 1 && <option value="">Choose a matching dataset</option>}
      {targets.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
    </select>
    {target?.related_sql?.map((sql, i) => <details key={i}>
      <summary>Related query {i + 1}</summary><QueryText query={sql} />
    </details>)}
    {names.map((name, i) => <label key={i}>
      Dashboard name{names.length > 1 ? ' ' + (i + 1) : ''}
      <input type="text" value={name} required maxLength={255} disabled={saving}
        onChange={event => {
          const value = event.target.value;
          setNames(previous => previous.map((item, j) => j === i ? value : item));
        }} />
    </label>)}
    {!valid && <p role="alert">Enter a name for each dashboard.</p>}
    {target && <EditorQuery naming={naming} key={target.id} title={title} target={target}
      report={report} visualTask={visualTask} restored={restored} />}
  </section>;
}
