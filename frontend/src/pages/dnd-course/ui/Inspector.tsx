import {
  useId,
  useMemo,
  useState,
  type ChangeEvent,
  type ReactNode,
} from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useShallow } from 'zustand/react/shallow';
import {
  ChatButton,
  ChatCard,
  ChatComposer,
  ChatEmpty,
  ChatMarkdown,
  ChatMessage,
  ChatNotice,
  ChatThread,
  ChatTyping,
} from '@/shared/ui/ai-chat';
import { LessonContentEditor } from '@/features/edit-lesson-content';
import {
  createAgentConversationKey,
  useAgentStore,
} from '@/entities/agent-chat';
import { DIFFICULTY_OPTIONS, MATERIAL_STATUS } from '../config/constants';
import {
  countLabel,
  formatBytes,
  getLessonBlocks,
  isFreeMaterial,
  MAX_CONTENT_BLOCKS,
  nodeId,
  parseNodeId,
  WORDS,
} from '../lib/helpers';
import { Icon, Spinner } from './icons';
import { getProgress, getStats } from '../model/selectors';
import { formFromEntity, hasFile, useDndCourseStore } from '../model/store';
import type {
  DndCourse,
  DndLesson,
  DndMaterial,
  DndModule,
  NodeType,
} from '../model/types';
import { Modal, PanelField, SaveIndicator, StatusPill } from './common';
import { CompositionList } from './CompositionList';
import {
  requestLessonParking,
  requestLessonTransfer,
  requestMaterialAttach,
} from './assembly-actions';
import { useDndActions } from './dnd-actions';

const TABS: Record<string, { id: string; label: string }[]> = {
  material: [
    { id: 'content', label: 'Содержимое файла' },
    { id: 'ai', label: 'ИИ-редактор' },
    { id: 'props', label: 'Свойства' },
  ],
  lesson: [
    { id: 'main', label: 'Основное' },
    { id: 'materials', label: 'Материалы' },
    { id: 'content', label: 'Содержание урока' },
  ],
  course: [
    { id: 'main', label: 'Карточка' },
    { id: 'summary', label: 'Сводка' },
  ],
};

type FieldElement = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;

function useEntityForm(key: string, type: NodeType, entity: unknown) {
  const stored = useDndCourseStore((state) => state.forms[key]);
  const updateForm = useDndCourseStore((state) => state.updateForm);
  const values = stored || formFromEntity(type, entity);
  const change = (field: string) => (event: ChangeEvent<FieldElement>) =>
    updateForm(key, type, entity, { [field]: event.target.value });
  return { values, change, dirty: Boolean(stored) };
}

