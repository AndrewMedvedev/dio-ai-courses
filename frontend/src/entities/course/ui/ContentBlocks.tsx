import { toText } from '@/shared/lib/text';
import {
  forwardRef,
  lazy,
  Suspense,
  useId,
  useState,
  type ReactNode,
  type Ref,
} from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { RawApiRecord } from '@/shared/api';
import { getMediaUrl, MEDIA_FOLDERS } from '@/shared/lib/media';
import {
  ContentPreviewModal,
  type ContentPreview,
} from '@/shared/ui/content-preview';
import { MermaidDiagram } from '@/shared/ui/mermaid-diagram';
import { SyntaxHighlightedCode } from '@/shared/ui/syntax-highlighted-code';
import { formatLessonMarkdown } from '../lib/format-lesson-markdown';
import { normalizeQuizQuestions } from '../lib/quiz';
import { ContentBlockSources } from './ContentBlockSources';
import { hasSources } from './content-block-sources';

const MathMarkdown = lazy(() =>
  import('./LessonFormula').then(({ MathMarkdown }) => ({
    default: MathMarkdown,
  })),
);

const LessonFormula = lazy(() => import('./LessonFormula'));

/** Блок урока в любом из форматов бэкенда. */
type BlockData = RawApiRecord;
type OnPreview = (preview: ContentPreview) => void;

interface BlockProps {
  block: BlockData;
  index: number;
  onAskAboutDiagram?: (
    source: string,
    blockNumber: number,
    title?: string,
  ) => void;
}

export function LessonTheoryTitle({ title }: { title: string }) {
  return (
    <h1 className="tw:m-[0_0_20px] tw:wrap-anywhere tw:text-balance tw:text-[clamp(23px,2.85vw,41px)] tw:leading-[1.24] tw:text-(--heading) tw:[font-family:Inter,sans-serif]">
      {title.replace(/(\s)([а-яёa-z])\s+/giu, '$1$2\u00a0')}
    </h1>
  );
}

export interface ContentBlocksProps {
  startIndex?: number;
  documentTitle?: string;
  onAskAboutDiagram?: (
    source: string,
    blockNumber: number,
    title?: string,
  ) => void;
  blocks: BlockData[] | null | undefined;
  /** Владелец картинок курса: из его папки в хранилище берутся изображения. */
  ownerUserId?: string | null;
  lessonId?: string | null;
}

const documentLayout = [
  'is-document',
  'tw:min-w-0',
  'tw:wrap-anywhere',
  'tw:grid-cols-[minmax(0,1fr)]',
  'tw:[&_.content-block-card]:border-0!',
  'tw:[&_.content-block-card]:[background:transparent]!',
  'tw:[&_.content-block-card]:p-0!',
  'tw:[&_.content-block-card]:shadow-none!',
  'tw:[&_.content-block-card_>_.course-viewer-eyebrow]:hidden!',
  'course-viewer-card',
  'theory-section',
  'tw:border-none',
  'tw:border-[currentcolor]',
  'tw:rounded-[0]',
  'tw:p-[0]',
  'tw:grid',
  'tw:gap-[16px]',
  'tw:w-[100%]',
  'tw:[border-width:0]',
  'tw:[background:transparent]',
  'tw:[box-shadow:none]',
  'tw:[-webkit-backdrop-filter:var(--glass-backdrop)]',
  'tw:[backdrop-filter:none]',
  'tw:[&_h1]:m-[0]',
].join(' ');

const proseStyles = [
  'tw:[&_.lesson-markdown>ul>li]:marker:text-(--ink-accent)',
  'tw:@container',
  'tw:[&_.content-blocks-list]:[counter-reset:lesson-section]',
  'tw:[&_[data-section]]:[counter-increment:lesson-section]',
  'tw:[&_[data-section]>.lesson-reading-row-number:empty]:before:content-[counter(lesson-section,decimal-leading-zero)]',
  'tw:[&_.lesson-markdown]:[background:transparent]!',
  'tw:[&_.lesson-markdown]:p-0!',
  'tw:[&_.lesson-markdown]:mt-0!',
  'tw:[&_.lesson-markdown]:shadow-none!',
  'tw:[&_.lesson-markdown]:text-(--heading)',
  'tw:[&_.lesson-markdown_:is(h2,h3,h4)]:text-balance',
  'tw:[&_.lesson-markdown_:is(h2,h3,h4)]:text-(--heading)',
  'tw:[&_.lesson-markdown_:is(h2,h3)]:[font-family:Inter,sans-serif]',
  'tw:[&_.lesson-markdown_h2]:text-[clamp(20px,2.1vw,26px)]',
  'tw:[&_.lesson-markdown_h2]:leading-[1.34]',
  'tw:[&_.lesson-markdown_h2]:m-[0_0_16px]',
  'tw:[&_.lesson-markdown_h2:not(:first-child)]:mt-[clamp(32px,3vw,44px)]',
  'tw:[&_.lesson-markdown_h3]:text-[clamp(18px,1.55vw,21px)]',
  'tw:[&_.lesson-markdown_h3]:leading-[1.42]',
  'tw:[&_.lesson-markdown_h3]:m-[0_0_12px]',
  'tw:[&_.lesson-markdown_h3:not(:first-child)]:mt-[30px]',
  'tw:[&_.lesson-markdown_h4]:text-[length:var(--lesson-title-size)]',
  'tw:[&_.lesson-markdown_h4]:leading-[1.4]',
  'tw:[&_.lesson-markdown_h4]:m-[0_0_8px]',
  'tw:[&_.lesson-markdown_h4:not(:first-child)]:mt-[24px]',
  'tw:[&_.lesson-markdown_p]:m-0',
  'tw:[&_.lesson-markdown_p]:text-pretty',
  'tw:[&_.lesson-markdown>p:not(:last-child,.lesson-reading-lead)]:mb-[1.1em]',
  'tw:[&_.lesson-markdown_blockquote]:m-[24px_0]',
  'tw:[&_.lesson-markdown_blockquote]:[border-left:3px_solid_var(--contrast)]',
  'tw:[&_.lesson-markdown_blockquote]:rounded-[0_12px_12px_0]',
  'tw:[&_.lesson-markdown_blockquote]:py-[16px]',
  'tw:[&_.lesson-markdown_blockquote]:px-[clamp(14px,2vw,24px)]',
  'tw:[&_.lesson-markdown_blockquote_p+p]:mt-[0.8em]',
  'tw:[&_.lesson-markdown_blockquote]:bg-[color-mix(in_srgb,var(--panel-bg)_89%,var(--contrast))]',
  'tw:[&_.lesson-markdown_pre]:bg-(--code-bg)!',
  'tw:[&_.lesson-markdown_pre]:p-[20px]!',
  'tw:[&_.lesson-markdown_pre]:rounded-[16px]!',
  'tw:[&_.lesson-markdown_pre]:border-(--line)!',
  'tw:[--lesson-copy:clamp(18px,1.12vw,19px)]',
  'tw:[--lesson-title-size:clamp(21px,1.35vw,23px)]',
  'tw:max-760:[--lesson-copy:17px]',
  'tw:max-760:[--lesson-title-size:20px]',
  'tw:[--lesson-key:var(--ink-accent)]',
  'tw:dark:[--lesson-key:var(--success-text)]',
  'tw:[&_.lesson-markdown_:is(p,li,td)]:text-(--heading)!',
  'tw:[&_.lesson-markdown_:is(p,li)]:text-[length:var(--lesson-copy)]!',
  'tw:[&_.lesson-markdown_:is(p,li)]:leading-[1.72]!',
  'tw:[&_.lesson-markdown_:is(p,li)]:font-medium',
  'tw:[&_.lesson-markdown_:is(p,li)]:tracking-normal',
  'tw:[&_.lesson-markdown_:is(p,li)_em]:text-(--eyebrow)!',
  'tw:[&_.lesson-markdown_:is(td,th)]:text-[1rem]!',
  'tw:[&_.lesson-markdown_strong]:font-bold',
  'tw:[&_.lesson-markdown_strong]:text-(--lesson-key)!',
  'tw:[&_.lesson-markdown_p>strong]:bg-[color-mix(in_srgb,var(--contrast)_15%,transparent)]',
  'tw:[&_.lesson-markdown_p>strong]:rounded-[4px]',
  'tw:[&_.lesson-markdown_p>strong]:box-decoration-clone',
  'tw:[&_.lesson-markdown_p>strong]:px-[3px]',
  'tw:[&_.lesson-markdown_blockquote_strong]:bg-transparent!',
  'tw:[&_.lesson-markdown_blockquote_strong]:px-0!',
  'tw:[&_.lesson-markdown_.lesson-reading-lead]:text-[clamp(18px,1.35vw,21px)]!',
  'tw:[&_.lesson-reading-lead]:border-0',
  'tw:[&_.lesson-reading-lead]:border-l-[3px]',
  'tw:[&_.lesson-reading-lead]:border-solid',
  'tw:[&_.lesson-reading-lead]:border-(--contrast)',
  'tw:[&_.lesson-reading-lead]:pl-[20px]',
  'tw:max-760:[&_.lesson-reading-lead]:pl-[14px]',
  'tw:[&_.lesson-reading-lead]:not-last:mb-[26px]!',
].join(' ');

