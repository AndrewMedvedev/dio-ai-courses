import type { Element, ElementContent, Root } from 'hast';

function element(
  tagName: string,
  children: ElementContent[],
  className: string,
): Element {
  return { type: 'element', tagName, children, properties: { className } };
}

function isElement(node: unknown): node is Element {
  return (node as Element | undefined)?.type === 'element';
}

function visibleNodes(nodes: ElementContent[]) {
  return nodes.filter((node) => node.type !== 'text' || node.value.trim());
}

function readingRow(number: number | null, children: ElementContent[]) {
  const marker = element(
    'span',
    [
      {
        type: 'text',
        value: number === null ? '•' : String(number).padStart(2, '0'),
      },
    ],
    'lesson-reading-row-number',
  );
  marker.properties.ariaHidden = 'true';
  return element(
    'li',
    [marker, element('div', children, 'lesson-reading-row-body')],
    'lesson-reading-row',
  );
}

function flow(steps: ElementContent[][]) {
  return element(
    'ol',
    steps.map((step) =>
      element(
        'li',
        [element('span', step, 'lesson-flow-label')],
        'lesson-flow-step',
      ),
    ),
    steps.length > 4 ? 'lesson-flow lesson-flow-long' : 'lesson-flow',
  );
}

function nodeText(node: ElementContent): string {
  return isElement(node)
    ? node.children.map(nodeText).join('')
    : node.type === 'text'
      ? node.value
      : '';
}

function formatList(list: Element) {
  const items = visibleNodes(list.children);
  if (
    !items.length ||
    list.properties.className ||
    !items.every(isElement) ||
    items.some((item) => item.tagName !== 'li' || item.properties.className)
  )
    return list;
  const ordered = list.tagName === 'ol';
  const start = Number(list.properties.start ?? 1);
  const parts = items.map((item) => {
    const children = item.children;
    const blocks = visibleNodes(children);
    if (
      blocks.length === 1 &&
      isElement(blocks[0]) &&
      blocks[0].tagName === 'p'
    )
      return blocks[0].children;
    return children;
  });
  // Numbered definitions and checklists should not imply a sequence.
  // Count action forms across the list so a single explanatory dash cannot break a flow.
  const labels = parts.map((nodes) => nodes.map(nodeText).join('').trim());
  const actions = labels.filter((label) =>
    /^\p{L}+(?:ет|ёт|ит|ют|ут|ат|ят|ется|ится|йте|ите|ьте|ть|ться)\s+/iu.test(
      label,
    ),
  );
  if (
    ordered &&
    start === 1 &&
    parts.length >= 2 &&
    actions.length > labels.length / 2 &&
    parts.every(
      (nodes) =>
        !/→|⇒/.test(nodes.map(nodeText).join('')) &&
        nodes.every(
          (node) =>
            node.type === 'text' ||
            (isElement(node) &&
              ['strong', 'em', 'code', 'a'].includes(node.tagName)),
        ) &&
        nodes.map(nodeText).join('').length <= 120,
    )
  )
    return flow(parts);
  const rows = parts.map((nodes, index) => {
    const [first, ...rest] = nodes;
    if (
      nodes.every(
        (node) =>
          !isElement(node) || !['ul', 'ol', 'pre', 'p'].includes(node.tagName),
      ) &&
      isElement(first) &&
      first.tagName === 'strong' &&
      rest[0]?.type === 'text' &&
      /^\s*[:—–-]\s+/.test(rest[0].value)
    ) {
      rest[0].value = rest[0].value.replace(/^\s*[:—–-]\s+/, '');
      return readingRow(ordered ? start + index : null, [
        element('div', first.children, 'lesson-reading-row-title'),
        element('p', rest, 'lesson-reading-definition'),
      ]);
    }
    return readingRow(ordered ? start + index : null, nodes);
  });
  return {
    ...list,
    children: rows,
    properties: { ...list.properties, className: 'lesson-reading-rows' },
  };
}

function sectionRow(heading: Element, content: ElementContent[]) {
  const [first, ...rest] = heading.children;
  const match =
    first?.type === 'text' ? /^(\d+)[.)]\s+/.exec(first.value) : null;
  if (match && first.type === 'text')
    heading.children = [
      { ...first, value: first.value.slice(match[0].length) },
      ...rest,
    ];
  heading.properties.className = 'lesson-reading-row-title';
  if (isElement(content.at(-1)) && (content.at(-1) as Element).tagName === 'hr')
    content.pop();
  // Разные Markdown-блоки образуют один документ. Счётчик разделов общий,
  // у обычных списков остаются собственные номера и start.
  const row = readingRow(null, [heading, ...content]);
  row.properties['data-section'] = '';
  const marker = row.children[0];
  if (isElement(marker))
    marker.children = match
      ? [{ type: 'text', value: match[1].padStart(2, '0') }]
      : [];
  return row;
}

function composeSubsections(section: ElementContent[]) {
  const starts = section.flatMap((node, i) =>
    isElement(node) && node.tagName === 'h3' ? [i] : [],
  );
  if (!starts.length) return section;
  const rows = starts.map((start, index) =>
    sectionRow(
      section[start] as Element,
      section.slice(start + 1, starts[index + 1]),
    ),
  );
  return [
    ...section.slice(0, starts[0]),
    element('ol', rows, 'lesson-reading-rows'),
  ];
}

