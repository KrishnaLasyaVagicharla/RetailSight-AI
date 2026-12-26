import React from 'react';

export interface AssistantSourceItem {
  type: string;
  label: string;
}

const INTERNAL_PREFIX_RE = /^\[(?:Groq|Gemini|OpenAI|Ollama)\s+API\s+unavailable:[^\]]*\]\s*/i;
const INTERNAL_LABEL_RE = /\b(groq_rag|local_grounded_fallback|local_grounded|gemini_vlm|openai_vlm|ollama_vlm)\b/gi;

/**
 * Remove internal provider/debug prefixes from assistant messages before rendering.
 */
export function sanitizeAssistantMessage(raw: string): string {
  if (!raw) return '';
  return raw
    .replace(INTERNAL_PREFIX_RE, '')
    .replace(INTERNAL_LABEL_RE, '')
    .trim();
}

/**
 * Hide internal RAG retrieval scores and raw technical metadata from source chips.
 */
export function filterVisibleSources(sources?: AssistantSourceItem[]): AssistantSourceItem[] {
  if (!Array.isArray(sources)) return [];
  return sources.filter((s) => {
    if (!s || !s.label) return false;
    const type = (s.type || '').toLowerCase();
    const label = s.label.trim();
    if (type === 'rag' || type === 'debug' || type === 'trace') return false;
    if (/^RAG:/i.test(label)) return false;
    if (INTERNAL_LABEL_RE.test(label)) {
      INTERNAL_LABEL_RE.lastIndex = 0;
      return false;
    }
    return true;
  });
}

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  // Match inline code, bold (** or __), italic (* or _), or markdown links [text](url)
  const tokenRe = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\[[^\]]+\]\(https?:\/\/[^)\s]+\)|(?<!\*)\*[^*\n]+\*(?!\*)|(?<!_)_[^_\n]+_(?!_))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const key = `${keyPrefix}-${idx++}`;

    if (token.startsWith('`') && token.endsWith('`')) {
      nodes.push(
        <code
          key={key}
          className="px-1.5 py-0.5 rounded bg-[#E6D9F2]/75 dark:bg-[#2f1e4c] text-[#4B286D] dark:text-[#E6D9F2] font-mono text-[0.88em]"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else if ((token.startsWith('**') && token.endsWith('**')) || (token.startsWith('__') && token.endsWith('__'))) {
      nodes.push(
        <strong key={key} className="font-semibold text-[#2a1341] dark:text-white">
          {renderInline(token.slice(2, -2), `${key}-b`)}
        </strong>,
      );
    } else if (token.startsWith('[')) {
      const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(token);
      if (linkMatch) {
        nodes.push(
          <a
            key={key}
            href={linkMatch[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[#7851A9] dark:text-[#b087dc] underline underline-offset-2 hover:text-[#4B286D]"
          >
            {linkMatch[1]}
          </a>,
        );
      } else {
        nodes.push(token);
      }
    } else if ((token.startsWith('*') && token.endsWith('*')) || (token.startsWith('_') && token.endsWith('_'))) {
      nodes.push(
        <em key={key} className="italic">
          {renderInline(token.slice(1, -1), `${key}-i`)}
        </em>,
      );
    } else {
      nodes.push(token);
    }

    lastIndex = tokenRe.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  return trimmed.split('|').map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes('|') && !trimmed.includes('-')) return false;
  const cells = splitTableRow(trimmed);
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function parseAlignments(separatorLine: string): Array<'left' | 'center' | 'right'> {
  return splitTableRow(separatorLine).map((cell) => {
    if (cell.startsWith(':') && cell.endsWith(':')) return 'center';
    if (cell.endsWith(':')) return 'right';
    return 'left';
  });
}

function isHeading(line: string): boolean {
  return /^#{1,4}\s+/.test(line.trim());
}

function isUnorderedListItem(line: string): boolean {
  return /^\s*[-*+•]\s+/.test(line);
}

function isOrderedListItem(line: string): boolean {
  return /^\s*\d+[.)]\s+/.test(line);
}

function isHorizontalRule(line: string): boolean {
  return /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line);
}

function isBlockquote(line: string): boolean {
  return /^\s*>\s?/.test(line);
}

function isTableStart(lines: string[], idx: number): boolean {
  if (idx + 1 >= lines.length) return false;
  const header = lines[idx].trim();
  const sep = lines[idx + 1].trim();
  return header.includes('|') && isTableSeparator(sep);
}

interface MarkdownRendererProps {
  content: string;
  className?: string;
}

export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content, className = '' }) => {
  const cleaned = sanitizeAssistantMessage(content);
  if (!cleaned) return null;

  const lines = cleaned.replace(/\r\n/g, '\n').split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    // Skip blank lines
    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith('```')) {
      const lang = trimmed.slice(3).trim();
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1; // skip closing ```
      blocks.push(
        <div key={`b-${blockKey++}`} className="my-2.5 rounded-lg border border-[#E6D9F2] dark:border-[#3d2862] bg-[#2a1341] text-[#f4ecfc] overflow-x-auto">
          {lang && (
            <div className="px-3 py-1 text-[10px] uppercase tracking-wider text-[#E6D9F2]/75 border-b border-white/10">
              {lang}
            </div>
          )}
          <pre className="p-3 text-xs font-mono leading-relaxed whitespace-pre">{codeLines.join('\n')}</pre>
        </div>,
      );
      continue;
    }

    // Horizontal rule
    if (isHorizontalRule(trimmed)) {
      blocks.push(<hr key={`b-${blockKey++}`} className="my-3 border-[#E6D9F2] dark:border-[#3d2862]" />);
      i += 1;
      continue;
    }

    // Headings
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const key = `b-${blockKey++}`;
      const sizeClasses: Record<number, string> = {
        1: 'text-base font-bold text-[#4B286D] dark:text-[#E6D9F2] mt-3 mb-1.5',
        2: 'text-[15px] font-bold text-[#4B286D] dark:text-[#E6D9F2] mt-3 mb-1.5',
        3: 'text-sm font-semibold text-[#4B286D] dark:text-[#E6D9F2] mt-2.5 mb-1',
        4: 'text-[13px] font-semibold text-[#7851A9] dark:text-[#c3a1e3] mt-2 mb-1',
      };
      const Tag = (`h${level}` as 'h1' | 'h2' | 'h3' | 'h4');
      blocks.push(
        <Tag key={key} className={`${sizeClasses[level]} first:mt-0`}>
          {renderInline(text, key)}
        </Tag>,
      );
      i += 1;
      continue;
    }

    // Markdown Table
    if (isTableStart(lines, i)) {
      const headers = splitTableRow(lines[i]);
      const aligns = parseAlignments(lines[i + 1]);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes('|') && !isTableSeparator(lines[i])) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      const key = `b-${blockKey++}`;
      blocks.push(
        <div
          key={key}
          className="my-3 w-full overflow-x-auto rounded-lg border border-[#E6D9F2] dark:border-[#3d2862] bg-white dark:bg-[#1d1230] shadow-xs"
        >
          <table className="w-full min-w-max border-collapse text-left text-xs">
            <thead>
              <tr className="bg-[#4B286D] text-white">
                {headers.map((h, colIdx) => {
                  const align = aligns[colIdx] || 'left';
                  const alignCls = align === 'center' ? 'text-center' : align === 'right' ? 'text-right' : 'text-left';
                  return (
                    <th
                      key={`${key}-h-${colIdx}`}
                      className={`px-3 py-2 font-semibold whitespace-nowrap border-r last:border-r-0 border-white/15 ${alignCls}`}
                    >
                      {renderInline(h, `${key}-h-${colIdx}`)}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E6D9F2] dark:divide-[#3d2862]">
              {rows.map((row, rowIdx) => (
                <tr
                  key={`${key}-r-${rowIdx}`}
                  className="even:bg-[#F3EDF8]/55 dark:even:bg-[#25173d]/60 hover:bg-[#E6D9F2]/40 dark:hover:bg-[#2f1e4c]/60 transition-colors"
                >
                  {headers.map((_, colIdx) => {
                    const cell = row[colIdx] ?? '';
                    const align = aligns[colIdx] || 'left';
                    const alignCls = align === 'center' ? 'text-center' : align === 'right' ? 'text-right' : 'text-left';
                    return (
                      <td
                        key={`${key}-r-${rowIdx}-c-${colIdx}`}
                        className={`px-3 py-2 text-slate-700 dark:text-[#e6d9f2] border-r last:border-r-0 border-[#E6D9F2]/70 dark:border-[#3d2862] align-top ${alignCls}`}
                      >
                        {renderInline(cell, `${key}-r-${rowIdx}-c-${colIdx}`)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    // Blockquote
    if (isBlockquote(line)) {
      const quoteLines: string[] = [];
      while (i < lines.length && isBlockquote(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ''));
        i += 1;
      }
      const key = `b-${blockKey++}`;
      blocks.push(
        <blockquote
          key={key}
          className="my-2.5 pl-3 pr-2 py-1.5 border-l-3 border-[#7851A9] bg-white/75 dark:bg-[#25173d]/80 rounded-r text-slate-700 dark:text-[#e6d9f2]"
        >
          {renderInline(quoteLines.join(' '), key)}
        </blockquote>,
      );
      continue;
    }

    // Unordered list
    if (isUnorderedListItem(line)) {
      const items: string[] = [];
      while (i < lines.length && isUnorderedListItem(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+•]\s+/, '').trim());
        i += 1;
      }
      const key = `b-${blockKey++}`;
      blocks.push(
        <ul key={key} className="my-2 pl-5 list-disc space-y-1.5 marker:text-[#7851A9] dark:marker:text-[#b087dc]">
          {items.map((item, idx) => (
            <li key={`${key}-li-${idx}`} className="leading-relaxed">
              {renderInline(item, `${key}-li-${idx}`)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Ordered list
    if (isOrderedListItem(line)) {
      const items: string[] = [];
      while (i < lines.length && isOrderedListItem(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, '').trim());
        i += 1;
      }
      const key = `b-${blockKey++}`;
      blocks.push(
        <ol key={key} className="my-2 pl-5 list-decimal space-y-1.5 marker:text-[#4B286D] dark:marker:text-[#c3a1e3] marker:font-semibold">
          {items.map((item, idx) => (
            <li key={`${key}-oli-${idx}`} className="leading-relaxed">
              {renderInline(item, `${key}-oli-${idx}`)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    // Paragraph (collect consecutive plain lines until blank line or another block)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith('```') &&
      !isHorizontalRule(lines[i].trim()) &&
      !isHeading(lines[i]) &&
      !isTableStart(lines, i) &&
      !isBlockquote(lines[i]) &&
      !isUnorderedListItem(lines[i]) &&
      !isOrderedListItem(lines[i])
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    const key = `b-${blockKey++}`;
    blocks.push(
      <p key={key} className="my-2 first:mt-0 last:mb-0 leading-relaxed">
        {renderInline(paraLines.join(' '), key)}
      </p>,
    );
  }

  return <div className={`space-y-1 break-words ${className}`}>{blocks}</div>;
};