const sectionStyles = [
  'tw:[&_.lesson-markdown_.lesson-reading-rows_.lesson-reading-row-title]:text-[length:var(--lesson-title-size)]!',
  'tw:[&_.lesson-reading-rows_.lesson-reading-row-body>:is(h1,h2).lesson-reading-row-title]:text-[length:var(--lesson-title-size)]!',
  'tw:[&_.lesson-reading-rows_.lesson-reading-row-body>:is(h1,h2).lesson-reading-row-title]:m-[0_0_6px]!',
  'tw:[&_.lesson-reading-rows_.lesson-reading-row-body>:is(h1,h2).lesson-reading-row-title]:[font-family:inherit]!',
  'tw:[&_.lesson-reading-row-body]:min-w-0',
  'tw:[&_.lesson-reading-row-body]:leading-[1.72]',
  'tw:[&_.lesson-reading-row-body]:tracking-normal',
  'tw:[&_.lesson-reading-row-title]:font-bold',
  'tw:[&_.lesson-reading-rows]:my-[14px]!',
  'tw:[&_.lesson-reading-rows]:list-none',
  'tw:[&_.lesson-reading-rows]:p-0!',
  'tw:[&_.lesson-reading-row]:m-0!',
  'tw:[&_.lesson-reading-row]:grid',
  'tw:[&_.lesson-reading-row]:grid-cols-[34px_minmax(0,1fr)]',
  'tw:[&_.lesson-reading-row]:gap-[12px]',
  'tw:[&_.lesson-reading-row]:border-0',
  'tw:[&_.lesson-reading-row+li]:border-t',
  'tw:[&_.lesson-reading-row+li]:border-solid',
  'tw:[&_.lesson-reading-row+li]:border-(--line)',
  'tw:[&_.lesson-reading-row]:p-[24px_0]!',
  'tw:[&_.lesson-markdown>ul.lesson-reading-rows>.lesson-reading-row]:py-[8px]!',
  'tw:[&_.lesson-reading-row-number]:font-bold',
  'tw:[&_.lesson-reading-row-title]:m-[0_0_10px]!',
  'tw:[&_.lesson-reading-row-title]:[font-family:inherit]!',
  'tw:[&_.lesson-reading-row-body>p]:m-0!',
  'tw:[&_.lesson-reading-row-body>p+p]:mt-[0.9em]!',
  'tw:[&_.lesson-reading-row-body>.lesson-reading-rows]:my-[12px]!',
  'tw:[&_.lesson-reading-row-body>.lesson-reading-rows:last-child]:mb-0!',
  'tw:[&_.lesson-reading-row-body>.lesson-reading-rows>.lesson-reading-row]:border-0!',
  'tw:[&_.lesson-reading-row-body>.lesson-reading-rows>.lesson-reading-row]:py-[5px]!',
  'tw:[&_.lesson-reading-row-body>ul.lesson-reading-rows>.lesson-reading-row]:grid-cols-[8px_minmax(0,1fr)]',
  'tw:[&_.lesson-reading-row-number]:text-(--lesson-key)',
  'tw:[&_.lesson-reading-row-number]:text-[14px]',
  'tw:[&_.lesson-reading-row-number]:tabular-nums',
  'tw:[&_ol.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:grid',
  'tw:[&_ol.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:place-items-center',
  'tw:[&_ol.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:h-[32px]',
  'tw:[&_ol.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:rounded-[9px]',
  'tw:[&_ol.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:bg-[color-mix(in_srgb,var(--contrast)_20%,transparent)]',
  'tw:[&_.lesson-reading-row-body>strong:first-child]:text-(--eyebrow)!',
  'tw:[&_.lesson-reading-row-body>.lesson-reading-definition]:mt-[4px]!',
  'tw:[&_.lesson-reading-row-title]:leading-[1.38]!',
  'tw:[&_.lesson-reading-row-title]:text-(--heading)!',
  'tw:[&_ul.lesson-reading-rows>.lesson-reading-row]:grid-cols-[9px_minmax(0,1fr)]',
  'tw:[&_ul.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:text-[length:var(--lesson-copy)]',
  'tw:[&_ul.lesson-reading-rows>.lesson-reading-row>.lesson-reading-row-number]:text-(--eyebrow)',
  'tw:max-760:[&_ol.lesson-reading-rows>.lesson-reading-row]:grid-cols-[28px_minmax(0,1fr)]',
  'tw:max-760:[&_.lesson-reading-row]:gap-[9px]',
].join(' ');

