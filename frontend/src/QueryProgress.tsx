import React, { useEffect, useRef, useState } from 'react';
import type { QueryLog } from './api';

export type Report = (message: string, severity?: QueryLog['severity']) => void;

export function QueryProgress({
  logs,
  title = 'Query Progress Logs',
  label = 'Query progress',
  eventsLabel = 'Query events',
  id = 'bg-query-log',
}: {
  logs: QueryLog[];
  title?: string;
  label?: string;
  eventsLabel?: string;
  id?: string;
}) {
  const [expanded, setExpanded] = useState(true);
  const list = useRef<HTMLDivElement>(null);
  const latest = logs[logs.length - 1];
  useEffect(() => {
    if (expanded && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [expanded, latest.timestamp, latest.message]);

  return <section className="progress-log" aria-label={label}>
    <button type="button" aria-expanded={expanded} aria-controls={id}
      onClick={() => setExpanded(!expanded)}>
      {title} <span aria-hidden="true">{expanded ? '−' : '+'}</span>
    </button>
    <div ref={list} hidden={!expanded} id={id} role="log" aria-label={eventsLabel} tabIndex={0}>
      {logs.map(({ message, severity, timestamp }, index) =>
        <div key={timestamp + index} data-level={severity}>
          <time dateTime={timestamp}>{new Date(timestamp).toLocaleTimeString([], { hour12: false })}</time>
          <span>{severity === 'WARNING' && 'Warning · '}{severity === 'ERROR' && 'Error · '}{message}</span>
        </div>)}
    </div>
  </section>;
}
