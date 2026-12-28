import { theme } from '@apache-superset/core';

export const Sidebar = theme.styled.aside`
  height: 100%;
  overflow: auto;
  overflow-wrap: anywhere;
  padding: 16px 18px 24px;
  font-size: 14px;
  line-height: 1.45;
  --line: ${p => p.theme.colorBorderSecondary};
  --accent: ${p => p.theme.colorPrimaryText};
  --muted: ${p => p.theme.colorTextSecondary};
  header, .check, .field-row, .builder-bar, .inline-actions { display: flex; align-items: center; gap: 9px; }
  header { margin-bottom: 18px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
  header .logo { height: 28px; width: auto; display: block; flex-shrink: 0; }
  h2, h3 { margin: 0; font-size: 16px; font-weight: 600; }
  header button { margin-left: auto; padding-right: 0; font-size: 13px; }
  .field-row, .builder-bar { justify-content: space-between; margin-bottom: 6px; }
  .builder-bar { margin-bottom: 14px; }
  .field-row label { margin-bottom: 0; }
  .field-row button, .builder-bar button { padding: 2px 0; font-size: 13px; }
  .inline-actions { gap: 10px; }
  button { background: transparent; border: none; color: var(--accent); cursor: pointer; padding: 6px 9px; font-weight: 500; }
  button:disabled { opacity: .55; cursor: default; }
  button:enabled:hover { text-decoration: underline; }
  .primary { display: block; box-sizing: border-box; text-align: center; text-decoration: none; background: #006b83; color: white; border-radius: 5px; width: 100%; padding: 9px; font-weight: 600; }
  .primary:hover { background: #00566c; color: white; text-decoration: none; }
  .results a.primary { margin-bottom: 12px; }
  label, .group-label { display: block; font-weight: 600; margin-bottom: 6px; }
  .field-row .group-label { margin-bottom: 0; }
  label small, .group-label small { display: inline; font-weight: 400; }
  textarea, select, input[type=text] { display: block; width: 100%; margin-bottom: 16px; border: 1px solid ${p => p.theme.colorBorder}; border-radius: 5px; background: ${p => p.theme.colorBgContainer}; color: inherit; padding: 9px; font: inherit; }
  #bg-model { margin-bottom: 8px; }
  #bg-table-filter { margin-bottom: 8px; padding: 7px 9px; }
  #bg-visuals { min-height: 56px; }
  textarea { resize: vertical; min-height: 80px; }
  .check { font-weight: 500; margin: 0; }
  .check input { accent-color: #006b83; width: 15px; height: 15px; margin: 0; flex-shrink: 0; }
  .table-picker { max-height: 184px; overflow: auto; border: 1px solid ${p => p.theme.colorBorder}; border-radius: 5px; padding: 6px 10px; margin-bottom: 16px; background: ${p => p.theme.colorBgContainer}; }
  .table-picker .check { padding: 4px 0; font-size: 13px; }
  .empty-hint { margin: 6px 0; color: var(--muted); font-size: 13px; }
  .hint, small { color: var(--muted); font-size: 13px; }
  .hint { margin: 3px 0 16px 24px; }
  small { display: block; }
  [role=status]:not(:empty), .results { margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line); }
  [role=alert] { margin-top: 14px; color: ${p => p.theme.colorErrorText}; }
  .progress-log, .assumptions-box { margin-top: 14px; border: 1px solid var(--line); border-radius: 6px; }
  .model-summary-box { margin: 0 0 16px; }
  .progress-log > button, .assumptions-box > button { display: flex; width: 100%; justify-content: space-between; align-items: center; text-align: left; gap: 8px; font-size: 13px; padding: 8px 10px; }
  .assumptions-body { padding: 8px 12px 12px; border-top: 1px solid var(--line); font-size: 13px; }
  .assumptions-body p { color: var(--muted); margin: 4px 0; }
  .assumptions-body .related-block { margin-top: 8px; }
  .model-summary .summary-counts { font-weight: 500; margin: 2px 0 8px; color: var(--muted); }
  .model-summary .summary-group { margin-top: 8px; }
  .model-summary ul { margin: 4px 0 0; padding-left: 16px; }
  .model-summary li { margin-bottom: 3px; }
  .model-summary .review-link { margin: 10px 0 2px; }
  .model-summary .review-link a { color: var(--accent); font-weight: 600; text-decoration: none; }
  .model-summary .review-link a:hover { text-decoration: underline; }
  .results .model-summary { margin: 8px 0 12px; font-size: 13px; }
  .plan-summary { margin: 12px 0 0; font-size: 13px; color: var(--muted); font-weight: 500; }
  .progress-log [role=log] { max-height: 164px; overflow: auto; padding: 4px 10px; background: ${p => p.theme.colorBgLayout}; }
  .progress-log [data-level] { display: flex; gap: 9px; padding: 4px 0; font-size: 13px; }
  .progress-log time { color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .progress-log [data-level=ERROR] { color: ${p => p.theme.colorErrorText}; }
  .progress-log [data-level=WARNING] { color: ${p => p.theme.colorWarningText}; }
  .totals { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(135px, 100%), 1fr)); gap: 10px; margin: 10px 0; }
  .totals div { display: flex; flex-direction: column; justify-content: space-between; border: 1px solid var(--line); border-radius: 6px; padding: 10px 12px; }
  dt { font-size: 13px; color: var(--muted); font-weight: 500; }
  dd { margin: 4px 0 0; font-size: 24px; font-weight: 600; font-variant-numeric: tabular-nums; }
  code { font-size: 12px; color: inherit; }
  .value { font-size: 24px; font-weight: 600; }
  .notes { background: ${p => p.theme.colorWarningBg}; border-left: 3px solid ${p => p.theme.colorWarning}; padding: 10px 12px; margin-top: 12px; }
  ul { margin: 5px 0 0; padding-left: 18px; }
  .sql { margin-top: 16px; }
  .sql details { margin-top: 8px; border: 1px solid var(--line); border-radius: 5px; }
  .sql summary { cursor: pointer; font-weight: 500; padding: 9px; }
  .sql pre { overflow: auto; max-height: 260px; margin: 0; padding: 10px; font: 12px/1.5 monospace; background: ${p => p.theme.colorBgLayout}; }
  .sql p { font-size: 13px; margin: 6px 0 10px; }
  .sql .target { padding: 0 10px 10px; }
  .sql select { margin-bottom: 8px; }
  .interpretation { margin-top: 16px; }
  .interpretation p { color: var(--muted); margin: 4px 0; }
  .table-wrap { overflow: auto; max-height: 340px; margin-top: 10px; border: 1px solid var(--line); border-radius: 5px; }
  table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
  td, th { text-align: left; padding: 8px; border-bottom: 1px solid var(--line); min-width: 88px; }
  th { position: sticky; top: 0; background: ${p => p.theme.colorBgLayout}; font-size: 13px; }
`;