const flowStyles = [
  'tw:[&_.lesson-markdown>ol:not(.lesson-reading-rows,.lesson-flow)>li]:marker:font-bold',
  'tw:[&_.lesson-markdown>ol:not(.lesson-reading-rows,.lesson-flow)>li]:marker:text-(--ink-accent)',
  'tw:[&_.lesson-flow]:my-[18px]!',
  'tw:[&_.lesson-flow]:grid',
  'tw:[&_.lesson-flow]:auto-cols-fr',
  'tw:[&_.lesson-flow]:grid-flow-col',
  'tw:[&_.lesson-flow]:gap-[72px]',
  'tw:[&_.lesson-flow]:rounded-[12px]',
  'tw:[&_.lesson-flow]:bg-(--surface)',
  'tw:[&_.lesson-flow]:p-[20px_24px]!',
  'tw:[&_.lesson-flow]:list-none',
  'tw:[&_.lesson-flow-step]:relative',
  'tw:[&_.lesson-flow-step]:flex',
  'tw:[&_.lesson-flow-step]:items-center',
  'tw:[&_.lesson-flow-step]:justify-center',
  'tw:[&_.lesson-flow-step]:gap-[10px]',
  'tw:[&_.lesson-flow-step]:m-0!',
  'tw:[&_.lesson-flow-step]:p-0!',
  'tw:[&_.lesson-markdown_.lesson-flow-step]:leading-[1.5]!',
  'tw:[&_.lesson-markdown_.lesson-flow-step]:font-bold',
  'tw:[&_.lesson-flow-step]:before:size-[6px]',
  'tw:[&_.lesson-flow-step]:before:shrink-0',
  'tw:[&_.lesson-flow-step]:before:rounded-full',
  'tw:[&_.lesson-flow-step]:before:bg-(--contrast)',
  'tw:[&_.lesson-flow-step]:wrap-anywhere',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:absolute',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:left-full',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:w-[72px]',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:text-center',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:text-(--ink-accent)',
  'tw:dark:[&_.lesson-flow-step:not(:last-child)]:after:text-(--contrast)',
  'tw:[&_.lesson-flow-step:not(:last-child)]:after:text-[20px]',
  "tw:[&_.lesson-flow-step:not(:last-child)]:after:content-['→']",
  'tw:[&_.lesson-markdown_blockquote:has(>.lesson-flow)]:bg-transparent!',
  'tw:[&_.lesson-markdown_blockquote:has(>.lesson-flow)]:border-0!',
  'tw:[&_.lesson-markdown_blockquote:has(>.lesson-flow)]:p-0!',
  'tw:[&_.lesson-markdown_td>.lesson-flow]:flex',
  'tw:[&_.lesson-markdown_td>.lesson-flow]:flex-col',
  'tw:[&_.lesson-markdown_td>.lesson-flow]:gap-[44px]!',
  'tw:[&_.lesson-markdown_td>.lesson-flow>.lesson-flow-step:not(:last-child)]:after:left-0!',
  'tw:[&_.lesson-markdown_td>.lesson-flow>.lesson-flow-step:not(:last-child)]:after:top-full',
  'tw:[&_.lesson-markdown_td>.lesson-flow>.lesson-flow-step:not(:last-child)]:after:w-[20px]!',
  'tw:[&_.lesson-markdown_td>.lesson-flow>.lesson-flow-step:not(:last-child)]:after:leading-[44px]!',
  "tw:[&_.lesson-markdown_td>.lesson-flow>.lesson-flow-step:not(:last-child)]:after:content-['↓']!",
  'tw:@max-[760px]:[&_.lesson-flow]:grid-flow-row!',
  'tw:@max-[760px]:[&_.lesson-flow]:grid-cols-1!',
  'tw:@max-[760px]:[&_.lesson-flow]:gap-[44px]!',
  'tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step]:justify-start!',
  'tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step:not(:last-child)]:after:left-0!',
  'tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step:not(:last-child)]:after:top-full',
  'tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step:not(:last-child)]:after:w-[20px]!',
  'tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step:not(:last-child)]:after:leading-[44px]!',
  "tw:@max-[760px]:[&_.lesson-flow>.lesson-flow-step:not(:last-child)]:after:content-['↓']!",
  'tw:[&_.lesson-flow-long]:grid-flow-row!',
  'tw:[&_.lesson-flow-long]:grid-cols-1!',
  'tw:[&_.lesson-flow-long]:gap-[44px]!',
  'tw:[&_.lesson-flow-long>.lesson-flow-step]:justify-start!',
  'tw:[&_.lesson-flow-long>.lesson-flow-step:not(:last-child)]:after:left-0!',
  'tw:[&_.lesson-flow-long>.lesson-flow-step:not(:last-child)]:after:top-full',
  'tw:[&_.lesson-flow-long>.lesson-flow-step:not(:last-child)]:after:w-[20px]!',
  'tw:[&_.lesson-flow-long>.lesson-flow-step:not(:last-child)]:after:leading-[44px]!',
  "tw:[&_.lesson-flow-long>.lesson-flow-step:not(:last-child)]:after:content-['↓']!",
].join(' ');

const lessonDocumentClass = [
  documentLayout,
  proseStyles,
  sectionStyles,
  flowStyles,
].join(' ');

const allowedImageDataUrl =
  /^data:image\/(?:png|jpeg|webp|gif);base64,[a-z0-9+/=]+$/i;