// Apply the same row layout at the level where the author grouped the material.
function composeDocument(sections: ElementContent[][]) {
  const [intro, ...groups] = sections;
  const result = composeSubsections(intro);
  const headings = groups.map((group) => group[0] as Element);
  let pending: Element[] = [];
  function flush() {
    if (pending.length)
      result.push(element('ol', pending, 'lesson-reading-rows'));
    pending = [];
  }
  groups.forEach((section, index) => {
    const hasSubsections = section.some(
      (n) => isElement(n) && n.tagName === 'h3',
    );
    if (
      hasSubsections ||
      section.length < 2 ||
      section.some(
        (n) => isElement(n) && n.properties.className === 'lesson-flow',
      )
    ) {
      flush();
      result.push(...composeSubsections(section));
    } else {
      pending.push(sectionRow(headings[index], section.slice(1)));
    }
  });
  flush();
  return result;
}

// An author can put an entire chain inside emphasis or a quote.
// Keep inline commands and links intact. Never transform code or diagram sources.
function formatNestedFlows(parent: Element) {
  if (
    ![
      'blockquote',
      'ul',
      'ol',
      'li',
      'table',
      'thead',
      'tbody',
      'tr',
      'td',
      'th',
      'p',
    ].includes(parent.tagName)
  )
    return;
  parent.children = parent.children.flatMap((child): ElementContent[] => {
    if (!isElement(child)) return [child];
    if (child.tagName === 'p') return formatScenario(child);
    formatNestedFlows(child);
    return [child];
  });
  if (
    !['td', 'li'].includes(parent.tagName) ||
    parent.children.some(
      (child) =>
        isElement(child) &&
        !['strong', 'em', 'a', 'code', 'span'].includes(child.tagName),
    )
  )
    return;
  const content = element('p', parent.children, '');
  const formatted = formatScenario(content);
  if (formatted.length === 1 && formatted[0] !== content)
    parent.children = formatted;
}

// Split only text nodes. Code, links and emphasis inside a step keep their markup.
function formatScenario(context: Element): Element[] {
  const steps: ElementContent[][] = [[]];
  const [wrapper] = context.children;
  const wrapped =
    context.children.length === 1 &&
    isElement(wrapper) &&
    ['strong', 'em'].includes(wrapper.tagName);
  const inline = wrapped ? wrapper.children : context.children;
  const [first, ...rest] = inline;
  const prefix =
    first?.type === 'text' ? /^([^:\n]{1,85}):\s+/.exec(first.value) : null;
  const nodes =
    prefix && first.type === 'text'
      ? [{ ...first, value: first.value.slice(prefix[0].length) }, ...rest]
      : inline;
  for (const node of nodes) {
    if (node.type !== 'text') {
      steps[steps.length - 1].push(node);
      continue;
    }
    const chunks = node.value.split(/\s*(?:→|⇒)\s*|\s+(?:->|=>)\s+/u);
    chunks.forEach((value, i) => {
      if (i) steps.push([]);
      if (value) steps[steps.length - 1].push({ type: 'text', value });
    });
  }
  // Also recognize a short caption followed by three linked actions.
  if (
    steps.length === 1 &&
    prefix &&
    nodes.length === 1 &&
    nodes[0].type === 'text'
  ) {
    const actions =
      /^([^,.;]+),\s+а\s+([^,.;]+)\s+и\s+(\p{L}+(?:ет|ёт|ит|ют|ут|ат|ят|ется|ится)\s+.+)$/iu.exec(
        nodes[0].value,
      );
    if (actions)
      steps.splice(
        0,
        1,
        ...actions.slice(1).map((value) => [{ type: 'text' as const, value }]),
      );
  }
  if (
    steps.length < 2 ||
    steps.some((step) => {
      const value = step.map(nodeText).join('').trim();
      return !value || value.length > 120 || /[←⇐]|[.!?]\s+\p{Lu}/u.test(value);
    })
  )
    return [context];
  const diagram = flow(
    wrapped ? steps.map((children) => [{ ...wrapper, children }]) : steps,
  );
  if (!prefix) return [diagram];
  return [
    element(
      'h2',
      [{ type: 'text', value: prefix[1] }],
      'lesson-scenario-title',
    ),
    diagram,
  ];
}

export function formatLessonMarkdown({
  documentTitle,
  firstBlock,
}: {
  documentTitle?: string;
  firstBlock: boolean;
}) {
  return (tree: Root) => {
    const source = tree.children.filter(
      (node): node is ElementContent =>
        node.type !== 'doctype' &&
        !(node.type === 'text' && !node.value.trim()),
    );
    const [first] = source;
    if (
      firstBlock &&
      documentTitle &&
      isElement(first) &&
      first.tagName === 'h1' &&
      first.children.length === 1 &&
      first.children[0].type === 'text' &&
      first.children[0].value.trim() === documentTitle.trim()
    ) {
      source.shift();
    }

    const sections: ElementContent[][] = [[]];
    for (const node of source) {
      if (isElement(node) && (node.tagName === 'h1' || node.tagName === 'h2')) {
        sections.push([]);
      }
      sections[sections.length - 1].push(node);
    }

    const prologue = sections[0];
    const [lead] = prologue;
    if (firstBlock && isElement(lead) && lead.tagName === 'p') {
      lead.properties.className = ['lesson-reading-lead'];
    }

    const formattedSections = sections.map((section) => {
      const formatted = section.flatMap((node): ElementContent[] => {
        if (!isElement(node)) return [node];
        formatNestedFlows(node);
        if (node.tagName === 'ol' || node.tagName === 'ul')
          return [formatList(node)];
        if (node.tagName === 'p') return formatScenario(node);
        return [node];
      });
      return formatted;
    });
    tree.children = composeDocument(formattedSections);
  };
}
