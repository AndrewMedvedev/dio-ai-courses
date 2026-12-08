import ReactMarkdown from 'react-markdown';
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

function normalizeDelimiters(markdown: string) {
  return markdown.replace(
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

export default function LessonFormula({ source }: { source: string }) {
  return (
    <div className="lesson-formula tw:mt-[14px] tw:min-w-0 tw:rounded-[14px] tw:bg-(--surface) tw:px-[16px] tw:py-[10px] tw:text-(--text) tw:[&_.katex-display]:overflow-x-auto tw:[&_.katex-display]:overflow-y-hidden tw:[&_.katex-display]:py-[4px] tw:[&_:is(p,li)]:wrap-anywhere">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[
          [rehypeKatex, { trust: false, maxSize: 24, strict: 'ignore' }],
        ]}
      >
        {formulaMarkdown(source)}
      </ReactMarkdown>
    </div>
  );
}