function safeMarkdownUrl(url: unknown): string {
  const value = toText(url || '').trim();
  if (allowedImageDataUrl.test(value)) {
    return value;
  }
  if (/^(https?:|mailto:|tel:)/i.test(value)) {
    return value;
  }
  if (/^(\/|\.{1,2}\/|#)/.test(value)) {
    return value;
  }
  return value.includes(':') ? '' : value;
}

const createMarkdownComponents = (
  onPreview: OnPreview,
  lessonId: string | null | undefined,
  blockId: number,
): Components => ({
  code({ className, children, ...props }) {
    const match = /language-(\w+)/.exec(className || '');
    const language = match?.[1]?.toLowerCase();
    const code = toText(children).replace(/\n$/, '');

    if (language === 'mermaid') {
      return (
        <button
          type="button"
          className="content-preview-trigger content-preview-diagram-trigger tw:block tw:w-[100%] tw:m-[12px_0] tw:p-[0] tw:text-left tw:text-[0.96rem] tw:leading-[1.45] tw:[border:0] tw:[background:transparent] tw:[cursor:zoom-in] tw:focus-visible:[outline:2px_solid_rgba(var(--accent-rgb),_0.84)] tw:focus-visible:[outline-offset:3px]"
          onClick={() =>
            onPreview({ type: 'diagram', chart: code, lessonId, blockId })
          }
          aria-label="Открыть схему для подробного просмотра"
        >
          <MermaidDiagram chart={code} lessonId={lessonId} blockId={blockId} />
        </button>
      );
    }

    return (
      <SyntaxHighlightedCode copyable className={className} {...props}>
        {children}
      </SyntaxHighlightedCode>
    );
  },
});

const getTextContent = (block: BlockData): string => {
  const candidates = [
    block?.md_content,
    block?.content,
    block?.text,
    block?.markdown,
    block?.code,
    block?.explanation,
  ];

  return toText(
    candidates.find((value) => typeof value === 'string' && value.trim()) ?? '',
  );
};

function TextBlock({
  block,
  index,
  onPreview,
  lessonId,
  documentTitle,
}: BlockProps & {
  onPreview: OnPreview;
  lessonId?: string | null;
  documentTitle?: string;
}) {
  const text = getTextContent(block);
  const Markdown = /\$[^$]+\$/.test(text) ? MathMarkdown : ReactMarkdown;

  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.34)] tw:rounded-[14px] tw:p-[14px] tw:w-[100%] tw:min-w-[0] tw:max-w-[100%] tw:overflow-hidden tw:text-(--text) tw:[border-width:1px] tw:dark:border-[rgba(var(--accent-rgb),_0.42)] tw:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[box-shadow:none] tw:[-webkit-backdrop-filter:none] tw:[backdrop-filter:none] tw:dark:text-[#f4ead8] tw:dark:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:text-[#f7dca8]">
        Блок {index + 1} · текст
      </div>
      {toText(block.title) && <h3>{toText(block.title)}</h3>}
      {text ? (
        <div className="lesson-markdown content-block-markdown tw:border-none tw:border-[rgba(var(--accent-rgb),_0.38)] tw:p-[clamp(20px,_2.6vw,_32px)] tw:mt-[18px] tw:rounded-[18px] tw:w-[100%] tw:min-w-[0] tw:max-w-[100%] tw:overflow-x-clip tw:overflow-y-visible tw:[border-width:0] tw:[background:linear-gradient(145deg,_rgba(255,_255,_255,_0.35),_rgba(255,_255,_255,_0.12))] tw:dark:[background:linear-gradient(145deg,_rgba(255,_255,_255,_0.07),_rgba(255,_255,_255,_0.025))] tw:dark:[box-shadow:none] tw:[.lesson-editor-block-select_&_>_:first-child]:mt-[0] tw:[.lesson-editor-block-select_&_>_:last-child]:mb-[0] tw:[&_>_:first-child]:mt-[0] tw:[&_>_:last-child]:mb-[0] tw:[.generated-course-learning-grid_&_pre]:[border:1px_solid_rgba(255,_255,_255,_0.14)] tw:[.generated-course-learning-grid_&_pre]:[background:#0b1020] tw:[.generated-course-learning-grid_&_pre]:text-[#f8fafc] tw:dark:[.page_.generated-course-learning-grid_&&&_pre]:border-[rgba(247,_220,_168,_0.28)] tw:dark:[.page_.generated-course-learning-grid_&&&_pre]:[background:#050816] tw:dark:[.page_.generated-course-learning-grid_&&&_pre]:text-[#f8fafc] tw:[&_pre]:m-[10px_0] tw:[&_pre]:p-[12px] tw:[&_pre]:rounded-[12px] tw:[&_pre]:[background:rgba(0,_0,_0,_0.08)] tw:[&_pre]:overflow-x-auto tw:dark:[.page_&_pre]:[background:rgba(10,_10,_10,_0.72)] tw:dark:[.page_&_pre]:[border:1px_solid_rgba(var(--accent-rgb),_0.32)] tw:dark:[.page_&_pre]:text-[#f2e7d4] tw:[.page.is-inner-page_&_pre]:w-[100%] tw:[.page.is-inner-page_&_pre]:max-w-[100%] tw:[.page.is-inner-page_&_pre]:m-[24px_0] tw:[.page.is-inner-page_&_pre]:p-[20px] tw:[.page.is-inner-page_&_pre]:[border:1px_solid_rgba(91,_111,_138,_0.44)] tw:[.page.is-inner-page_&_pre]:rounded-[14px] tw:[.page.is-inner-page_&_pre]:[background:#202631] tw:[.page.is-inner-page_&_pre]:text-[#d8dee9] tw:[.page.is-inner-page_&_pre]:[box-shadow:0_14px_32px_rgba(31,_38,_49,_0.16),_inset_0_1px_0_rgba(255,_255,_255,_0.05)] tw:[.page.is-inner-page_&_pre]:overflow-x-auto tw:[.page.is-inner-page_&_pre]:overflow-y-hidden tw:[.page.is-inner-page_&_pre]:[overscroll-behavior-inline:contain] tw:[.page.is-inner-page_&_pre]:[tab-size:4] tw:[.page.is-inner-page_&_ul]:m-[14px_0_22px] tw:[.page.is-inner-page_&_ul]:pl-[28px] tw:[&_li]:max-w-[100%] tw:[&_li]:text-(--muted) tw:[&_li]:leading-[1.5] tw:[&_li]:wrap-anywhere tw:dark:[.page_&_li]:text-[#e9decb] tw:[.page.is-inner-page_&_li]:text-(--text) tw:[.page.is-inner-page_&_li]:text-[clamp(1rem,_1.15vw,_1.08rem)] tw:[.page.is-inner-page_&_li]:leading-[1.82] tw:[.page.is-inner-page_&_li]:pl-[5px] tw:[.page.is-inner-page_&_li::marker]:text-(--info-text) tw:[.page.is-inner-page_&_li::marker]:font-[800] tw:[&_:not(pre)_>_code]:rounded-[7px] tw:[&_:not(pre)_>_code]:[background:rgba(var(--accent-rgb),_0.14)] tw:[&_:not(pre)_>_code]:p-[2px_5px] tw:[&_:not(pre)_>_code]:text-(--ink-accent) tw:[&_:not(pre)_>_code]:whitespace-normal tw:[&_:not(pre)_>_code]:wrap-anywhere tw:dark:[.page_&_td]:text-[#e9decb] tw:dark:[.page_&_:not(pre)_>_code]:[background:rgba(255,_255,_255,_0.09)] tw:dark:[.page_&_:not(pre)_>_code]:text-[#f7dca8] tw:[&_table]:w-[100%] tw:[&_table]:[border-collapse:collapse] tw:[&_table]:m-[12px_0] tw:[&_th]:[border:1px_solid_rgba(var(--accent-rgb),_0.36)] tw:[&_th]:p-[8px_10px] tw:[&_th]:text-left tw:[&_th]:text-[0.86rem] tw:[&_th]:text-(--text) tw:[&_td]:[border:1px_solid_rgba(var(--accent-rgb),_0.36)] tw:[&_td]:p-[8px_10px] tw:[&_td]:text-left tw:[&_td]:text-[0.86rem] tw:[&_td]:text-(--text) tw:[&_th]:[background:rgba(var(--accent-rgb),_0.12)] tw:dark:[.page_&_table]:[background:rgba(12,_12,_12,_0.42)] tw:dark:[.page_&_th]:border-[rgba(var(--accent-rgb),_0.5)] tw:dark:[.page_&_td]:border-[rgba(var(--accent-rgb),_0.5)] tw:dark:[.page_&_th]:[background:rgba(var(--accent-rgb),_0.22)] tw:dark:[.page_&_th]:text-[#fff2df] tw:[&_a]:text-(--ink-accent) tw:[&_a]:font-[700] tw:[&_img]:block tw:[&_img]:max-w-[100%] tw:[&_img]:h-[auto] tw:[&_img]:m-[12px_0] tw:[&_img]:[border:1px_solid_rgba(var(--accent-rgb),_0.28)] tw:[&_img]:rounded-[12px] tw:[&_img]:[background:rgba(255,_255,_255,_0.34)] tw:[.content-preview-image-trigger_&_img]:m-[0] tw:dark:[.page_&_img]:border-[rgba(var(--accent-rgb),_0.46)] tw:dark:[.page_&_img]:[background:rgba(255,_255,_255,_0.08)] tw:[.page.is-inner-page_&_ol]:m-[14px_0_22px] tw:[.page.is-inner-page_&_ol]:pl-[28px] tw:[.page.is-inner-page_&_li_+_li]:mt-[8px] tw:[.page.is-inner-page_&_a]:text-[#456fa8] tw:[.page.is-inner-page_&_a]:[text-decoration-thickness:1.5px] tw:[.page.is-inner-page_&_a]:[text-underline-offset:3px] tw:[.page.is-inner-page_&_hr]:h-[1px] tw:[.page.is-inner-page_&_hr]:m-[30px_0] tw:[.page.is-inner-page_&_hr]:[border:0] tw:[.page.is-inner-page_&_hr]:[background:linear-gradient(_90deg,_transparent,_rgba(var(--accent-rgb),_0.7),_transparent_)] tw:[.page.is-inner-page_&_table]:w-[100%] tw:[.page.is-inner-page_&_table]:max-w-[100%] tw:[.page.is-inner-page_&_table]:m-[22px_0] tw:[.page.is-inner-page_&_table]:[border-collapse:separate] tw:[.page.is-inner-page_&_table]:[border-spacing:0] tw:[.page.is-inner-page_&_table]:[table-layout:fixed] tw:[.page.is-inner-page_&_th]:p-[12px_14px] tw:[.page.is-inner-page_&_th]:text-[0.96rem] tw:[.page.is-inner-page_&_th]:leading-[1.58] tw:[.page.is-inner-page_&_th]:wrap-anywhere tw:[.page.is-inner-page_&_th]:[word-break:normal] tw:[.page.is-inner-page_&_td]:p-[12px_14px] tw:[.page.is-inner-page_&_td]:text-[0.96rem] tw:[.page.is-inner-page_&_td]:leading-[1.58] tw:[.page.is-inner-page_&_td]:wrap-anywhere tw:[.page.is-inner-page_&_td]:[word-break:normal] tw:[.page.is-inner-page_&_th]:text-(--ink-accent) tw:[.page.is-inner-page_&_th]:[background:rgba(var(--accent-rgb),_0.16)] tw:dark:[.page.is-inner-page_&_a]:text-[#8fc7ff] tw:dark:[.page.is-inner-page_&&&_pre]:border-[rgba(143,_155,_170,_0.3)] tw:dark:[.page.is-inner-page_&&&_pre]:[background:#171c24]">
          <Suspense fallback={null}>
            <Markdown
              remarkPlugins={[remarkGfm]}
              components={createMarkdownComponents(onPreview, lessonId, index)}
              urlTransform={safeMarkdownUrl}
              rehypePlugins={[
                [
                  formatLessonMarkdown,
                  { documentTitle, firstBlock: index === 0 },
                ],
              ]}
            >
              {text}
            </Markdown>
          </Suspense>
        </div>
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Текстовый блок пуст.
        </p>
      )}
    </article>
  );
}

