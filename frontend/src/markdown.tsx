import type { ReactNode } from "react";

function inline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let index = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > last) nodes.push(text.slice(last, start));
    const token = match[0];
    if (token.startsWith("**")) {
      nodes.push(<strong key={`${keyPrefix}-b-${index++}`}>{token.slice(2, -2)}</strong>);
    } else {
      nodes.push(<code key={`${keyPrefix}-c-${index++}`}>{token.slice(1, -1)}</code>);
    }
    last = start + token.length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

/** Small, safe markdown renderer for assistant replies (no raw HTML). */
export function Markdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  let key = 0;

  const flushList = () => {
    if (!list.length) return;
    blocks.push(
      <ul key={`ul-${key++}`}>
        {list.map((item, index) => (
          <li key={index}>{inline(item, `li-${key}-${index}`)}</li>
        ))}
      </ul>
    );
    list = [];
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (/^[-*]\s+/.test(trimmed)) {
      list.push(trimmed.replace(/^[-*]\s+/, ""));
      continue;
    }
    flushList();
    if (!trimmed) continue;
    if (trimmed.startsWith("### ")) {
      blocks.push(<h4 key={key++}>{inline(trimmed.slice(4), `h${key}`)}</h4>);
    } else if (trimmed.startsWith("## ")) {
      blocks.push(<h3 key={key++}>{inline(trimmed.slice(3), `h${key}`)}</h3>);
    } else if (trimmed.startsWith("# ")) {
      blocks.push(<h3 key={key++}>{inline(trimmed.slice(2), `h${key}`)}</h3>);
    } else if (trimmed.startsWith("> ")) {
      blocks.push(<blockquote key={key++}>{inline(trimmed.slice(2), `q${key}`)}</blockquote>);
    } else {
      blocks.push(<p key={key++}>{inline(trimmed, `p${key}`)}</p>);
    }
  }
  flushList();
  return <div className="markdown">{blocks}</div>;
}
