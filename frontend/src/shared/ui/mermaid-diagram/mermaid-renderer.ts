import { toText } from '@/shared/lib/text';

import type { Mermaid } from 'mermaid';

interface MermaidErrorLike {
  str?: string;
  message?: string;
  hash?: { text?: string; line?: number; loc?: { first_line?: number } };
}

export interface MermaidRenderResult {
  svg: string;
  error: string | null;
  recovered: boolean;
  fallback: boolean;
}

export type DiagramStatus =
  'loading' | 'ready' | 'recovered' | 'fallback' | 'error';

/* -------------------------------------------------------------------------- */
/* Global Mermaid */
/* -------------------------------------------------------------------------- */
let mermaidPromise: Promise<Mermaid> | null = null;
let initializedTheme: MermaidTheme | null = null;
let fontsReady: Promise<unknown> | null = null;
let globalRenderCounter = 0;
export const nextDiagramId = () => globalRenderCounter++;

let renderQueue: Promise<unknown> = Promise.resolve();
export const enqueueRender = <T>(task: () => T | Promise<T>): Promise<T> => {
  const result = renderQueue.then(task, task);
  renderQueue = result.catch(() => undefined);
  return result;
};

export const formatMermaidError = (rawError: unknown): string => {
  const error = rawError as MermaidErrorLike | null | undefined;
  const rawMessage =
    error?.str || error?.message || error?.hash?.text || toText(rawError ?? '');
  const message = String(rawMessage).replace(/\s+/g, ' ').trim();

  if (!message) {
    return 'Mermaid не смог обработать код диаграммы.';
  }

  return message.length > 280 ? `${message.slice(0, 277)}...` : message;
};

/* -------------------------------------------------------------------------- */
/* Theme */
/* -------------------------------------------------------------------------- */
export type MermaidTheme = 'light' | 'dark';

export const getMermaidTheme = (): MermaidTheme =>
  typeof document !== 'undefined' &&
  document.documentElement?.dataset.theme === 'dark'
    ? 'dark'
    : 'light';

const lightThemeVariables = {
  darkMode: false,
  background: '#f6f1e9',
  primaryColor: '#e9dce9',
  primaryTextColor: '#2b2b2b',
  primaryBorderColor: '#8c718c',
  secondaryColor: '#dce8f7',
  tertiaryColor: '#f1e5d8',
  lineColor: '#8c718c',
  textColor: '#2b2b2b',
  edgeLabelBackground: '#f6f1e9',
  noteBkgColor: '#f1dfcf',
  noteTextColor: '#654329',
  noteBorderColor: '#c98245',
  fontFamily: '"Inter", Arial, sans-serif',
};

const darkThemeVariables = {
  ...lightThemeVariables,
  darkMode: true,
  background: '#222831',
  primaryColor: '#384554',
  primaryTextColor: '#f2e7d4',
  primaryBorderColor: '#9bb6d1',
  secondaryColor: '#463c50',
  secondaryTextColor: '#f2e7d4',
  secondaryBorderColor: '#bda4c4',
  tertiaryColor: '#343e38',
  tertiaryTextColor: '#f2e7d4',
  tertiaryBorderColor: '#9fb5a6',
  lineColor: '#b7c4d3',
  textColor: '#f2e7d4',
  edgeLabelBackground: '#252b34',
  clusterBkg: '#2d3540',
  clusterBorder: '#9bb6d1',
  noteBkgColor: '#4b3e30',
  noteTextColor: '#f2e7d4',
  noteBorderColor: '#cba474',
  actorBkg: '#384554',
  actorTextColor: '#f2e7d4',
  actorBorder: '#9bb6d1',
  signalColor: '#b7c4d3',
  signalTextColor: '#f2e7d4',
};

/* -------------------------------------------------------------------------- */
/* Ultimate fallback — всегда валидный SVG, не зависит от Mermaid */
/* -------------------------------------------------------------------------- */