function MaterialInspector({
  material,
  tab,
}: {
  material: DndMaterial;
  tab: string;
}) {
  const course = useDndCourseStore((state) => state.course);
  const lesson = useDndCourseStore((state) =>
    material.lessonId
      ? state.lessons.find((item) => item.id === material.lessonId)
      : null,
  );
  const allLessons = useDndCourseStore((state) => state.lessons);
  const lessons = useMemo(
    () =>
      allLessons.map((item) => ({
        id: item.id,
        title: item.title,
        full: getLessonBlocks(item).length >= MAX_CONTENT_BLOCKS,
      })),
    [allLessons],
  );
  const updateMarkdown = useDndCourseStore(
    (state) => state.updateMaterialMarkdown,
  );
  const askAi = useDndCourseStore((state) => state.askMaterialAi);
  const applyProposal = useDndCourseStore((state) => state.applyProposal);
  const rejectProposal = useDndCourseStore((state) => state.rejectProposal);
  const addToLesson = useDndCourseStore((state) => state.addMaterialsToLesson);
  const retry = useDndCourseStore((state) => state.retryMaterial);
  const { pickFiles, requestDelete } = useDndActions();
  const [editing, setEditing] = useState(false);
  const [prompt, setPrompt] = useState('');
  const [targetLesson, setTargetLesson] = useState('');
  const conversationKey = createAgentConversationKey(
    'editor',
    course?.id,
    `manual:${material.id}`,
  );
  const conversation = useAgentStore(
    (state) => state.conversations[conversationKey],
  );
  const aiBusy = conversation?.status === 'loading';
  const aiError = material.aiError || conversation?.error || '';
  const messages = conversation?.messages || [];
  const lastUserMessage = [...messages]
    .reverse()
    .find((item) => item.role === 'user');
  const isReady = material.status === 'ready';

  const send = () => {
    const text = prompt.trim();
    if (!text || aiBusy) return;
    setPrompt('');
    void askAi(material.id, text);
  };

  if (tab === 'ai') {
    return (
      <div className="dnd-ai tw:flex tw:flex-col tw:flex-1 tw:min-h-0 tw:h-full tw:overflow-hidden tw:-mx-[4px]">
        {!isReady ? (
          <ChatNotice tone="info" className="tw:mx-[4px] tw:shrink-0">
            ИИ-редактор станет доступен, когда материал будет обработан.
          </ChatNotice>
        ) : null}
        <ChatThread
          busy={aiBusy}
          scrollKey={`${messages.length}:${aiBusy}:${Boolean(material.proposal)}:${aiError}`}
          centered={messages.length === 0 && !aiBusy && !material.proposal}
          label="Переписка с ИИ-редактором"
          className="tw:px-[4px]!"
        >
          {isReady && messages.length === 0 && !aiBusy && !material.proposal ? (
            <ChatEmpty
              title="Что поменять в материале?"
              text="Я подготовлю правку — исходный текст не изменится, пока вы её не примените."
            />
          ) : null}
          {messages.map((message) => (
            <ChatMessage
              key={message.id}
              role={message.role}
              text={message.text}
            />
          ))}
          {aiBusy ? <ChatTyping label="Готовлю правку…" /> : null}
          {material.proposal ? (
            <ChatCard
              className="dnd-ai-proposal"
              title="Предложение ИИ"
              actions={
                <>
                  <ChatButton
                    variant="primary"
                    size="sm"
                    onClick={() => applyProposal(material.id)}
                  >
                    <Icon name="check" size={14} />
                    Применить
                  </ChatButton>
                  <ChatButton
                    size="sm"
                    onClick={() => rejectProposal(material.id)}
                  >
                    Не применять
                  </ChatButton>
                </>
              }
            >
              <ChatMarkdown className="tw:max-h-[320px] tw:overflow-y-auto">
                {material.proposal}
              </ChatMarkdown>
            </ChatCard>
          ) : null}
          {aiError ? (
            <ChatNotice
              tone="error"
              actions={
                lastUserMessage && !aiBusy ? (
                  <ChatButton
                    size="sm"
                    onClick={() => askAi(material.id, lastUserMessage.text)}
                  >
                    <Icon name="retry" size={14} />
                    Повторить
                  </ChatButton>
                ) : null
              }
            >
              {aiError}
            </ChatNotice>
          ) : null}
        </ChatThread>
        <ChatComposer
          className="tw:px-[4px]! tw:pb-[4px]!"
          id={`ai-${material.id}`}
          value={prompt}
          onChange={setPrompt}
          onSubmit={send}
          busy={aiBusy}
          disabled={!isReady}
          placeholder={
            aiBusy
              ? 'Дождитесь ответа ИИ…'
              : 'Например: сократи до тезисов и добавь пример'
          }
          ariaLabel="Запрос к ИИ-редактору"
          sendLabel="Отправить запрос ИИ"
        />
      </div>
    );
  }
  if (tab === 'props') {
    const status = material.lessonId ? 'used' : material.status;
    return (
      <div className="dnd-stack tw:grid tw:gap-[14px] tw:min-w-[0] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]">
        <dl className="dnd-props tw:grid tw:grid-cols-[90px_minmax(0,_1fr)] tw:gap-[8px_12px] tw:m-[0] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]">
          <dt className="tw:text-[0.8rem] tw:text-(--dnd-muted) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            Файл
          </dt>
          <dd
            className="tw:text-[0.84rem] tw:m-[0] tw:wrap-anywhere tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.84rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]"
            title={material.fileName}
          >
            {material.fileName}
          </dd>
          <dt className="tw:text-[0.8rem] tw:text-(--dnd-muted) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            Тип
          </dt>
          <dd className="tw:text-[0.84rem] tw:m-[0] tw:wrap-anywhere tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.84rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            {material.fileKind}
          </dd>
          {material.size ? (
            <>
              <dt className="tw:text-[0.8rem] tw:text-(--dnd-muted) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
                Размер
              </dt>
              <dd className="tw:text-[0.84rem] tw:m-[0] tw:wrap-anywhere tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.84rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
                {formatBytes(material.size)}
              </dd>
            </>
          ) : null}
          <dt className="tw:text-[0.8rem] tw:text-(--dnd-muted) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            Статус
          </dt>
          <dd className="tw:text-[0.84rem] tw:m-[0] tw:wrap-anywhere tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.84rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            <StatusPill
              tone={MATERIAL_STATUS[status]?.tone}
              busy={material.status === 'uploading'}
            >
              {MATERIAL_STATUS[status]?.label}
            </StatusPill>
          </dd>
          <dt className="tw:text-[0.8rem] tw:text-(--dnd-muted) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            Урок
          </dt>
          <dd className="tw:text-[0.84rem] tw:m-[0] tw:wrap-anywhere tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.84rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            {lesson ? lesson.title : 'Не добавлен'}
          </dd>
        </dl>
        {material.status === 'error' ? (
          <div
            className="dnd-inline-error tw:[.page_.dnd-builder_&_>_span]:flex-[1_1_180px] tw:[.page_.dnd-builder_&_>_span]:min-w-[0] tw:[.page_.dnd-builder_&_>_span]:wrap-anywhere"
            role="alert"
          >
            <Icon name="alert" size={16} />
            <span>{material.error}</span>
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm"
              onClick={() => {
                if (
                  material.tooBig ||
                  !hasFile(material.id) ||
                  !retry(material.id)
                )
                  pickFiles({ replaceMaterialId: material.id });
              }}
            >
              <Icon name="retry" size={14} />
              {hasFile(material.id) && !material.tooBig
                ? 'Повторить'
                : 'Выбрать файл'}
            </button>
          </div>
        ) : null}
        {isReady && !material.lessonId ? (
          <div className="dnd-stack dnd-stack--tight tw:grid tw:min-w-[0] tw:[&&&&]:gap-[8px] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]">
            <p className="dnd-muted">
              Выберите «Создать урок» в меню карточки материала или перетащите
              материал на другой материал.
            </p>
            {lessons.length ? (
              <div className="dnd-inline-form tw:flex tw:gap-[8px] tw:flex-wrap tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]">
                <label
                  className="dnd-visually-hidden tw:absolute! tw:w-[1px]! tw:h-[1px]! tw:p-[0]! tw:m-[-1px]! tw:overflow-hidden! tw:whitespace-nowrap! tw:[clip:rect(0_0_0_0)]! tw:[border:0]! tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:text-[length:inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]"
                  htmlFor={`to-lesson-${material.id}`}
                >
                  Добавить в существующий урок
                </label>
                <select
                  className="tw:text-[0.88rem] tw:leading-[1.45] tw:w-[auto] tw:min-h-[40px] tw:p-[9px_12px] tw:rounded-[10px] tw:border-solid tw:border-(--dnd-border) tw:text-(--dnd-text) tw:flex-[1_1_180px] tw:[font-family:inherit] tw:[border-width:1px] tw:focus:border-(--dnd-focus) tw:[background:var(--dnd-node)] tw:[font-style:inherit] tw:[font-variant:inherit] tw:[font-weight:inherit] tw:[font-stretch:inherit] tw:[transition:border-color_0.15s,_box-shadow_0.15s] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus:[outline:none] tw:focus-visible:[outline-offset:2px] tw:focus:[box-shadow:0_0_0_3px_var(--dnd-focus-ring)] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.88rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:leading-[1.45] tw:focus:focus-visible:[&&&]:[outline:none]"
                  id={`to-lesson-${material.id}`}
                  value={targetLesson}
                  onChange={(event) => setTargetLesson(event.target.value)}
                >
                  <option
                    className="tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]"
                    value=""
                  >
                    Добавить в урок…
                  </option>
                  {lessons.map((item) => (
                    <option
                      className="tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]"
                      key={item.id}
                      value={item.id}
                      disabled={item.full}
                    >
                      {item.title}
                      {item.full ? ` (лимит ${MAX_CONTENT_BLOCKS})` : ''}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:text-[0.82rem] tw:leading-[1.45] tw:inline-flex tw:items-center tw:justify-center tw:gap-[8px] tw:min-h-[32px] tw:p-[0_12px] tw:rounded-[9px] tw:border-solid tw:border-(--dnd-border) tw:text-(--dnd-text) tw:font-[650] tw:cursor-pointer tw:whitespace-nowrap tw:[border-width:1px] tw:[background:transparent] tw:disabled:cursor-not-allowed tw:[transition:background_0.15s,_border-color_0.15s,_transform_0.15s,_box-shadow_0.15s] tw:disabled:opacity-[0.55] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] tw:[&:hover:not(:disabled)]:border-(--dnd-border-strong) tw:[&:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[&:active:not(:disabled)]:[transform:translateY(1px)]"
                  disabled={!targetLesson}
                  onClick={() =>
                    addToLesson(targetLesson, [material.id]).then(
                      (ok) => ok && setTargetLesson(''),
                    )
                  }
                >
                  Добавить
                </button>
              </div>
            ) : null}
          </div>
        ) : null}
        <button
          type="button"
          className="dnd-btn dnd-btn--danger-ghost dnd-btn--sm tw:text-[0.82rem] tw:leading-[1.45] tw:inline-flex tw:items-center tw:gap-[8px] tw:min-h-[32px] tw:p-[0_12px] tw:rounded-[9px] tw:border-solid tw:font-[650] tw:cursor-pointer tw:whitespace-nowrap tw:[&&&&]:justify-start tw:[&&&&]:pl-[6px] tw:[border-width:1px] tw:[&&&&]:border-[transparent] tw:[background:transparent] tw:[&&&&]:text-(--dnd-error) tw:disabled:cursor-not-allowed tw:[transition:background_0.15s,_border-color_0.15s,_transform_0.15s,_box-shadow_0.15s] tw:disabled:opacity-[0.55] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.82rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] tw:[&:hover:not(:disabled)]:[&&&&]:border-[transparent] tw:[&:hover:not(:disabled)]:[background:var(--dnd-error-bg)] tw:[&:active:not(:disabled)]:[transform:translateY(1px)]"
          onClick={() => requestDelete(nodeId.material(material.id))}
          disabled={
            Boolean(material.lessonId) || material.status === 'uploading'
          }
          title={
            material.lessonId ? 'Материал уже в уроке' : 'Удалить материал'
          }
        >
          <Icon name="trash" size={15} />
          Удалить материал
        </button>
      </div>
    );
  }

  return (
    <div className="dnd-stack tw:grid tw:gap-[14px] tw:min-w-[0] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]">
      {material.status === 'uploading' ? (
        <p className="dnd-muted" role="status">
          <Spinner size={14} /> Обрабатываем документ…
        </p>
      ) : null}
      {material.status === 'error' ? (
        <div
          className="dnd-inline-error tw:[.page_.dnd-builder_&_>_span]:flex-[1_1_180px] tw:[.page_.dnd-builder_&_>_span]:min-w-[0] tw:[.page_.dnd-builder_&_>_span]:wrap-anywhere"
          role="alert"
        >
          <Icon name="alert" size={16} />
          <span>{material.error}</span>
        </div>
      ) : null}
      {isReady ? (
        <>
          <div
            className="dnd-segmented tw:inline-flex tw:p-[3px] tw:gap-[2px] tw:rounded-[10px] tw:[background:var(--dnd-panel-2)] tw:[border:1px_solid_var(--dnd-border)] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]"
            role="group"
            aria-label="Режим просмотра"
          >
            <button
              type="button"
              aria-pressed={!editing}
              className={`tw:text-[0.8rem] tw:leading-[1.45] tw:inline-flex tw:items-center tw:gap-[6px] tw:min-h-[30px] tw:p-[0_10px] tw:rounded-[8px] tw:text-(--dnd-muted) tw:font-[650] tw:cursor-pointer tw:[border:0] tw:[background:transparent] tw:[&.is-on]:text-(--dnd-text) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&.is-on]:[background:var(--dnd-node)] tw:[&.is-on]:[box-shadow:0_1px_3px_rgba(0,_0,_0,_0.12)] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] ${!editing ? 'is-on' : ''}`}
              onClick={() => setEditing(false)}
            >
              <Icon name="eye" size={15} /> Просмотр
            </button>
            <button
              type="button"
              aria-pressed={editing}
              className={`tw:text-[0.8rem] tw:leading-[1.45] tw:inline-flex tw:items-center tw:gap-[6px] tw:min-h-[30px] tw:p-[0_10px] tw:rounded-[8px] tw:text-(--dnd-muted) tw:font-[650] tw:cursor-pointer tw:[border:0] tw:[background:transparent] tw:[&.is-on]:text-(--dnd-text) tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&.is-on]:[background:var(--dnd-node)] tw:[&.is-on]:[box-shadow:0_1px_3px_rgba(0,_0,_0,_0.12)] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.8rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] ${editing ? 'is-on' : ''}`}
              onClick={() => setEditing(true)}
            >
              <Icon name="edit" size={15} /> Markdown
            </button>
          </div>
          {material.lessonId ? (
            <p className="dnd-muted">
              <Icon name="info" size={14} /> Материал уже в уроке «
              {lesson?.title}». Правки здесь не меняют урок — редактируйте его
              содержимое в настройках урока.
            </p>
          ) : null}
          {editing ? (
            <>
              <label
                className="dnd-visually-hidden tw:absolute! tw:w-[1px]! tw:h-[1px]! tw:p-[0]! tw:m-[-1px]! tw:overflow-hidden! tw:whitespace-nowrap! tw:[clip:rect(0_0_0_0)]! tw:[border:0]!"
                htmlFor={`md-${material.id}`}
              >
                Markdown материала
              </label>
              <textarea
                id={`md-${material.id}`}
                className="dnd-md-editor nowheel tw:[.page_.dnd-builder_&]:w-[100%] tw:[.page_.dnd-builder_&]:min-h-[46dvh] tw:[.page_.dnd-builder_&]:p-[9px_12px] tw:[.page_.dnd-builder_&]:rounded-[10px] tw:[.page_.dnd-builder_&]:border-solid tw:[.page_.dnd-builder_&]:border-(--dnd-border) tw:[.page_.dnd-builder_&]:text-(--dnd-text) tw:[.page_.dnd-builder_&]:text-[0.82rem] tw:[.page_.dnd-builder_&]:leading-[1.45] tw:[.page_.dnd-builder_&]:resize-y tw:[.page_.dnd-builder_&]:[border-width:1px] tw:[.page_.dnd-builder_&:focus]:border-(--dnd-focus) tw:[.page_.dnd-builder_&]:[background:var(--dnd-node)] tw:[.page_.dnd-builder_&]:[font-style:inherit] tw:[.page_.dnd-builder_&]:[font-variant:inherit] tw:[.page_.dnd-builder_&]:[font-weight:inherit] tw:[.page_.dnd-builder_&]:[font-stretch:inherit] tw:[.page_.dnd-builder_&]:[font-family:ui-monospace,_SFMono-Regular,_Menlo,_Consolas,_monospace] tw:[.page_.dnd-builder_&]:[transition:border-color_0.15s,_box-shadow_0.15s] tw:[.page_.dnd-builder_&:focus]:[outline:none] tw:[.page_.dnd-builder_&:focus]:[box-shadow:0_0_0_3px_var(--dnd-focus-ring)]"
                value={material.markdown}
                onChange={(event) =>
                  updateMarkdown(material.id, event.target.value)
                }
                spellCheck
              />
              <small className="dnd-field-hint">
                Изменения сохраняются в черновике автоматически.
              </small>
            </>
          ) : (
            <div className="dnd-markdown nowheel tw:max-h-[min(56dvh,_640px)] tw:overflow-y-auto tw:p-[12px_14px] tw:rounded-[12px] tw:text-[0.86rem] tw:leading-[1.55] tw:wrap-anywhere tw:[border:1px_solid_var(--dnd-border)] tw:[background:var(--dnd-node)] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[.page_.dnd-builder_&_:where(h1,h2,h3,h4)]:m-[0.8em_0_0.4em] tw:[.page_.dnd-builder_&_:where(h1,h2,h3,h4)]:text-[1em] tw:[.page_.dnd-builder_&_:where(h1,h2,h3,h4)]:font-[800] tw:[.page_.dnd-builder_&_:where(p,li)]:text-[0.86rem] tw:[.page_.dnd-builder_&_:where(p,li)]:leading-[1.55] tw:[.page_.dnd-builder_&_pre]:overflow-x-auto tw:[.page_.dnd-builder_&_pre]:p-[10px] tw:[.page_.dnd-builder_&_pre]:rounded-[8px] tw:[.page_.dnd-builder_&_pre]:[background:var(--dnd-panel-2)] tw:[.page_.dnd-builder_&_table]:block tw:[.page_.dnd-builder_&_table]:overflow-x-auto tw:[.page_.dnd-builder_&_table]:[border-collapse:collapse] tw:[.page_.dnd-builder_&_:where(td,th)]:[border:1px_solid_var(--dnd-border)] tw:[.page_.dnd-builder_&_:where(td,th)]:p-[4px_8px]">
              {material.markdown.trim() ? (
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {material.markdown}
                </ReactMarkdown>
              ) : (
                <p className="dnd-muted">Документ пустой.</p>
              )}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}

// ───────────── Урок ─────────────
const editorFieldClass =
  'tw:w-full tw:min-w-0 tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:px-[10px] tw:py-[8px] tw:text-[14px]! tw:leading-snug! tw:text-inherit tw:[font-family:inherit] tw:focus:border-(--dnd-accent-ink)';

function EditorFields({
  kind,
  form,
}: {
  kind: 'модуля' | 'урока';
  form: ReturnType<typeof useEntityForm>;
}) {
  const { values, change } = form;
  return (
    <>
      <PanelField label={`Название ${kind}`} required>
        <input
          value={values.title}
          onChange={change('title')}
          maxLength={200}
          required
        />
      </PanelField>
      <PanelField label="Описание" required>
        <textarea
          className="tw:resize-y"
          rows={2}
          value={values.description}
          onChange={change('description')}
          required
        />
      </PanelField>
      <PanelField label="Цели обучения">
        <textarea
          className="tw:resize-y"
          rows={1}
          placeholder="Каждая цель с новой строки"
          value={values.learningObjectives}
          onChange={change('learningObjectives')}
        />
      </PanelField>
    </>
  );
}

function EditorFooter({
  formId,
  itemId,
  dirty,
  valid,
  onCancel,
  children,
}: {
  formId: string;
  itemId: string;
  dirty: boolean;
  valid: boolean;
  onCancel: () => void;
  children?: ReactNode;
}) {
  const status = useDndCourseStore((state) => state.saveStatus[itemId]);
  const error = useDndCourseStore((state) => state.saveErrors[itemId]);
  const busy = useDndCourseStore((state) => Boolean(state.pending[itemId]));
  return (
    <>
      <button
        type="button"
        className="dnd-btn dnd-btn--ghost dnd-btn--sm"
        disabled={busy}
        onClick={onCancel}
      >
        {dirty ? 'Отмена' : 'Закрыть'}
      </button>
      {children}
      <button
        type="submit"
        form={formId}
        className="dnd-btn dnd-btn--accent dnd-btn--sm"
        disabled={busy || !dirty || !valid}
        aria-busy={busy}
      >
        {busy ? <Spinner size={14} /> : <Icon name="check" size={15} />}
        {busy ? 'Сохраняем…' : 'Сохранить'}
      </button>
      {error ? (
        <p
          role="alert"
          className="tw:m-0 tw:basis-full tw:text-[12px]! tw:text-(--dnd-error)"
        >
          {error}
        </p>
      ) : status === 'saved' ? (
        <SaveIndicator status={status} />
      ) : null}
    </>
  );
}

function ModuleEditor({
  module,
  onClose,
}: {
  module: DndModule;
  onClose: () => void;
}) {
  const key = nodeId.module(module.id);
  const formId = useId();
  const form = useEntityForm(key, 'module', module);
  const save = useDndCourseStore((state) => state.saveModuleMeta);
  const reset = useDndCourseStore((state) => state.resetForm);
  const open = useDndCourseStore((state) => state.openInspector);
  const busy = useDndCourseStore((state) =>
    Boolean(state.pending[key] || state.pending[`order:${module.id}`]),
  );
  const lessons = useDndCourseStore(
    useShallow((state) =>
      module.lessonIds
        .map((id) => state.lessons.find((item) => item.id === id))
        .filter((item): item is DndLesson => Boolean(item)),
    ),
  );
  const position = useDndCourseStore(
    (state) =>
      1 + state.modules.filter((item) => item.order < module.order).length,
  );
  const total = useDndCourseStore((state) => state.modules.length);
  const valid = Boolean(
    form.values.title.trim() && form.values.description.trim(),
  );

  return (
    <Modal
      placement="workspace"
      icon="module"
      dimBackdrop={false}
      title="Настройки модуля"
      description={`Модуль ${position} из ${total} · ${countLabel(lessons.length, WORDS.lesson)}`}
      onClose={onClose}
      closeDisabled={busy}
      initialFocusSelector="input"
      footer={
        <EditorFooter
          formId={formId}
          itemId={key}
          dirty={form.dirty}
          valid={valid}
          onCancel={() => {
            reset(key);
            onClose();
          }}
        />
      }
    >
      <form
        id={formId}
        className="tw:grid tw:gap-[10px]"
        onSubmit={(event) => {
          event.preventDefault();
          if (form.dirty && valid && !busy) void save(module.id);
        }}
      >
        <EditorFields kind="модуля" form={form} />
      </form>
      <section
        className="tw:mt-[14px] tw:grid tw:gap-[8px]"
        aria-label="Уроки модуля"
      >
        <h3 className="tw:m-0 tw:flex tw:items-center tw:gap-[6px] tw:text-[14px]! tw:font-extrabold">
          Уроки <span className="dnd-order-num">{lessons.length}</span>
        </h3>
        {lessons.length ? (
          <CompositionList
            items={lessons.map((lesson) => ({
              id: lesson.id,
              title: lesson.title,
              detail: countLabel(getLessonBlocks(lesson).length, WORDS.block),
            }))}
            icon="lesson"
            dragWholeRow
            disabled={busy}
            onOpen={(id) => open(nodeId.lesson(id), 'content')}
            onMove={(id, index) => {
              const currentIndex = module.lessonIds.indexOf(id);
              requestLessonTransfer(
                id,
                module.id,
                index + (index > currentIndex ? 1 : 0),
              );
            }}
          />
        ) : (
          <p className="tw:m-0 tw:rounded-[8px] tw:border tw:border-dashed tw:border-(--dnd-border) tw:px-[10px] tw:py-[8px] tw:text-[13px]! tw:text-(--dnd-muted)">
            В модуле пока нет уроков.
          </p>
        )}
        <p className="tw:m-0 tw:rounded-[8px] tw:bg-(--dnd-panel-2) tw:p-[8px_10px] tw:text-[12px]! tw:text-(--dnd-muted)">
          {lessons.length > 1
            ? 'Перетащите строки, чтобы изменить порядок уроков.'
            : 'Добавляйте уроки перетаскиванием на полотне.'}
        </p>
      </section>
    </Modal>
  );
}

function LessonMaterials({ lesson }: { lesson: DndLesson }) {
  const key = nodeId.lesson(lesson.id);
  const [picked, setPicked] = useState('');
  const materials = useDndCourseStore((state) => state.materials);
  const pending = useDndCourseStore((state) => Boolean(state.pending[key]));
  const { requestDelete, pickFiles } = useDndActions();
  const retryMaterial = useDndCourseStore((state) => state.retryMaterial);
  const deleteMaterial = useDndCourseStore((state) => state.deleteMaterial);
  const attached = materials.filter(
    (item) =>
      item.lessonId === lesson.id || item.attachToLessonId === lesson.id,
  );
  const available = materials.filter(
    (item) => isFreeMaterial(item) && item.status === 'ready',
  );

  return (
    <section className="tw:grid tw:gap-[8px]" aria-label="Материалы урока">
      <div className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[8px]">
        <h3 className="tw:m-0 tw:flex tw:items-center tw:gap-[6px] tw:text-[14px]! tw:font-extrabold">
          Материалы <span className="dnd-order-num">{attached.length}</span>
        </h3>
        <button
          type="button"
          className="dnd-btn dnd-btn--ghost dnd-btn--sm"
          onClick={() => pickFiles({ attachToLessonId: lesson.id })}
          disabled={
            pending || getLessonBlocks(lesson).length >= MAX_CONTENT_BLOCKS
          }
        >
          <Icon name="upload" size={14} /> Загрузить материал
        </button>
      </div>
      {attached.length ? (
        <ul className="tw:m-0 tw:grid tw:list-none tw:gap-[6px] tw:p-0">
          {attached.map((item) => (
            <li
              key={item.id}
              className="tw:grid tw:min-w-0 tw:grid-cols-[auto_minmax(0,1fr)] tw:items-center tw:gap-[8px] tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:p-[8px] tw:text-[13px]!"
            >
              <Icon name="file" size={16} />
              <span className="tw:truncate" data-tip={item.fileName}>
                {item.fileName}
              </span>
              {item.attachToLessonId === lesson.id && (
                <div className="tw:col-start-2 tw:flex tw:flex-wrap tw:items-center tw:gap-[8px]">
                  {item.status === 'uploading' ? (
                    <span
                      className="tw:flex tw:items-center tw:gap-[6px]"
                      role="status"
                    >
                      <Spinner size={14} /> Обрабатываем файл…
                    </span>
                  ) : (
                    <>
                      {item.error && (
                        <span className="tw:w-full tw:text-(--dnd-error)">
                          {item.error}
                        </span>
                      )}
                      <button
                        type="button"
                        className="dnd-btn dnd-btn--ghost dnd-btn--sm"
                        disabled={pending}
                        onClick={() => {
                          if (item.status === 'ready') {
                            void useDndCourseStore
                              .getState()
                              .addMaterialsToLesson(lesson.id, [item.id]);
                          } else if (item.tooBig || !retryMaterial(item.id)) {
                            pickFiles({ replaceMaterialId: item.id });
                          }
                        }}
                      >
                        {item.status === 'ready'
                          ? 'Добавить в урок'
                          : item.tooBig || !hasFile(item.id)
                            ? 'Выбрать файл'
                            : 'Повторить загрузку'}
                      </button>
                      <button
                        type="button"
                        className="dnd-btn dnd-btn--ghost dnd-btn--sm"
                        disabled={pending}
                        onClick={() => deleteMaterial(item.id)}
                      >
                        Убрать файл
                      </button>
                    </>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="tw:m-0 tw:text-[13px]! tw:text-(--dnd-muted)">
          К уроку пока не прикреплены материалы.
        </p>
      )}
      <div className="tw:grid tw:gap-[8px] tw:rounded-[8px] tw:border tw:border-dashed tw:border-(--dnd-border-strong) tw:p-[10px]">
        <p className="tw:m-0 tw:text-[13px]! tw:text-(--dnd-muted)">
          Готовый материал с полотна можно выбрать здесь или перетащить на
          карточку урока.
        </p>
        {available.length ? (
          <div className="tw:flex tw:items-center tw:gap-[8px]">
            <select
              className={editorFieldClass}
              aria-label="Выбрать материал"
              value={picked}
              onChange={(event) => setPicked(event.target.value)}
              disabled={pending}
            >
              <option value="">Выбрать материал</option>
              {available.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.fileName}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm"
              disabled={
                !picked ||
                !available.some((item) => item.id === picked) ||
                pending
              }
              onClick={() => requestMaterialAttach(picked, lesson.id)}
            >
              <Icon name="plus" size={14} /> Добавить
            </button>
          </div>
        ) : null}
      </div>
      <p className="tw:m-0 tw:text-[12px]! tw:text-(--dnd-muted)">
        {getLessonBlocks(lesson).length} из {MAX_CONTENT_BLOCKS} блоков в уроке
      </p>
      <button
        type="button"
        className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:justify-self-start tw:text-(--dnd-error)!"
        onClick={() => requestDelete(key)}
        disabled={pending}
      >
        <Icon name="trash" size={15} /> Удалить урок
      </button>
    </section>
  );
}

function LessonContent({
  lesson,
  aiPanelHost,
  tutorialAiOpen,
}: {
  lesson: DndLesson;
  aiPanelHost: HTMLElement | null;
  tutorialAiOpen?: boolean;
}) {
  const key = nodeId.lesson(lesson.id) + ':content';
  const courseId = useDndCourseStore((state) => state.course?.id ?? '');
  const pending = useDndCourseStore((state) =>
    Boolean(state.pending[nodeId.lesson(lesson.id)]),
  );
  const saveStatus = useDndCourseStore((state) => state.saveStatus[key]);
  const saveError = useDndCourseStore((state) => state.saveErrors[key]);
  const edit = useDndCourseStore((state) => state.setLessonContent);
  const retry = useDndCourseStore((state) => state.saveLessonContentNow);
  return (
    <section
      className="tw:grid tw:min-w-0 tw:gap-[10px]"
      aria-label="Содержание урока"
    >
      <div className="tw:flex tw:flex-wrap tw:items-center tw:gap-[8px]">
        <SaveIndicator status={saveStatus || 'saved'} error={saveError} />
        <span className="tw:text-[12px] tw:text-(--dnd-muted)">
          {getLessonBlocks(lesson).length} из {MAX_CONTENT_BLOCKS} блоков
        </span>
      </div>
      {saveStatus === 'error' ? (
        <div
          role="alert"
          className="tw:flex tw:flex-wrap tw:items-center tw:gap-[8px] tw:text-[13px] tw:text-(--dnd-error)"
        >
          {saveError}
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost dnd-btn--sm"
            onClick={() => void retry(lesson.id)}
          >
            Повторить
          </button>
        </div>
      ) : null}
      <fieldset
        disabled={pending}
        className="tw:m-0 tw:min-w-0 tw:border-0 tw:p-0"
      >
        <LessonContentEditor
          key={`${lesson.id}:${lesson.materialIds.length}`}
          courseId={courseId}
          lesson={{
            id: lesson.id,
            contentBlocks: getLessonBlocks(lesson),
            markdown: '',
          }}
          onChange={(changes) => edit(lesson.id, changes.contentBlocks || [])}
          contentLabel="Теория"
          blocksLabel="Блоки урока"
          allowEmptyLesson
          showInsertControls="after-last"
          floatingAiEditor
          aiPanelHost={aiPanelHost}
          tutorialAiOpen={tutorialAiOpen}
        />
      </fieldset>
    </section>
  );
}

function LessonEditor({
  lesson,
  tab,
  onClose,
  tutorialAiOpen,
}: {
  lesson: DndLesson;
  tab: string;
  onClose: () => void;
  tutorialAiOpen?: boolean;
}) {
  const key = nodeId.lesson(lesson.id);
  const formId = useId();
  const form = useEntityForm(key, 'lesson', lesson);
  const save = useDndCourseStore((state) => state.saveLessonMeta);
  const reset = useDndCourseStore((state) => state.resetForm);
  const busy = useDndCourseStore((state) => Boolean(state.pending[key]));
  const modules = useDndCourseStore((state) => state.modules);
  const parent = modules.find((item) => item.lessonIds.includes(lesson.id));
  const [moveOpen, setMoveOpen] = useState(false);
  const [destination, setDestination] = useState('');
  const [aiPanelHost, setAiPanelHost] = useState<HTMLDivElement | null>(null);
  const valid = Boolean(
    form.values.title.trim() && form.values.description.trim(),
  );
  const context = parent
    ? `${parent.title} · урок ${parent.lessonIds.indexOf(lesson.id) + 1}`
    : 'Урок без модуля';
  const candidates = modules.filter((item) => item.id !== parent?.id);

  return (
    <Modal
      placement="workspace"
      icon="lesson"
      title="Редактор урока"
      className="dnd-lesson-editor"
      description={context}
      onClose={onClose}
      closeDisabled={busy}
      size="editor"
      dimBackdrop={false}
      chatHostRef={setAiPanelHost}
      initialFocusSelector={tab === 'main' ? 'input' : undefined}
      footer={
        tab === 'main' ? (
          <EditorFooter
            formId={formId}
            itemId={key}
            dirty={form.dirty}
            valid={valid}
            onCancel={() => {
              reset(key);
              onClose();
            }}
          >
            {parent || candidates.length ? (
              <button
                type="button"
                className="dnd-btn dnd-btn--ghost dnd-btn--sm"
                aria-expanded={moveOpen}
                onClick={() => setMoveOpen(!moveOpen)}
                disabled={busy}
              >
                <Icon name="arrowRight" size={15} /> Переместить
              </button>
            ) : null}
          </EditorFooter>
        ) : null
      }
    >
      <PanelTabs type="lesson" tab={tab} />
      {tab === 'main' ? (
        <>
          <form
            id={formId}
            className="tw:grid tw:gap-[10px]"
            onSubmit={(event) => {
              event.preventDefault();
              if (form.dirty && valid && !busy) void save(lesson.id);
            }}
          >
            <EditorFields kind="урока" form={form} />
            <PanelField label="Длительность, минут">
              <input
                type="number"
                min={1}
                max={600}
                value={form.values.estimatedTimeMinutes}
                onChange={form.change('estimatedTimeMinutes')}
              />
            </PanelField>
          </form>
          {moveOpen ? (
            <div className="tw:mt-[12px] tw:flex tw:items-center tw:gap-[8px]">
              <select
                aria-label="Куда переместить урок"
                className={editorFieldClass}
                value={destination}
                onChange={(event) => setDestination(event.target.value)}
              >
                <option value="">Выберите модуль</option>
                {parent ? <option value="free">Уроки без модуля</option> : null}
                {candidates.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="dnd-btn dnd-btn--accent dnd-btn--sm"
                disabled={busy || !destination}
                onClick={() => {
                  if (destination === 'free') requestLessonParking(lesson.id);
                  else requestLessonTransfer(lesson.id, destination);
                  setDestination('');
                }}
              >
                Перенести
              </button>
            </div>
          ) : null}
        </>
      ) : tab === 'materials' ? (
        <LessonMaterials lesson={lesson} />
      ) : (
        <LessonContent
          lesson={lesson}
          aiPanelHost={aiPanelHost}
          tutorialAiOpen={tutorialAiOpen}
        />
      )}
    </Modal>
  );
}

function CourseSettings({
  course,
  tab,
  onClose,
}: {
  course: DndCourse;
  tab: string;
  onClose: () => void;
}) {
  const formId = useId();
  const form = useEntityForm('course', 'course', course);
  const save = useDndCourseStore((state) => state.saveCourse);
  const reset = useDndCourseStore((state) => state.resetForm);
  const stats = useDndCourseStore(useShallow(getStats));
  const progress = useDndCourseStore((state) => getProgress(state).percent);
  const busy = useDndCourseStore((state) => Boolean(state.pending.course));
  const openFinish = useDndCourseStore((state) => state.openFinish);
  const valid = Boolean(
    form.values.title.trim() && form.values.description.trim(),
  );
  const rows = [
    ['Материалы', stats.materials],
    ['Уроки', stats.lessons],
    ['Модули', stats.modules],
    ['Уроки без модуля', stats.unassignedLessons],
  ] as const;
  return (
    <Modal
      placement="workspace"
      icon="course"
      title="Настройки курса"
      dimBackdrop={false}
      description={course.title}
      onClose={onClose}
      closeDisabled={busy}
      footer={
        tab === 'main' ? (
          <EditorFooter
            formId={formId}
            itemId="course"
            dirty={form.dirty}
            valid={valid}
            onCancel={() => {
              reset('course');
              onClose();
            }}
          />
        ) : (
          <button
            type="button"
            className="dnd-btn dnd-btn--accent dnd-btn--sm"
            onClick={() => {
              onClose();
              openFinish();
            }}
          >
            <Icon name="flag" size={16} /> Итоговая проверка
          </button>
        )
      }
    >
      <PanelTabs type="course" tab={tab} />
      {tab === 'summary' ? (
        <div className="tw:grid tw:gap-[12px]">
          <dl className="tw:m-0 tw:grid tw:grid-cols-2 tw:gap-[8px]">
            {rows.map(([label, value]) => (
              <div
                key={label}
                className="tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:p-[10px]"
              >
                <dt className="tw:text-[12px]! tw:text-(--dnd-muted)">
                  {label}
                </dt>
                <dd className="tw:m-0 tw:text-[18px]! tw:font-extrabold">
                  {value}
                </dd>
              </div>
            ))}
          </dl>
          <div className="tw:flex tw:items-center tw:gap-[10px]">
            <progress
              className="tw:min-w-0 tw:flex-1 tw:accent-(--dnd-accent)"
              value={progress}
              max={100}
              aria-label="Готовность курса"
            />
            <strong>{progress}%</strong>
          </div>
        </div>
      ) : (
        <form
          id={formId}
          className="tw:grid tw:gap-[10px]"
          onSubmit={(event) => {
            event.preventDefault();
            if (form.dirty && valid && !busy) void save();
          }}
        >
          <PanelField label="Название курса" required>
            <input
              value={form.values.title}
              onChange={form.change('title')}
              maxLength={200}
              required
            />
          </PanelField>
          <PanelField label="Описание" required>
            <textarea
              className="tw:resize-y"
              rows={2}
              value={form.values.description}
              onChange={form.change('description')}
              required
            />
          </PanelField>
          <PanelField label="Сложность">
            <select
              value={form.values.difficulty}
              onChange={form.change('difficulty')}
            >
              {DIFFICULTY_OPTIONS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </PanelField>
          <PanelField label="Теги" hint="Через запятую">
            <input value={form.values.tags} onChange={form.change('tags')} />
          </PanelField>
        </form>
      )}
    </Modal>
  );
}

function PanelTabs({
  type,
  tab,
}: {
  type: 'lesson' | 'course' | 'material';
  tab: string;
}) {
  const changeTab = useDndCourseStore((state) => state.setInspectorTab);
  const tabs = TABS[type];
  return (
    <nav
      aria-label="Разделы панели"
      className="tw:mb-[12px] tw:flex tw:flex-wrap tw:gap-[4px] tw:rounded-[9px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel-2) tw:p-[3px]"
    >
      {tabs.map((item) => (
        <button
          key={item.id}
          type="button"
          className={`tw:flex-1 tw:cursor-pointer tw:rounded-[7px] tw:border-0 tw:px-[9px] tw:py-[6px] tw:text-[13px]! tw:font-semibold ${tab === item.id ? 'tw:bg-(--dnd-node) tw:text-(--dnd-heading)' : 'tw:bg-transparent tw:text-(--dnd-muted) tw:hover:text-(--dnd-text)'}`}
          aria-pressed={tab === item.id}
          onClick={() => changeTab(item.id)}
        >
          {item.label}
        </button>
      ))}
    </nav>
  );
}

export function SettingsPanel({
  tutorialAiOpen,
}: {
  tutorialAiOpen?: boolean;
}) {
  const active = useDndCourseStore((state) => state.activeNodeId);
  const inspector = useDndCourseStore((state) => state.inspector);
  const close = useDndCourseStore((state) => state.closeInspector);
  const { type, entityId } = parseNodeId(active);
  const course = useDndCourseStore((state) => state.course);
  const lesson = useDndCourseStore((state) =>
    type === 'lesson'
      ? state.lessons.find((item) => item.id === entityId)
      : undefined,
  );
  const module = useDndCourseStore((state) =>
    type === 'module'
      ? state.modules.find((item) => item.id === entityId)
      : undefined,
  );
  const material = useDndCourseStore((state) =>
    type === 'material'
      ? state.materials.find((item) => item.id === entityId)
      : undefined,
  );

  if (!inspector.open) return null;
  if (module)
    return <ModuleEditor key={module.id} module={module} onClose={close} />;
  if (lesson) {
    const tab = TABS.lesson.some((item) => item.id === inspector.tab)
      ? (inspector.tab ?? 'main')
      : 'main';
    return (
      <LessonEditor
        key={lesson.id}
        lesson={lesson}
        tab={tab}
        onClose={close}
        tutorialAiOpen={tutorialAiOpen}
      />
    );
  }
  if (type !== 'course' && type !== 'material') return null;
  if ((type === 'course' && !course) || (type === 'material' && !material))
    return null;

  const tabs = TABS[type];
  const tab = tabs.find((item) => item.id === inspector.tab)?.id ?? tabs[0].id;
  if (type === 'course' && course)
    return (
      <CourseSettings
        key={course.id}
        course={course}
        tab={tab}
        onClose={close}
      />
    );
  if (!material) return null;
  return (
    <Modal
      key={active}
      placement="workspace"
      icon="file"
      title="Материал курса"
      description={material.fileName}
      onClose={close}
    >
      <PanelTabs type="material" tab={tab} />
      <MaterialInspector material={material} tab={tab} />
    </Modal>
  );
}