// В текстах квиза встречается markdown-выделение **так**: показываем его жирным,
// а не звёздочками. Полный markdown здесь не нужен.
const renderQuizInline = (text: unknown): ReactNode[] =>
  toText(text ?? '')
    .split(/\*\*(.+?)\*\*/g)
    .map((part, partIndex) =>
      partIndex % 2 === 1 ? <strong key={partIndex}>{part}</strong> : part,
    );

const stripQuizMarkup = (text: unknown) =>
  toText(text ?? '').replace(/\*\*(.+?)\*\*/g, '$1');

function QuizBlock({
  block,
  index,
  lessonId,
}: BlockProps & { lessonId?: string | null }) {
  const questions = normalizeQuizQuestions(block, lessonId);
  const reactId = useId();
  const quizId = String(reactId).replace(/[^a-zA-Z0-9_-]/g, '');
  const [expandedQuestions, setExpandedQuestions] = useState<
    Record<number, boolean>
  >({});

  const toggleQuestion = (questionIndex: number) => {
    setExpandedQuestions((current) => ({
      ...current,
      [questionIndex]: !current[questionIndex],
    }));
  };

  const answerableIndexes = questions
    .map((question, questionIndex) =>
      question.answer || question.explanation ? questionIndex : -1,
    )
    .filter((questionIndex) => questionIndex >= 0);
  const allExpanded =
    answerableIndexes.length > 0 &&
    answerableIndexes.every(
      (questionIndex) => expandedQuestions[questionIndex],
    );
  const toggleAll = () => {
    setExpandedQuestions(
      allExpanded
        ? {}
        : Object.fromEntries(
            answerableIndexes.map((questionIndex) => [questionIndex, true]),
          ),
    );
  };

  if (!questions.length) return null;

  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.34)] tw:rounded-[14px] tw:p-[14px] tw:w-[100%] tw:min-w-[0] tw:max-w-[100%] tw:overflow-hidden tw:text-(--text) tw:[border-width:1px] tw:dark:border-[rgba(var(--accent-rgb),_0.42)] tw:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[box-shadow:none] tw:[-webkit-backdrop-filter:none] tw:[backdrop-filter:none] tw:dark:text-[#f4ead8] tw:dark:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:text-[#f7dca8]">
        Блок {index + 1} · quiz
      </div>
      <div className="quiz-block-head tw:flex tw:items-center tw:justify-between tw:flex-wrap tw:gap-[8px_16px]">
        <h3 className="tw:text-[clamp(1.08rem,_1.8vw,_1.35rem)] tw:leading-[1.38] tw:tracking-[-0.008em] tw:dark:text-[#fff4df]">
          {toText(block.title || 'Проверочные вопросы')}
        </h3>
        {answerableIndexes.length > 1 && (
          <button
            type="button"
            className="quiz-toggle-all tw:min-h-[36px] tw:p-[6px_14px] tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.42)] tw:rounded-[999px] tw:text-(--ink-accent) tw:cursor-pointer tw:leading-[1.45] tw:text-[0.96rem] tw:font-[800] tw:[border-width:1px] tw:hover:border-[rgba(var(--accent-rgb),_0.7)] tw:focus-visible:border-[rgba(var(--accent-rgb),_0.7)] tw:[background:var(--glass-bg-strong)] tw:[font-style:inherit] tw:[font-variant:inherit] tw:[font-stretch:inherit] tw:[font-family:inherit]"
            onClick={toggleAll}
            aria-pressed={allExpanded}
          >
            {allExpanded ? 'Скрыть все ответы' : 'Показать все ответы'}
          </button>
        )}
      </div>
      <ol className="quiz-question-list tw:grid tw:grid-cols-[minmax(0,_1fr)] tw:gap-[14px] tw:m-[14px_0_0] tw:pl-[20px]">
        {questions.map((question, questionIndex) => {
          const title = question.question;
          const hasAnswerDetails = Boolean(
            question.answer || question.explanation,
          );
          const isExpanded = Boolean(expandedQuestions[questionIndex]);
          const answerId = `quiz-answer-${quizId}-${index}-${questionIndex}`;

          return (
            <li
              className="tw:min-w-[0] tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]"
              key={`question-${questionIndex}`}
            >
              <button
                type="button"
                className="quiz-question-toggle tw:w-[100%] tw:flex tw:items-center tw:justify-between tw:gap-[12px] tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.26)] tw:rounded-[12px] tw:text-[inherit] tw:cursor-pointer tw:p-[10px_12px] tw:text-left tw:[border-width:1px] tw:hover:border-[rgba(var(--accent-rgb),_0.48)] tw:focus-visible:border-[rgba(var(--accent-rgb),_0.48)] tw:[background:linear-gradient(rgba(var(--accent-rgb),_0.06),_rgba(var(--accent-rgb),_0.06)),_var(--glass-bg-strong)] tw:[font:inherit] tw:[&&]:text-[0.96rem] tw:[&&]:leading-[1.45] tw:hover:[background:rgba(var(--accent-rgb),_0.1)] tw:focus-visible:[background:rgba(var(--accent-rgb),_0.1)]"
                aria-expanded={isExpanded}
                aria-controls={hasAnswerDetails ? answerId : undefined}
                onClick={() => toggleQuestion(questionIndex)}
              >
                <strong className="tw:min-w-[0] tw:wrap-anywhere tw:whitespace-pre-line tw:dark:text-[#fff4df]">
                  {stripQuizMarkup(title)}
                </strong>
                <span
                  className="tw:text-(--muted) tw:flex-[0_0_auto] tw:text-[0.82rem] tw:font-[800]"
                  aria-hidden="true"
                >
                  {isExpanded ? 'Скрыть ответ' : 'Показать ответ'}
                </span>
              </button>
              {question.options.length > 0 && (
                <ul className="quiz-answer-options tw:m-[10px_0_0] tw:p-[12px_14px] tw:pl-[34px] tw:rounded-[10px] tw:grid tw:gap-[6px] tw:[border:1px_solid_var(--glass-border)] tw:[background:var(--glass-bg-strong)]">
                  {question.options.map((option, optionIndex) => (
                    <li
                      className="tw:min-w-[0] tw:wrap-anywhere tw:whitespace-pre-line tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]"
                      key={`option-${optionIndex}`}
                    >
                      {renderQuizInline(option)}
                    </li>
                  ))}
                </ul>
              )}
              {hasAnswerDetails && isExpanded && (
                <div
                  id={answerId}
                  className="quiz-answer-details tw:m-[10px_0_0] tw:p-[12px_14px] tw:rounded-[10px] tw:[border:1px_solid_var(--glass-border)] tw:[background:var(--glass-bg-strong)]"
                >
                  {question.answer && (
                    <p className="tw:min-w-[0] tw:wrap-anywhere tw:whitespace-pre-wrap tw:m-[0] tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em] tw:[.quiz-answer-details_p_+_&]:mt-[10px]">
                      <strong className="tw:dark:text-[#fff4df]">Ответ:</strong>{' '}
                      {renderQuizInline(question.answer)}
                    </p>
                  )}
                  {question.explanation && (
                    <p className="tw:min-w-[0] tw:wrap-anywhere tw:whitespace-pre-wrap tw:m-[0] tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em] tw:[.quiz-answer-details_p_+_&]:mt-[10px]">
                      <strong className="tw:dark:text-[#fff4df]">
                        Пояснение:
                      </strong>{' '}
                      {renderQuizInline(question.explanation)}
                    </p>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </article>
  );
}

function VideoBlock({ block, index }: BlockProps) {
  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(114,_121,_156,_0.22)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_255,_255,_0.72)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(19,_24,_42,_0.72)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1} · видео
      </div>
      {block.url ? (
        <a href={safeMarkdownUrl(block.url)} target="_blank" rel="noreferrer">
          Открыть видео
        </a>
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Ссылка на видео не указана.
        </p>
      )}
      {toText(
        block.description && (
          <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
            {toText(block.description)}
          </p>
        ),
      )}
    </article>
  );
}

function ImageBlock({
  block,
  index,
  ownerUserId,
}: BlockProps & { ownerUserId?: string | null }) {
  const imageUrl = block.image_id
    ? getMediaUrl(ownerUserId, MEDIA_FOLDERS.COURSE_IMAGES, block.image_id)
    : block.image_url;
  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(114,_121,_156,_0.22)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_255,_255,_0.72)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(19,_24,_42,_0.72)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1} · изображение
      </div>
      {imageUrl ? (
        <img
          className="content-block-image tw:rounded-[16px] tw:block tw:mt-[14px] tw:max-h-[520px] tw:max-w-[100%] tw:object-contain"
          src={safeMarkdownUrl(imageUrl)}
          alt=""
        />
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Изображение не указано.
        </p>
      )}
    </article>
  );
}

function MermaidBlock({
  block,
  index,
  onPreview,
  lessonId,
  onAskAboutDiagram,
}: BlockProps & {
  onPreview: OnPreview;
  lessonId?: string | null;
}) {
  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(114,_121,_156,_0.22)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_255,_255,_0.72)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(19,_24,_42,_0.72)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1} · mermaid
      </div>
      {toText(block.title) && <h3>{toText(block.title)}</h3>}
      {block.md_content ? (
        <>
          <button
            type="button"
            className="content-preview-trigger content-preview-diagram-trigger tw:block tw:w-[100%] tw:m-[12px_0] tw:p-[0] tw:text-left tw:[border:0] tw:[background:transparent] tw:[cursor:zoom-in] tw:focus-visible:[outline:2px_solid_rgba(var(--accent-rgb),_0.84)] tw:focus-visible:[outline-offset:3px]"
            onClick={() =>
              onPreview({
                type: 'diagram',
                chart: toText(block.md_content),
                lessonId,
                blockId: index,
              })
            }
            aria-label={`Открыть схему${block.title ? `: ${toText(block.title)}` : ''}`}
          >
            <MermaidDiagram
              chart={block.md_content}
              lessonId={lessonId}
              blockId={index}
            />
          </button>
          {onAskAboutDiagram ? (
            <button
              type="button"
              className="tw:min-h-[36px] tw:mt-[8px] tw:inline-flex tw:items-center tw:gap-[7px] tw:rounded-[9px] tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:px-[11px] tw:py-[6px] tw:text-[13px] tw:font-semibold tw:text-(--ink-accent) tw:cursor-pointer tw:hover:border-(--accent-soft) tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent) tw:[border-width:1px]"
              onClick={() =>
                onAskAboutDiagram(
                  toText(block.md_content),
                  index + 1,
                  toText(block.title) || undefined,
                )
              }
              aria-label={`Спросить ИИ о схеме${block.title ? `: ${toText(block.title)}` : ''}`}
            >
              <span aria-hidden="true">✦</span>
              Спросить ИИ о схеме
            </button>
          ) : null}
        </>
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Код диаграммы отсутствует.
        </p>
      )}
      {toText(
        block.explanation && (
          <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
            {toText(block.explanation)}
          </p>
        ),
      )}
    </article>
  );
}