/* -------------------------------------------------------------------------- */
/* Mermaid loader */
/* -------------------------------------------------------------------------- */
const getMermaid = async (theme = getMermaidTheme()): Promise<Mermaid> => {
  if (!mermaidPromise) {
    mermaidPromise = import('mermaid').then(
      (module) => module.default ?? module,
    );
  }
  // A blocked web-font request must not hold every queued diagram indefinitely.
  // The same bounded wait is shared by all diagrams, not repeated per render.
  if (!fontsReady && typeof document !== 'undefined' && document.fonts) {
    fontsReady = new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, 300);
      void document.fonts.ready.then(() => {
        clearTimeout(timer);
        resolve();
      });
    });
  }
  await fontsReady;
  const mermaid = await mermaidPromise;
  if (initializedTheme !== theme) {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: 'strict',
      suppressErrorRendering: true,
      theme: 'base',
      themeVariables:
        theme === 'dark' ? darkThemeVariables : lightThemeVariables,
      flowchart: {
        htmlLabels: false,
        useMaxWidth: true,
        nodeSpacing: 30,
        rankSpacing: 35,
        curve: 'linear',
      },
      sequence: {
        useMaxWidth: true,
        diagramMarginX: 20,
        diagramMarginY: 20,
        actorMargin: 40,
        width: 120,
        height: 50,
        boxMargin: 8,
        messageMargin: 25,
      },
      gantt: {
        useMaxWidth: true,
      },
    });
    initializedTheme = theme;
  }
  return mermaid;
};

/* -------------------------------------------------------------------------- */
/* Source helpers */
/* -------------------------------------------------------------------------- */
const normalizeTypography = (source: unknown) =>
  toText(source ?? '')
    .replace(/\r\n?/g, '\n')
    .replace(/[\u200B-\u200D\uFEFF]/g, '')
    .replace(/\u00A0/g, ' ')
    .replace(/[\u2018\u2019\u2032]/g, "'")
    .replace(/[\u201C\u201D\u2033]/g, '"')
    .replace(/[\u2013\u2014]/g, '-')
    .trim();

const stripCodeFence = (source: unknown) => {
  const value = toText(source ?? '').trim();
  const normalFence = value.match(
    /^```(?:mermaid)?[^\S\r\n]*\r?\n([\s\S]*?)\r?\n```$/i,
  );
  if (normalFence) return normalFence[1].trim();
  return value
    .replace(/^```(?:mermaid)?\s*/i, '')
    .replace(/\s*```$/, '')
    .trim();
};

/* Удаляем init-директивы ПО ВСЕМУ ТЕКСТУ */
const stripInitDirectives = (source: unknown) =>
  toText(source ?? '')
    .replace(/\s*%%\{\{?\s*(?:init|initialize)\s*:[\s\S]*?\}\}?\s*%%\s*/gim, '')
    .trim();

export const normalizeMermaidSource = (source: unknown) => {
  const normalized = normalizeTypography(source);
  const withoutFence = stripCodeFence(normalized);
  return stripInitDirectives(withoutFence).trim();
};

/* -------------------------------------------------------------------------- */
/* Diagram detection */
/* -------------------------------------------------------------------------- */
const DIAGRAM_TYPE_PATTERN =
  /^\s*(flowchart|graph|sequenceDiagram|classDiagram(?:-v2)?|stateDiagram(?:-v2)?|erDiagram|journey|gantt|pie|gitGraph|mindmap|timeline|quadrantChart|requirementDiagram|C4Context|C4Container|C4Component|C4Dynamic|sankey-beta|block-beta|xychart-beta|zenuml|architecture-beta|packet-beta|kanban)\b/i;

const hasDiagramType = (source: unknown) =>
  DIAGRAM_TYPE_PATTERN.test(toText(source ?? '').trim());

const quoteUnsafeSquareLabels = (source: unknown) =>
  toText(source ?? '')
    .split('\n')
    .map((line) => {
      if (/^\s*subgraph\s+[A-Za-z_][\w-]*\s+\[[^\]]+\]\s*$/i.test(line)) {
        return line;
      }

      return line.replace(
        /(?<!\[)\[(?!\[)([^\]\n]+)\](?!\])/g,
        (match, label: string) => {
          const trimmed = label.trim();

          if (!trimmed || /^["'`]/.test(trimmed)) {
            return match;
          }

          if (/^[A-Za-z0-9_. -]+$/.test(trimmed)) {
            return match;
          }

          return `["${trimmed.replace(/"/g, '#quot;')}"]`;
        },
      );
    })
    .join('\n');

const stripInlineComments = (source: unknown) =>
  toText(source ?? '')
    .split('\n')
    .map((line) => {
      if (/^\s*%%/.test(line)) return line;
      return line.replace(/\s+%%.*$/, '');
    })
    .join('\n');

