import React, { useCallback, useEffect, useRef, useState } from 'react';
import { isAbortOrUnload, listModels, Model, plan, QueryLog, readPlan, Result } from './api';
import logo from './ByteGenie_logo_lamp.png';
import { LocalQuery } from './LocalQuery';
import { ModelBuilder } from './ModelBuilder';
import { SelectedModelSummary } from './ModelSummary';
import { QueryProgress, Report } from './QueryProgress';
import { Results } from './Results';
import { Sidebar } from './styles';

type Phase = 'ready' | 'sending' | 'waiting';

interface StoredSession {
  model: string;
  question: string;
  instructions: string;
  allow: boolean;
  task: string;
  startedAt: number | null;
  building?: boolean;
  buildTask?: string;
  buildStartedAt?: number | null;
  logs: QueryLog[];
  result?: Result;
  error: string;
}

const STORAGE_KEY = 'bytegenie.superset_genie.session.v1';

function loadSession(): Partial<StoredSession> {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

export function Panel() {
  const initial = useRef(loadSession()).current;
  const [models, setModels] = useState<Model[]>([]);
  const [loadingModels, setLoadingModels] = useState(true);
  const [reloadCount, setReloadCount] = useState(0);
  const [model, setModel] = useState(() => typeof initial.model === 'string' ? initial.model : '');
  const [building, setBuilding] = useState(() => Boolean(initial.building || initial.buildTask));
  const [buildTask, setBuildTask] = useState(() => typeof initial.buildTask === 'string' ? initial.buildTask : '');
  const [buildStartedAt, setBuildStartedAt] = useState<number | null>(() =>
    typeof initial.buildStartedAt === 'number' ? initial.buildStartedAt : null,
  );
  const [question, setQuestion] = useState(() => typeof initial.question === 'string' ? initial.question : '');
  const [instructions, setInstructions] = useState(() => typeof initial.instructions === 'string' ? initial.instructions : '');
  const guidance = instructions.trim();
  const [allow, setAllow] = useState(() => typeof initial.allow === 'boolean' ? initial.allow : true);
  const [task, setTask] = useState(() => typeof initial.task === 'string' ? initial.task : '');
  const [phase, setPhase] = useState<Phase>(() => initial.task ? 'waiting' : 'ready');
  const [startedAt, setStartedAt] = useState<number | null>(() =>
    typeof initial.startedAt === 'number' ? initial.startedAt : (initial.task ? Date.now() : null),
  );
  const [elapsed, setElapsed] = useState(() =>
    typeof initial.startedAt === 'number' ? Math.max(0, Math.floor((Date.now() - initial.startedAt) / 1000)) : 0,
  );
  const [result, setResult] = useState<Result | undefined>(() => initial.result);
  const [restoredResult, setRestoredResult] = useState(() => Boolean(initial.result));
  const [error, setError] = useState(() => typeof initial.error === 'string' ? initial.error : '');
  const [logs, setLogs] = useState<QueryLog[]>(() => Array.isArray(initial.logs) ? initial.logs : []);

  const report = useCallback<Report>((message, severity = 'INFO') => {
    const entry: QueryLog = { message, severity, timestamp: new Date().toISOString() };
    setLogs(previous => [...previous.slice(-399), entry]);
  }, []);

  const handleBuildTaskChange = useCallback((nextTask: string, nextStartedAt: number | null) => {
    setBuildTask(nextTask);
    setBuildStartedAt(nextStartedAt);
  }, []);

  const busy = loadingModels || phase !== 'ready';

  useEffect(() => {
    try {
      const snapshot: StoredSession = {
        model, question, instructions, allow, task,
        startedAt: phase === 'waiting' ? startedAt : null,
        building,
        buildTask,
        buildStartedAt,
        logs: logs.slice(-400),
        result,
        error,
      };
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
    } catch {
      // Ignore storage quota or privacy-mode failures.
    }
  }, [model, question, instructions, allow, task, phase, startedAt, building, buildTask, buildStartedAt, logs, result, error]);

  useEffect(() => {
    if ((phase !== 'sending' && phase !== 'waiting') || startedAt == null) return;
    const update = () => setElapsed(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [phase, startedAt]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoadingModels(true);
    listModels(signal)
      .then(options => {
        if (signal.aborted) return;
        setModels(options);
        setModel(prev => options.some(item => item.model_id === prev) ? prev : options[0]?.model_id || '');
        setLoadingModels(false);
      })
      .catch(cause => {
        if (isAbortOrUnload(cause, signal)) return;
        setError(cause instanceof Error ? cause.message : 'Could not load data.');
        setLoadingModels(false);
      });
    return () => controller.abort();
  }, [reloadCount]);

  // Submission is only triggered by the form. Retrying a read never repeats a POST.
  useEffect(() => {
    if (phase !== 'waiting' || !task || !model) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    let transientFailures = 0;

    async function pollPlan() {
      try {
        const response = await readPlan(task, model, signal);
        if (signal.aborted) return;
        transientFailures = 0;
        // Each poll returns the full bounded history, including on failure.
        if (response.logs?.length) setLogs(response.logs);
        if (response.running) {
          timer = window.setTimeout(pollPlan, 2500);
          return;
        }
        if (response.error) {
          report('Analysis failed. See the message below.', 'ERROR');
          setError(response.error);
        } else {
          report(response.result?.status === 'needs_clarification'
            ? 'Clarification needed.' : 'SQL ready for review.');
          setRestoredResult(false);
          setResult(response.result);
        }
        setPhase('ready');
        setTask('');
        setStartedAt(null);
      } catch (cause) {
        if (isAbortOrUnload(cause, signal)) return;
        const message = cause instanceof Error ? cause.message : '';
        if (!message.includes('Unexpected analysis result') && transientFailures < 4) {
          transientFailures += 1;
          timer = window.setTimeout(pollPlan, 2500);
          return;
        }
        report('Could not read query progress.', 'ERROR');
        setError(message || 'Could not load data.');
        setPhase('ready');
        setTask('');
        setStartedAt(null);
      }
    }
    void pollPlan();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [phase, model, task, report]);

  function clear() {
    setLogs([]);
    setResult(undefined);
    setRestoredResult(false);
    setError('');
  }

  async function runSubmit() {
    if (busy || !model || !question.trim()) return;
    clear();
    const now = Date.now();
    setStartedAt(now);
    setElapsed(0);
    report('Submitting the question.');
    setPhase('sending');
    try {
      const id = await plan(model, question.trim(), allow, new AbortController().signal, guidance);
      report('Waiting for ByteGenie.');
      setTask(id);
      setPhase('waiting');
    } catch (cause) {
      report('Question submission failed.', 'ERROR');
      setError(cause instanceof Error ? cause.message : 'Could not submit the question.');
      setPhase('ready');
      setStartedAt(null);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    void runSubmit();
  }

  function handleShortcut(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault();
      void runSubmit();
    }
  }

  return (
    <Sidebar aria-label="ByteGenie">
      <header>
        <img src={logo} alt="" aria-hidden="true" className="logo" />
        <h2>ByteGenie</h2>
        <button type="button" disabled={busy || Boolean(buildTask)} onClick={() => { clear(); setReloadCount(c => c + 1); }}>
          Refresh models
        </button>
      </header>
      {building ? (
        <ModelBuilder
          initialTask={buildTask}
          initialStartedAt={buildStartedAt}
          onTaskChange={handleBuildTaskChange}
          onBack={() => {
            setBuildTask('');
            setBuildStartedAt(null);
            setBuilding(false);
          }}
          onUseModel={createdModelId => {
            clear();
            setBuildTask('');
            setBuildStartedAt(null);
            setBuilding(false);
            setModel(createdModelId);
            setReloadCount(c => c + 1);
          }}
        />
      ) : (
        <>
          <form onSubmit={submit}>
            <div className="field-row">
              <label htmlFor="bg-model">Semantic model</label>
              <button type="button" disabled={busy} onClick={() => { clear(); setBuilding(true); }}>
                Build semantic model
              </button>
            </div>
            <select id="bg-model" value={model} disabled={busy || !models.length}
              onChange={e => { clear(); setModel(e.target.value); }}>
              {!models.length && <option value="">{loadingModels ? 'Loading models…' : 'No models available'}</option>}
              {models.map(m => <option key={m.model_id} value={m.model_id}>{m.name || m.model_id}</option>)}
            </select>
            {model && <SelectedModelSummary modelId={model} />}
            <label htmlFor="bg-question">Question</label>
            <textarea id="bg-question" rows={4} disabled={busy || !model} maxLength={8192}
              aria-keyshortcuts="Control+Enter Meta+Enter"
              value={question} onChange={e => { clear(); setQuestion(e.target.value); }}
              onKeyDown={handleShortcut}
              placeholder="How many active accounts have linked contacts?" />
            <label htmlFor="bg-visuals">Visualization Instructions <small>(optional)</small></label>
            <textarea id="bg-visuals" rows={2} maxLength={2000} disabled={busy || !model}
              aria-keyshortcuts="Control+Enter Meta+Enter"
              value={instructions} onChange={e => { clear(); setInstructions(e.target.value); }}
              onKeyDown={handleShortcut}
              placeholder="Create a dashboard with a trend line, a bar chart and a year filter." />
            {guidance && <p className="hint">
              Review dashboard names after generating SQL. Running the query saves the charts and draft dashboards.
            </p>}
            <label className="check">
              <input type="checkbox" disabled={busy} checked={allow}
                onChange={e => { clear(); setAllow(e.target.checked); }} />
              Allow assumptions
            </label>
            <p className="hint">Let ByteGenie infer missing definitions and show them for review.</p>
            {phase !== 'waiting' &&
              <button className="primary" title="Generate SQL (Ctrl/Cmd + Enter)"
                disabled={busy || !model || !question.trim()}>
                {phase === 'sending' ? 'Submitting…' : 'Generate SQL'}
              </button>}
          </form>
          <div role="status">
            {phase === 'waiting' && <>Analyzing your question… ({elapsed}s){' '}
              <button type="button" onClick={() => { clear(); setTask(''); setStartedAt(null); setPhase('ready'); }}>
                Cancel
              </button></>}
          </div>
          {logs.length > 0 && <QueryProgress logs={logs} />}
          {error && <p role="alert">{error}</p>}
          {result?.dashboard_spec && <p className="plan-summary">
            {result.dashboard_spec.charts.length} chart(s) · {result.dashboard_spec.dashboards.length} dashboard(s)
          </p>}
          {result?.targets && <LocalQuery key={'query-' + (result.visualization_task || 'default')}
            restored={restoredResult}
            dashboards={result.dashboard_spec?.dashboards} visualTask={result.visualization_task} targets={result.targets} report={report}
            title={`ByteGenie · ${models.find(m => m.model_id === model)?.name || 'Query'}`} />}
          {result && <Results key={'results-' + (result.visualization_task || result.interpretation || 'default')} result={result} />}
        </>
      )}
    </Sidebar>
  );
}