function FormulaBlock({ block, index, label }: BlockProps & { label: string }) {
  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(114,_121,_156,_0.22)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_255,_255,_0.72)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(19,_24,_42,_0.72)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1} · {label}
      </div>
      {block.formula && block.content_type === 'math_formula' ? (
        <Suspense fallback={<p role="status">Загружаем формулу…</p>}>
          <LessonFormula source={toText(block.formula)} />
        </Suspense>
      ) : block.formula ? (
        <pre className="content-block-pre tw:rounded-[16px] tw:block tw:leading-[1.65] tw:m-[14px_0_0] tw:max-h-[520px] tw:overflow-auto tw:p-[16px] tw:whitespace-pre-wrap tw:text-[inherit] tw:[word-break:break-word] tw:[background:rgba(111,_119,_255,_0.07)] tw:[font-family:inherit] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[.page_.generated-course-learning-grid_&]:[background:rgba(0,_0,_0,_0.28)] tw:dark:[.page_.generated-course-learning-grid_&]:[border:1px_solid_rgba(247,_220,_168,_0.24)]">
          {toText(block.formula)}
        </pre>
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Формула не указана.
        </p>
      )}
      {block.explanation ? (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          {toText(block.explanation)}
        </p>
      ) : null}
    </article>
  );
}

