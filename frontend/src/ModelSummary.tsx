import React, { useEffect, useState } from 'react';
import { getModelSummary, isAbortOrUnload, ModelSummary } from './api';

export function ModelSummaryCard({ summary }: { summary: ModelSummary }) {
  const measureCount = summary.tables.reduce((acc, t) => acc + t.measures.length, 0);
  return (
    <div className="model-summary">
      <p className="summary-counts">
        {summary.tables.length} table(s) · {summary.relationships.length} relationship(s)
        {measureCount > 0 ? ` · ${measureCount} measure(s)` : ''}
      </p>
      {summary.tables.length > 0 && (
        <div className="summary-group">
          <strong>Tables</strong>
          <ul>
            {summary.tables.map(t => (
              <li key={t.name}>
                <code>{t.name}</code>{' '}
                <span>
                  ({t.column_count} cols
                  {t.primary_key.length > 0 ? ` · PK: ${t.primary_key.join(', ')}` : ''}
                  {t.measures.length > 0 ? ` · Measures: ${t.measures.join(', ')}` : ''})
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {summary.relationships.length > 0 && (
        <div className="summary-group">
          <strong>Relationships</strong>
          <ul>
            {summary.relationships.map((r, i) => (
              <li key={`${r.from_table}-${r.to_table}-${i}`}>
                <code>{r.from_table}.{r.from_columns.join(',')}</code> →{' '}
                <code>{r.to_table}.{r.to_columns.join(',')}</code>
                {r.cardinality ? ` (${r.cardinality})` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
      {summary.review_url && (
        <p className="review-link">
          <a href={summary.review_url} target="_blank" rel="noopener noreferrer">
            Review in ByteGenie ↗
          </a>
        </p>
      )}
    </div>
  );
}

export function SelectedModelSummary({ modelId }: { modelId: string }) {
  const [expanded, setExpanded] = useState(false);
  const [summary, setSummary] = useState<ModelSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setSummary(null);
    setError('');
    setLoading(false);
  }, [modelId]);

  useEffect(() => {
    if (!expanded || !modelId || summary?.model_id === modelId) return;
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setError('');
    getModelSummary(modelId, signal)
      .then(data => {
        if (signal.aborted) return;
        setSummary(data);
        setLoading(false);
      })
      .catch(cause => {
        if (isAbortOrUnload(cause, signal)) return;
        setError(cause instanceof Error ? cause.message : 'Could not load model summary.');
        setLoading(false);
      });
    return () => controller.abort();
  }, [expanded, modelId, summary]);

  if (!modelId) return null;

  return (
    <section className="assumptions-box model-summary-box" aria-label="Model summary">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls="bg-model-summary"
        onClick={() => setExpanded(v => !v)}
      >
        <span>Model summary</span>
        <span aria-hidden="true">{expanded ? '−' : '+'}</span>
      </button>
      <div hidden={!expanded} id="bg-model-summary" className="assumptions-body">
        {loading && <p>Loading model summary…</p>}
        {error && <p role="alert">{error}</p>}
        {summary && <ModelSummaryCard summary={summary} />}
      </div>
    </section>
  );
}
