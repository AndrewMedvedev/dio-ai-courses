import ReactMarkdown, { type Options } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';

const codeFence =
  /^([ \t]*)(`{3,}|~{3,})[ \t]*([^\r\n]*)\r?\n([\s\S]*?)^\1\2[ \t]*(?=\r?$)/gm;
const inlineCodeOrMath =
  /(`+)([^\r\n]*?)\1|(?<!\\)\\\[([\s\S]*?)(?<!\\)\\\]|(?<!\\)\\\(([\s\S]*?)(?<!\\)\\\)/g;

function displayMath(latex: string, indent = '') {
  return ['$$', ...latex.trim().split('\n'), '$$']
    .map((line, index) => (index ? indent + line : line))
    .join('\n');
}

// Generated formula blocks can contain loose TeX rows between display equations.
function normalizeMathRows(source: string) {
  let display = false;
  let environment = false;
  return source
    .split('\n')
    .map((line) => {
      const row = line.trim();
      if (row === '$$') {
        display = !display;
        return line;
      }
      if (display) return line;
      if (/\\begin\{/.test(row)) environment = true;
      if (environment) {
        if (/\\end\{/.test(row)) environment = false;
        return line;
      }
      if (!/^\\[a-zA-Z]+/.test(row) || /[$\x60]/.test(row)) return line;
      return displayMath(row.replace(/\\\\\s*$/, ''));
    })
    .join('\n');
}

function normalizeDelimiters(markdown: string) {
  const converted = markdown.replace(
    inlineCodeOrMath,
    (
      match: string,
      code: string,
      _literal: string,
      display: string,
      inline: string,
      offset: number,
    ) => {
      if (code) return match;
      if (inline !== undefined) return `$${inline.trim()}$`;
      const lineStart = markdown.lastIndexOf('\n', offset - 1) + 1;
      const prefix = markdown.slice(lineStart, offset);
      const indent = /^[ \t]*/.exec(prefix)?.[0] ?? '';
      const after = markdown.slice(offset + match.length);
      const hasTrailingText = /^[ \t]*\S/.test(after);
      return (
        (prefix === indent ? '' : `\n\n${indent}`) +
        displayMath(display, indent) +
        (hasTrailingText ? `\n\n${indent}` : '')
      );
    },
  );
  return converted !== markdown ||
    markdown.includes('\\\\') ||
    markdown.includes('$$')
    ? normalizeMathRows(converted)
    : converted;
}

function formulaMarkdown(source: string) {
  const markdown = source.trim();
  let cursor = 0;
  let normalized = '';
  for (const match of markdown.matchAll(codeFence)) {
    const [fence, indent, marker, language, content] = match;
    const start = match.index;
    normalized += normalizeDelimiters(markdown.slice(cursor, start));
    if (/^(latex|tex)$/i.test(language.trim())) {
      const body = content
        .split('\n')
        .map((line) =>
          line.startsWith(indent) ? line.slice(indent.length) : line,
        )
        .join('\n')
        .trim();
      const converted = normalizeDelimiters(body);
      const math =
        converted === body ? `${marker}math\n${body}\n${marker}` : converted;
      normalized += math
        .split('\n')
        .map((line) => indent + line)
        .join('\n');
    } else {
      normalized += fence;
    }
    cursor = start + fence.length;
  }
  normalized += normalizeDelimiters(markdown.slice(cursor));
  if (
    normalized === markdown &&
    /^(?:\\[a-zA-Z]+|[a-zA-Z][\w ]*\s*[=^_])/.test(markdown)
  ) {
    return displayMath(markdown);
  }
  return normalized;
}

export function MathMarkdown({
  remarkPlugins,
  rehypePlugins,
  ...props
}: Options) {
  return (
    <ReactMarkdown
      {...props}
      remarkPlugins={[...(remarkPlugins ?? []), remarkMath]}
      rehypePlugins={[
        ...(rehypePlugins ?? []),
        [rehypeKatex, { trust: false, maxSize: 24, strict: 'ignore' }],
      ]}
    />
  );
}

export default function LessonFormula({ source }: { source: string }) {
  return (
    <div className="lesson-formula tw:mt-[14px] tw:min-w-0 tw:rounded-[14px] tw:bg-(--surface) tw:px-[16px] tw:py-[10px] tw:text-(--text) tw:max-w-full tw:overflow-hidden tw:[&_.katex-display]:m-[12px_0] tw:[&_.katex-display]:overflow-x-auto tw:[&_.katex-display>.katex]:w-max tw:[&_.katex-display>.katex]:min-w-full tw:[&_.katex]:text-[1.12em] tw:[&_.katex_.cyrillic_fallback]:[font-family:Inter,sans-serif] tw:[&_.katex-display]:overflow-y-hidden tw:[&_.katex-display]:py-[4px] tw:[&_:is(p,li)]:wrap-anywhere">
      <MathMarkdown remarkPlugins={[remarkGfm]}>
        {formulaMarkdown(source)}
      </MathMarkdown>
    </div>
  );
}