function CodeBlock({ block, index }: BlockProps) {
  const code = typeof block?.code === 'string' ? block.code : '';

  return (
    <article className="content-block-card tw:border-solid tw:border-[rgba(114,_121,_156,_0.22)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_255,_255,_0.72)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(19,_24,_42,_0.72)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1} · код
        {block.language ? ` · ${toText(block.language)}` : ''}
      </div>
      {toText(block.title) && <h3>{toText(block.title)}</h3>}
      {code ? (
        <pre className="content-block-code tw:rounded-[16px] tw:block tw:leading-[1.65] tw:m-[14px_0_0] tw:max-h-[520px] tw:overflow-auto tw:p-[16px] tw:whitespace-pre-wrap tw:text-[#e5e7eb] tw:text-[0.92rem] tw:[word-break:break-word] tw:[background:#111827] tw:[.generated-course-learning-grid_&]:text-[#f8fafc] tw:[font-family:'SFMono-Regular',_Consolas,_'Liberation_Mono',_monospace] tw:[.generated-course-learning-grid_&]:border-solid tw:[.generated-course-learning-grid_&]:border-[rgba(255,_255,_255,_0.14)] tw:[.generated-course-learning-grid_&]:[background:#0b1020] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f8fafc] tw:[.generated-course-learning-grid_&]:[border-width:1px] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(247,_220,_168,_0.28)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:#050816] tw:[.generated-course-learning-grid_&_code]:text-[inherit]">
          {code}
        </pre>
      ) : (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Код в блоке отсутствует.
        </p>
      )}
      {typeof block.explanation === 'string' && block.explanation && (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          {block.explanation}
        </p>
      )}
    </article>
  );
}