const splitStuckFlowchartStatements = (source: unknown) =>
  toText(source ?? '')
    // A["Текст"]"direction TB -> A["Текст"]\ndirection TB
    .replace(/\]\s*["']\s*(?=direction\b)/gi, ']\n')
    // A["Текст"]"node[Текст] -> A["Текст"]\nnode[Текст]
    .replace(/\]\s*["']\s*(?=[A-Za-z_][\w-]*\s*[[({])/g, ']\n')
    // direction TBnode[Текст] -> direction TB\nnode[Текст]
    .replace(/\bdirection\s+(TB|TD|BT|RL|LR)(?=[A-Za-z_])/gi, 'direction $1\n')
    // A[Текст]B --> C / A["Текст"]B --> C
    .replace(
      /(\])([A-Za-z_][\w-]*\s*(?=(?:[-=.]{1,3}[->.]|-->|---|==>|\.\.)))/g,
      '$1\n$2',
    )
    // A[Текст]B[Другой текст] / A["Текст"]B["Другой текст"]
    .replace(/(\])([A-Za-z_][\w-]*\s*(?=[[({]))/g, '$1\n$2')
    // A[Текст]end / A["Текст"]"end -> A[Текст]\nend
    .replace(/([\])])\s*["']?\s*(?=end\b)/gi, '$1\n')
    // endA[Текст] -> end\nA[Текст]
    .replace(/\bend(?=[A-Za-z][\w-]*\s*[[({])/gi, 'end\n')
    // subgraph Id[Название] -> subgraph Id [Название]
    .replace(/((?:^|\n)\s*subgraph\s+[A-Za-z_][\w-]*)(?=\s*\[)/g, '$1 ')
    // subgraph "Название"direction TB / subgraph "Название"node[Текст]
    .replace(
      /((?:^|\n)\s*subgraph\s+["'][^"'\n]+["'])(\s*(?:direction\b|[A-Za-z_][\w-]*\s*(?=[[({])))/g,
      '$1\n$2',
    );

/* LLM-SLIPS-START */
/* -------------------------------------------------------------------------- */
/* Типовые огрехи сгенерированных flowchart-схем                               */
/* -------------------------------------------------------------------------- */
const FLOWCHART_PATTERN = /^\s*(flowchart|graph)\b/i;

// Допустимые пары скобок у фигур узла: открывающая -> закрывающая.
const NODE_SHAPE_CLOSERS: Record<string, string> = {
  '[': ']',
  '(': ')',
  '{': '}',
  '[[': ']]',
  '((': '))',
  '([': '])',
  '[(': ')]',
  '{{': '}}',
  '(((': ')))',
};

const UNSAFE_EDGE_LABEL = /[()[\]{}"'<>#;:&]/;

const repairFlowchartSlips = (source: unknown) => {
  const text = toText(source ?? '');
  // Правки ниже специфичны для flowchart; sequence/class/state диаграммы не трогаем.
  const firstLine =
    text.split('\n').find((line) => line.trim() && !/^\s*%%/.test(line)) ?? '';
  if (hasDiagramType(firstLine) && !FLOWCHART_PATTERN.test(firstLine))
    return text;

  return (
    text
      .split('\n')
      // `% комментарий` с одним процентом и несуществующая директива classId ломают парсер.
      .filter(
        (line) => !/^\s*%(?!%)/.test(line) && !/^\s*classId\b/i.test(line),
      )
      // `class a,b,c` без имени класса: список узлов есть, а применять нечего.
      .filter((line) => !/^\s*class\s+\S+\s*;?\s*$/.test(line))
      .map((line) => {
        if (/^\s*%%/.test(line)) return line;
        let next = line;

        // classDef/style: свойства разделяются запятыми, `;` внутри обрывает инструкцию.
        if (/^\s*(classDef|style|linkStyle)\b/.test(next)) {
          // `shape:` не является CSS-свойством и не поддерживается в classDef.
          next = next.replace(/[;,]\s*shape\s*:\s*[\w-]+/gi, '');
          return next.replace(/;(?=\s*\S)/g, ',');
        }

        // subgraph ID [ Заголовок: с двоеточием ] -> subgraph ID ["Заголовок: с двоеточием"]
        next = next.replace(
          /^(\s*subgraph\s+[A-Za-z_][\w-]*)\s*\[\s*([^\]"\n]+?)\s*\]\s*$/,
          (match, head: string, title: string) =>
            `${head}["${title.replace(/"/g, '#quot;')}"]`,
        );

        // `==>>` и `-->>` в flowchart не существуют; `||метка|` — лишняя вертикальная черта.
        next = next.replace(/(==|--)>>(?=\s*\||\s)/g, '$1>');
        next = next.replace(
          /((?:==+|--+|-\.+-)>?)\s*\|\|\s*([^|\n]*?)\s*\|/g,
          '$1|$2|',
        );

        // Подпись связи со спецсимволами: |230 В (падение U)| -> |"230 В (падение U)"|
        next = next.replace(
          /((?:<?(?:==+|--+|-\.+-)[>ox]?))\s*\|([^|\n]+?)\|/g,
          (match, arrow: string, label: string) => {
            const trimmed = label.trim();
            if (
              !trimmed ||
              /^".*"$/.test(trimmed) ||
              !UNSAFE_EDGE_LABEL.test(trimmed)
            )
              return match;
            return `${arrow}|"${trimmed.replace(/"/g, '#quot;')}"|`;
          },
        );

        // Узел с подписью в кавычках и несовпавшими скобками: A("текст"] / A["текст"]] / A({{"текст"}})
        next = next.replace(
          /([A-Za-z_][\w-]*)([[({]{1,3})("[^"\n]*")([\])}]{1,3})/g,
          (match, id: string, open: string, label: string, close: string) => {
            const expected = NODE_SHAPE_CLOSERS[open];
            if (expected)
              return expected === close
                ? match
                : `${id}${open}${label}${expected}`;
            const fallback = open.includes('{{')
              ? '{{'
              : open.includes('{')
                ? '{'
                : open.includes('(')
                  ? '('
                  : '[';
            return `${id}${fallback}${label}${NODE_SHAPE_CLOSERS[fallback]}`;
          },
        );

        // Лишняя кавычка после закрывающей скобки в конце строки: Q{"Текст?"}"
        next = next.replace(/([\])}])"(\s*;?\s*)$/, '$1$2');

        return next;
      })
      .join('\n')
  );
};
/* LLM-SLIPS-END */

/* -------------------------------------------------------------------------- */
/* УЛУЧШЕННЫЙ ремонт — удаляем все обратные слеши, вставляем пробелы между узлами */
/* -------------------------------------------------------------------------- */
const repairCommonErrors = (source: unknown) => {
  let result = toText(source ?? '').trim();
  if (!result) return '';

  // 1. Удаляем init-директивы
  result = stripInitDirectives(result);

  // 2. Mermaid поддерживает комментарии отдельной строкой, но inline `%%` часто ломают парсер.
  result = stripInlineComments(result);

  // 2a. Огрехи генерации в flowchart: несовпавшие скобки, лишние кавычки, битые стрелки.
  result = repairFlowchartSlips(result);

  // Escaped quotes are label content, not Mermaid delimiters.
  result = result.replace(/\\"/g, '#quot;');
  result = result.replace(/\\'/g, '#apos;');

  // Mermaid reserves `end`; keep subgraph terminators but rename node ids.
  result = result.replace(/\bend(?=\s*[[({])/gi, 'node_end');
  result = result.replace(/(-->\s*)end\b/gi, '$1node_end');

  // 4. Разбиваем склеенные инструкции вида A[Текст]B --> C.
  result = splitStuckFlowchartStatements(result);

  // 5. Mermaid 11 строже парсит спецсимволы внутри [label].
  result = result.replace(
    /([A-Za-z_][\w-]*)(\[\[|\(\()([^\])\n]+)(\]\]|\)\))/g,
    (match, id: string, open: string, label: string, close: string) => {
      if ((open === '[[') !== (close === ']]')) return match;
      const trimmed = label.trim();
      if (/^".*"$/.test(trimmed)) return match;
      return `${id}${open}"${trimmed.replace(/"/g, '#quot;')}"${close}`;
    },
  );
  result = quoteUnsafeSquareLabels(result);
  result = result.replace(
    /([A-Za-z_][\w-]*)(\{\{|\{)([^{}\n]+)(\}\}|\})/g,
    (match, id: string, open: string, label: string, close: string) => {
      if ((open === '{{') !== (close === '}}')) return match;
      const trimmed = label.trim();
      if (!trimmed || /^".*"$/.test(trimmed)) return match;
      if (/^[A-Za-z0-9_. -]+$/.test(trimmed)) return match;
      return `${id}${open}"${trimmed.replace(/"/g, '#quot;')}"${close}`;
    },
  );

  // 6. Повторяем после закавычивания, потому что строка могла стать A["Текст"]B --> C.
  result = splitStuckFlowchartStatements(result);
  result = result.replace(/([\])])([A-Za-z_])/g, '$1 $2');

  // 7. Оборачиваем простой текстовый subgraph в кавычки, не трогая форму `subgraph id [label]`.
  result = result.replace(
    /subgraph\s+([^\s"'\n][^\n]*?)(\s*\n)/g,
    (match, title: string, rest: string) => {
      if (/^["']/.test(title) || /\[[^\]]+\]\s*$/.test(title)) return match;
      return `subgraph "${title}"${rest}`;
    },
  );

  // 8. Удаляем лишние пустые строки и пробелы в начале строк
  result = result.replace(/\n\s*\n/g, '\n');
  result = result.replace(/^[ \t]+/gm, '');

  // Links and callbacks are disabled by securityLevel=strict; malformed
  // legacy click lines must not invalidate the entire diagram.
  result = result
    .split('\n')
    .filter((line) => !/^\s*click\s+/i.test(line))
    .join('\n');

  return result.trim();
};

/* -------------------------------------------------------------------------- */
/* Render candidates */
/* -------------------------------------------------------------------------- */
// In sequence notes Mermaid reads a literal semicolon as a statement break.
// Only retry after the original candidate fails: a break may be intentional.
function escapeNoteSemicolons(source: string) {
  return source.replace(
    /^([ \t]*note[ \t]+(?:(?:right|left)[ \t]+of|over)[ \t]+[^:\n]+:)([^\n]*)$/gim,
    (_, prefix: string, message: string) =>
      prefix +
      message.replace(/#(?:\d+|[a-zA-Z]+);|;(?=[ \t]*\S)/g, (token) =>
        token === ';' ? '#59;' : token,
      ),
  );
}

// Generated lessons may put a sequence diagram after a C4 view in one block.
export function splitMermaidCharts(chart: unknown) {
  const source = normalizeMermaidSource(chart);
  return /^C4\w+\b/.test(source)
    ? source.split(/\n(?=sequenceDiagram[ \t]*\n)/)
    : [source];
}

function repairGeneratedSyntax(source: string) {
  if (FLOWCHART_PATTERN.test(source)) {
    return source
      .replace(/\bend_(\w+)/g, 'node_end_$1')
      .replace(/\{[ \t]+"/g, '{"')
      .replace(/"[ \t]+\}/g, '"}')
      .replace(
        /^Note right of (\w+)\n([^\n]+)\nEnd note$/gim,
        'Note over $1: $2',
      )
      .replace(
        /^Note over (\w+):[ \t]*(.+)$/gim,
        (_, node: string, label: string) =>
          `${node} -.- note_${node}["${label.replace(/"/g, '#quot;')}"]`,
      );
  }
  if (/^stateDiagram(?:-v2)?\b/.test(source)) {
    return source.replace(/^state (\w+) as (".*")$/gm, 'state $2 as $1');
  }
  if (!/^sequenceDiagram\b/.test(source)) return source;
  const participant = source.match(/^participant\s+(\w+)/m)?.[1];
  const closed = new Set<string>();
  return escapeNoteSemicolons(source)
    .replace(
      /^== (.+) ==$/gm,
      participant ? `Note over ${participant}: $1` : '$&',
    )
    .replace(
      /^([^:\n]*>>[^:\n]*:)(.*)$/gm,
      (_, prefix: string, text: string) =>
        prefix +
        text.replace(/#(?:\d+|[a-zA-Z]+);|;(?=[ \t]+\S)/g, (token) =>
          token === ';' ? '#59;' : token,
        ),
    )
    .replace(
      /^(activate|deactivate) (\w+)$/gm,
      (line, command: string, name: string) => {
        if (command === 'activate') closed.delete(name);
        else if (closed.has(name)) return '';
        else closed.add(name);
        return line;
      },
    );
}

export const createRenderCandidates = (source: unknown): string[] => {
  const normalized = normalizeMermaidSource(source);
  const repaired = repairCommonErrors(normalized);
  const candidates: string[] = [];

  if (repaired) candidates.push(repaired, repairGeneratedSyntax(repaired));
  if (/^sequenceDiagram\b/i.test(repaired)) {
    candidates.push(escapeNoteSemicolons(repaired));
  }
  if (repaired && !hasDiagramType(repaired)) {
    candidates.push(`flowchart TD\n${repaired}`);
  }

  return [...new Set(candidates.filter(Boolean))];
};

export const validateMermaidSource = async (
  chart: unknown,
): Promise<string> => {
  const charts = splitMermaidCharts(chart);
  if (charts.length > 1) {
    const validated = await Promise.all(charts.map(validateMermaidSource));
    return validated.join('\n\n');
  }
  const candidates = createRenderCandidates(chart);
  if (!candidates.length) throw new Error('Код Mermaid пустой.');
  const mermaid = await getMermaid();
  return enqueueRender(async () => {
    let lastError: MermaidErrorLike | undefined;
    for (const candidate of candidates) {
      try {
        await validateCandidate(mermaid, candidate);
        return candidate;
      } catch (error) {
        lastError = error as MermaidErrorLike;
      }
    }
    const line = lastError?.hash?.loc?.first_line ?? lastError?.hash?.line;
    throw new Error(
      `Mermaid${line ? `, строка ${line}` : ''}: ${formatMermaidError(lastError)}`,
    );
  });
};

/* -------------------------------------------------------------------------- */
/* SVG normalization */
/* -------------------------------------------------------------------------- */
const sanitizeRenderedSvg = (svgElement: Element) => {
  svgElement
    .querySelectorAll('script, iframe, object, embed')
    .forEach((element) => element.remove());

  svgElement.querySelectorAll('*').forEach((element) => {
    [...element.attributes].forEach((attribute) => {
      const name = attribute.name.toLowerCase();
      const value = attribute.value.trim();

      if (name.startsWith('on')) {
        element.removeAttribute(attribute.name);
        return;
      }

      if (
        (name === 'href' || name.endsWith(':href')) &&
        /^javascript:/i.test(value)
      ) {
        element.removeAttribute(attribute.name);
      }
    });
  });
};

const normalizeRenderedSvg = (svg: string): string => {
  if (!svg) return '';
  try {
    const parser = new DOMParser();
    const xmlSafeSvg = svg.replace(/<br\s*\/?>/gi, '<br/>');
    const parsed = parser.parseFromString(xmlSafeSvg, 'image/svg+xml');
    const svgElement = parsed.querySelector('parsererror')
      ? parser.parseFromString(svg, 'text/html').querySelector('svg')
      : parsed.documentElement;
    if (!svgElement || svgElement.nodeName.toLowerCase() !== 'svg') {
      return svg;
    }

    sanitizeRenderedSvg(svgElement);
    svgElement.removeAttribute('width');
    svgElement.removeAttribute('height');
    svgElement.setAttribute('width', '100%');
    svgElement.setAttribute('preserveAspectRatio', 'xMidYMid meet');

    const currentStyle = svgElement.getAttribute('style') ?? '';
    const cleanStyle = currentStyle
      .replace(/(?:^|;)\s*max-width\s*:[^;]*/gi, '')
      .replace(/(?:^|;)\s*width\s*:[^;]*/gi, '')
      .replace(/(?:^|;)\s*height\s*:[^;]*/gi, '');

    svgElement.setAttribute(
      'style',
      [
        cleanStyle,
        'width:100%',
        'height:auto',
        'max-width:100%',
        'display:block',
      ]
        .filter(Boolean)
        .join(';'),
    );

    return new XMLSerializer().serializeToString(svgElement);
  } catch {
    return svg;
  }
};

/* -------------------------------------------------------------------------- */
/* Проверка на ошибки — только явные индикаторы */
/* -------------------------------------------------------------------------- */
const isErrorSvg = (svg: string | undefined): boolean => {
  if (!svg) return true;

  try {
    const parser = new DOMParser();
    const parsed = parser.parseFromString(
      svg.replace(/<br\s*\/?>/gi, '<br/>'),
      'image/svg+xml',
    );
    const svgElement = parsed.querySelector('parsererror')
      ? parser.parseFromString(svg, 'text/html').querySelector('svg')
      : parsed.documentElement;
    if (!svgElement || svgElement.nodeName.toLowerCase() !== 'svg') {
      return true;
    }

    const rootClass = svgElement.getAttribute('class') || '';
    const roleDescription =
      svgElement.getAttribute('aria-roledescription') || '';
    const visibleText = svgElement.textContent || '';

    return (
      /\berror\b/i.test(rootClass) ||
      /\berror\b/i.test(roleDescription) ||
      /\b(?:syntax|parse|lexical) error\b/i.test(visibleText)
    );
  } catch {
    return false;
  }
};

/* -------------------------------------------------------------------------- */
/* DOM cleanup */
/* -------------------------------------------------------------------------- */
const escapeSelectorValue = (value: string) =>
  typeof CSS !== 'undefined' && typeof CSS.escape === 'function'
    ? CSS.escape(value)
    : String(value).replace(/[^a-zA-Z0-9_-]/g, '\\$&');

const cleanupMermaidDom = (id: string) => {
  if (typeof document === 'undefined' || !id) return;

  [id, `d${id}`, `i${id}`].forEach((elementId) => {
    document.getElementById(elementId)?.remove();
  });

  const escapedId = escapeSelectorValue(id);
  document
    .querySelectorAll(`[id^="${escapedId}"], [id^="d${escapedId}"]`)
    .forEach((element) => {
      if (!element.closest('.mermaid-diagram')) {
        element.remove();
      }
    });
};

/* -------------------------------------------------------------------------- */
/* Render single candidate */
/* -------------------------------------------------------------------------- */
const validateCandidate = async (mermaid: Mermaid, source: string) => {
  if (typeof mermaid.parse !== 'function') return;

  await mermaid.parse(source, { suppressErrors: false });
};

const renderCandidate = async (
  mermaid: Mermaid,
  source: string,
  id: string,
): Promise<{ svg: string | null; error: string | null }> => {
  try {
    await validateCandidate(mermaid, source);

    const result = await mermaid.render(id, source);
    if (!result?.svg) {
      return {
        svg: null,
        error: 'Mermaid вернул пустой SVG для этой диаграммы.',
      };
    }
    if (isErrorSvg(result.svg)) {
      return {
        svg: null,
        error: 'Mermaid вернул SVG с ошибкой парсинга диаграммы.',
      };
    }
    return { svg: normalizeRenderedSvg(result.svg), error: null };
  } catch (error) {
    return { svg: null, error: formatMermaidError(error) };
  } finally {
    cleanupMermaidDom(id);
  }
};

/* -------------------------------------------------------------------------- */
/* Complete Mermaid render — если не удалось, возвращаем ultimate fallback */
/* -------------------------------------------------------------------------- */
export const renderMermaid = async ({
  chart,
  componentId,
  theme = getMermaidTheme(),
}: {
  chart: unknown;
  componentId: string;
  theme?: MermaidTheme;
}): Promise<MermaidRenderResult> => {
  let lastError = 'Не удалось отрисовать Mermaid-диаграмму.';

  try {
    const mermaid = await getMermaid(theme);
    const candidates = createRenderCandidates(chart);

    if (!candidates.length) {
      return {
        svg: '',
        error: 'Код диаграммы пустой.',
        recovered: false,
        fallback: false,
      };
    }

    for (let index = 0; index < candidates.length; index += 1) {
      const source = candidates[index];
      const id = `m-${componentId}-${Date.now()}-${globalRenderCounter++}-${index}`;
      const safeId = id.replace(/^[^a-zA-Z]+/, 'm');

      const result = await renderCandidate(mermaid, source, safeId);
      if (result.svg) {
        return {
          svg: result.svg,
          error: null,
          recovered: index > 0,
          fallback: false,
        };
      }
      if (result.error) {
        lastError = result.error;
      }
    }
  } catch (error) {
    lastError = formatMermaidError(error);
  }

  return {
    svg: '',
    error: lastError,
    recovered: false,
    fallback: false,
  };
};

export const auditMermaidRender = (chart: unknown, componentId: string) =>
  enqueueRender(() => renderMermaid({ chart, componentId }));

/* -------------------------------------------------------------------------- */
/* Component */
/* -------------------------------------------------------------------------- */
