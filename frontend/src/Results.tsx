import React, { useState } from 'react';
import type { Result } from './api';

function text(value: unknown): string {
  if (value == null) return '—';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function FormattedList({ items }: { items?: unknown[] }) {
  if (!items?.length) return null;
  return (
    <ul>{items.map((item, i) => <li key={i}>{text(item).split(/(`[^`]+`)/g).map((part, index) =>
      index % 2 ? <code key={index}>{part.slice(1, -1)}</code> : part
    )}</li>)}</ul>
  );
}

function Notes({ title, items }: { title: string; items?: unknown[] }) {
  if (!items?.length) return null;
  return (
    <div className="notes">
      <strong>{title}</strong>
      <FormattedList items={items} />
    </div>
  );
}

function CollapsibleSection({ id, title, children }: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <section className="assumptions-box" aria-label={title}>
      <button type="button" aria-expanded={expanded} aria-controls={id}
        onClick={() => setExpanded(v => !v)}>
        <span>{title}</span>
        <span aria-hidden="true">{expanded ? '−' : '+'}</span>
      </button>
      <div hidden={!expanded} id={id} className="assumptions-body">
        {children}
      </div>
    </section>
  );
}

export function Results({ result }: { result: Result }) {
  if (result.status === 'needs_clarification') {
    return (
      <section className="results" aria-label="Analysis">
        <h3>Clarification needed</h3>
        <Notes title="Refine your question" items={result.questions} />
        <Notes title="Review assumptions" items={result.assumptions} />
        {result.interpretation && <div className="interpretation">
          <strong>How ByteGenie interpreted your question</strong>
          <p>{result.interpretation}</p>
        </div>}
      </section>
    );
  }

  const relatedAssumptions = result.related_results?.filter(r => r.assumptions?.length) ?? [];
  const relatedInterpretations = result.related_results?.filter(r => r.interpretation) ?? [];
  const hasAssumptions = Boolean(result.assumptions?.length || relatedAssumptions.length);
  const hasInterpretation = Boolean(result.interpretation || relatedInterpretations.length);

  if (!hasAssumptions && !hasInterpretation) return null;

  return (
    <>
      {hasAssumptions && (
        <CollapsibleSection id="bg-assumptions-body" title="Review assumptions">
          <FormattedList items={result.assumptions} />
          {result.related_results?.map((item, i) => (
            item.assumptions?.length ? (
              <div key={i} className="related-block">
                <strong>Related visualization query {i + 1}</strong>
                <FormattedList items={item.assumptions} />
              </div>
            ) : null
          ))}
        </CollapsibleSection>
      )}
      {hasInterpretation && (
        <CollapsibleSection id="bg-interpretation-body" title="How ByteGenie interpreted your question">
          {result.interpretation && <p>{result.interpretation}</p>}
          {result.related_results?.map((item, i) => (
            item.interpretation ? (
              <div key={i} className="related-block">
                <strong>Related visualization query {i + 1}</strong>
                <p>{item.interpretation}</p>
              </div>
            ) : null
          ))}
        </CollapsibleSection>
      )}
    </>
  );
}