function UnsupportedBlock({ block, index }: BlockProps) {
  return (
    <article className="content-block-card content-block-unsupported tw:border-solid tw:border-[rgba(255,_160,_64,_0.42)] tw:rounded-[24px] tw:p-[24px] tw:[border-width:1px] tw:[.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.34)] tw:[.generated-course-learning-grid_&]:rounded-[14px] tw:[background:rgba(255,_246,_230,_0.82)] tw:[box-shadow:none] tw:[.generated-course-learning-grid_&]:p-[14px] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[.generated-course-learning-grid_&]:w-[100%] tw:[.generated-course-learning-grid_&]:min-w-[0] tw:[.generated-course-learning-grid_&]:max-w-[100%] tw:[.generated-course-learning-grid_&]:overflow-hidden tw:[.generated-course-learning-grid_&]:text-(--text) tw:dark:[*_&]:border-[rgba(255,_255,_255,_0.12)] tw:dark:[.page_.generated-course-learning-grid_&]:border-[rgba(var(--accent-rgb),_0.42)] tw:[.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.08),_rgba(var(--accent-rgb),_0.08)),_var(--glass-bg-strong)] tw:[.generated-course-learning-grid_&]:[-webkit-backdrop-filter:none] tw:[.generated-course-learning-grid_&]:[backdrop-filter:none] tw:dark:[.page_.generated-course-learning-grid_&]:text-[#f4ead8] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:dark:[.page_.generated-course-learning-grid_&]:[background:linear-gradient(rgba(var(--accent-rgb),_0.12),_rgba(var(--accent-rgb),_0.12)),_var(--glass-bg-strong)]">
      <div className="course-viewer-eyebrow tw:text-(--ink-accent) tw:text-[0.78rem] tw:font-[700] tw:tracking-[0.08em] tw:uppercase tw:dark:[.page_.generated-course-learning-grid_.content-block-card_&]:text-[#f7dca8]">
        Блок {index + 1}
      </div>
      <h3>Тип блока не поддерживается</h3>
      <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
        Не удалось безопасно отобразить блок типа "
        {toText(block?.content_type || 'unknown')}".
      </p>
    </article>
  );
}

function getBlockContentType(block: BlockData): string {
  const rawType = toText(
    block?.content_type ||
      block?.contentType ||
      block?.block_type ||
      block?.type ||
      'text',
  ).toLowerCase();
  const aliases: Record<string, string> = {
    markdown: 'text',
    md: 'text',
    theory: 'text',
    lecture: 'text',
    code: 'program_code',
    program: 'program_code',
    diagram: 'mermaid',
    question: 'quiz',
    questions: 'quiz',
    test: 'quiz',
  };

  return aliases[rawType] || rawType;
}

function renderContentBlock(
  block: BlockData,
  index: number,
  onPreview: OnPreview,
  ownerUserId: string | null | undefined,
  lessonId: string | null | undefined,
  documentTitle?: string,
  onAskAboutDiagram?: (
    source: string,
    blockNumber: number,
    title?: string,
  ) => void,
) {
  const normalizedBlock = {
    ...block,
    content_type: getBlockContentType(block),
  };

  switch (normalizedBlock.content_type) {
    case 'text':
      return (
        <TextBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          onPreview={onPreview}
          lessonId={lessonId}
          documentTitle={documentTitle}
        />
      );
    case 'video':
      return (
        <VideoBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
        />
      );
    case 'image':
      return (
        <ImageBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          ownerUserId={ownerUserId}
        />
      );
    case 'quiz':
      return (
        <QuizBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          lessonId={lessonId}
        />
      );
    case 'program_code':
      return (
        <CodeBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
        />
      );
    case 'mermaid':
      return (
        <MermaidBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          onPreview={onPreview}
          lessonId={lessonId}
          onAskAboutDiagram={onAskAboutDiagram}
        />
      );
    case 'math_formula':
      return (
        <FormulaBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          label="формула"
        />
      );
    case 'chemical_formula':
      return (
        <FormulaBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          label="химия"
        />
      );
    case 'musical_notation':
      return (
        <FormulaBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
          label="ноты"
        />
      );
    default:
      return (
        <UnsupportedBlock
          key={`content-${index}`}
          block={normalizedBlock}
          index={index}
        />
      );
  }
}

/** Теория урока: контент-блоки всех типов (текст, код, Mermaid, квиз…). */
export const ContentBlocks = forwardRef<HTMLElement, ContentBlocksProps>(
  function ContentBlocks(
    {
      blocks,
      ownerUserId,
      lessonId,
      startIndex = 0,
      documentTitle,
      onAskAboutDiagram,
    },
    ref,
  ) {
    const [preview, setPreview] = useState<ContentPreview | null>(null);

    if (!Array.isArray(blocks) || blocks.length === 0) {
      return (
        <article
          ref={ref}
          className="theory-section tw:min-w-0"
          aria-label="Теория урока"
        >
          <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
            В уроке пока нет теоретических блоков.
          </p>
        </article>
      );
    }

    return (
      <section className={lessonDocumentClass} aria-label="Теория урока">
        <div
          ref={ref as Ref<HTMLDivElement>}
          className="content-blocks-list tw:grid tw:grid-cols-[minmax(0,1fr)] tw:gap-[16px] tw:w-[100%] tw:min-w-[0] tw:max-w-[100%]"
        >
          {blocks.map((block, index) =>
            hasSources(block?.sources) ? (
              <div
                key={`content-${index}`}
                className="content-block-with-sources tw:min-w-0 tw:grid tw:grid-cols-[minmax(0,1fr)] tw:gap-[8px]"
              >
                {renderContentBlock(
                  block,
                  index + startIndex,
                  setPreview,
                  ownerUserId,
                  lessonId,
                  documentTitle,
                  onAskAboutDiagram,
                )}
                <ContentBlockSources sources={block.sources} />
              </div>
            ) : (
              renderContentBlock(
                block,
                index + startIndex,
                setPreview,
                ownerUserId,
                lessonId,
                documentTitle,
                onAskAboutDiagram,
              )
            ),
          )}
        </div>
        <ContentPreviewModal
          preview={preview}
          onClose={() => setPreview(null)}
        />
      </section>
    );
  },
);
