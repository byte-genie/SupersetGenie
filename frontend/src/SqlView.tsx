import React, { useState } from 'react';

export function QueryText({ query }: { query: string }) {
  const [message, setMessage] = useState('Copy SQL');
  async function copy() {
    try {
      await navigator.clipboard.writeText(query);
      setMessage('Copied');
    } catch {
      setMessage('Select the SQL to copy it manually');
    }
  }
  return <>
    <pre tabIndex={0}>{query}</pre>
    <button type="button" onClick={copy}>{message}</button>
  </>;
}
