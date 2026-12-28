import React, { useEffect, useRef, useState } from 'react';
import { request } from './api';
import type { Target } from './api';
import type { Report } from './QueryProgress';

export type Naming = { names: string[]; valid: boolean; setSaving: (saving: boolean) => void };
type Asset = { id: number; title: string };
type Saved = { charts: Asset[]; dashboards: Asset[] };

const dashboardUrl = (id: number) => `/superset/dashboard/${id}/`;
const chartUrl = (id: number) => `/explore/?slice_id=${id}`;

export function Visualizations({ task, target, report, clientId, naming }: {
  naming: Naming;
  task: string; target: Target; report: Report; clientId: string;
}) {
  const [saved, setSaved] = useState<Saved>();
  const [error, setError] = useState('');
  const { names, valid, setSaving } = naming;
  const [start, setStart] = useState(valid);
  const pending = useRef<Promise<Saved>>();

  useEffect(() => {
    if (!start) return;
    let current = true;
    if (!pending.current) {
      setSaving(true);
      report('Creating native Superset visualizations.');
      pending.current = request<Saved>('visuals', new AbortController().signal, {
        task_id: task, target_id: target.id, client_id: clientId,
        ...(names.length ? { dashboard_names: names.map(name => name.trim()) } : {}),
      });
    }
    pending.current.then(data => {
      if (!current) return;
      if (!data.dashboards.length && !data.charts.length) {
        throw new Error('Superset returned no saved visualizations.');
      }
      setSaved(data);
      setSaving(false);
      report('Visualizations saved in Superset.');
    }).catch(cause => {
      if (!current) return;
      setSaving(false);
      setError(cause instanceof Error ? cause.message : 'Could not save visualizations.');
      report('Could not save visualizations.', 'ERROR');
    });
    return () => { current = false; };
  }, [task, target.id, clientId, start, report, names, setSaving]);

  const links = useRef<HTMLElement>(null);
  useEffect(() => {
    if (saved) links.current?.scrollIntoView({ block: 'nearest' });
  }, [saved]);

  if (!start) return (
    <button type="button" className="primary" disabled={!valid} onClick={() => setStart(true)}>Visualize data</button>
  );
  if (error) return <p role="alert">{error}</p>;
  if (!saved) return <p role="status">Saving visualizations…</p>;
  const primary = saved.dashboards[0]
    ? { url: dashboardUrl(saved.dashboards[0].id), label: `Open ${saved.dashboards[0].title} ↗` }
    : saved.charts.length === 1
      ? { url: chartUrl(saved.charts[0].id), label: `Open ${saved.charts[0].title} ↗` }
      : undefined;
  return <section ref={links} className="results" aria-label="Saved visualizations">
    {primary && <a className="primary" href={primary.url} target="_blank" rel="noopener noreferrer">{primary.label}</a>}
    <h3>Saved in Superset</h3>
    <ul>
      {saved.dashboards.map(board => <li key={'d' + board.id}>
        <a href={dashboardUrl(board.id)} target="_blank" rel="noopener noreferrer">{board.title}</a> · Draft dashboard
      </li>)}
      {saved.charts.map(chart => <li key={'c' + chart.id}>
        <a href={chartUrl(chart.id)} target="_blank" rel="noopener noreferrer">{chart.title}</a> · Chart
      </li>)}
    </ul>
    {!saved.dashboards.length && saved.charts.length > 1 && saved.charts.map(chart =>
      <iframe key={chart.id} title={chart.title} loading="lazy"
        src={chartUrl(chart.id) + '&standalone=1'} width="100%" height="320" />)}
  </section>;
}
