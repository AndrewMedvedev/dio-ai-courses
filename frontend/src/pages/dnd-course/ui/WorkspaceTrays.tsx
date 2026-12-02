import {
  useEffect,
  useRef,
  useState,
  type ComponentPropsWithoutRef,
  type DragEvent,
  type ReactNode,
} from 'react';
import { useShallow } from 'zustand/react/shallow';
import {
  DRAG_MIME,
  FREE_LESSONS_DROP_TARGET,
  MAX_FILE_SIZE_LABEL,
} from '../config/constants';
import { freeLessons } from '../lib/assembly';
import {
  countLabel,
  formatBytes,
  getFileKind,
  nodeId,
  WORDS,
} from '../lib/helpers';
import { useDndCourseStore } from '../model/store';
import type { AssemblyCard } from '../model/types';
import {
  openAssembly,
  openLessonAssembly,
  requestLessonParking,
} from './assembly-actions';
import { useDndActions } from './dnd-actions';
import { Icon } from './icons';

const trayStyle =
  'tw:@container/tray tw:grid tw:min-w-0 tw:content-start tw:gap-[8px] tw:rounded-[15px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:p-[11px_13px] tw:[box-shadow:var(--dnd-shadow)] tw:max-700:p-[8px_10px]';

export function FirstMaterial() {
  const { pickFiles } = useDndActions();
  return (
    <section className="tw:mx-auto tw:grid tw:w-[min(100%,590px)] tw:justify-items-center tw:gap-[12px] tw:rounded-[20px] tw:border tw:border-dashed tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:p-[clamp(16px,3vw,40px)] tw:text-center tw:[box-shadow:var(--dnd-shadow)]">
      <span className="tw:grid tw:size-[60px] tw:place-items-center tw:rounded-[15px] tw:bg-(--dnd-accent-soft) tw:text-(--dnd-accent-ink) tw:max-700:size-[44px]">
        <Icon name="file" size={28} />
      </span>
      <h2 className="tw:m-0 tw:text-[clamp(18px,2.1vw,26px)]! tw:leading-snug! tw:font-extrabold tw:text-(--dnd-heading)">
        Загрузите первый материал
      </h2>
      <p className="tw:m-0 tw:text-[14px]! tw:leading-relaxed! tw:text-(--dnd-muted)">
        Добавьте документ с теорией, примерами или заданием.
      </p>
      <button
        type="button"
        className="dnd-btn dnd-btn--accent tw:mt-[4px]"
        onClick={() => pickFiles()}
      >
        <Icon name="upload" size={16} /> Загрузить материал
      </button>
      <small className="tw:text-[12px]! tw:text-(--dnd-muted)">
        До {MAX_FILE_SIZE_LABEL} на файл · можно перетащить с компьютера
      </small>
    </section>
  );
}

interface Card extends AssemblyCard {
  title: string;
  detail: string;
  busy?: boolean;
}

function Tray({
  title,
  icon,
  count,
  children,
  action,
  help,
  active = false,
  ...sectionProps
}: ComponentPropsWithoutRef<'section'> & {
  title: string;
  icon: string;
  count: number;
  children: ReactNode;
  action?: ReactNode;
  help: string;
  active?: boolean;
}) {
  return (
    <section
      {...sectionProps}
      className={
        trayStyle +
        (active
          ? ' tw:border-(--dnd-accent-ink)! tw:bg-(--dnd-accent-soft)!'
          : '')
      }
      aria-label={title}
    >
      <header className="tw:flex tw:min-h-[32px] tw:min-w-0 tw:flex-wrap tw:items-center tw:justify-between tw:gap-[6px]">
        <h3 className="tw:m-0 tw:flex tw:min-w-0 tw:items-center tw:gap-[8px] tw:text-[15px]! tw:leading-snug! tw:font-extrabold tw:max-700:text-[14px]!">
          <span className="tw:grid tw:size-[26px] tw:shrink-0 tw:place-items-center tw:rounded-[7px] tw:bg-(--dnd-accent-soft) tw:text-(--dnd-accent-ink)">
            <Icon name={icon} size={15} />
          </span>
          <span className="tw:min-w-0">{title}</span>
          <span className="tw:shrink-0 tw:rounded-full tw:border tw:border-solid tw:border-(--dnd-border) tw:px-[6px] tw:text-[11px] tw:text-(--dnd-muted)">
            {count}
          </span>
        </h3>
        {action}
      </header>
      <div className="nowheel tw:flex tw:min-w-0 tw:gap-[7px] tw:overflow-x-auto tw:py-[2px]">
        {children}
      </div>
      <p className="tw:m-0 tw:text-[12px]! tw:leading-snug! tw:text-(--dnd-muted)">
        {help}
      </p>
    </section>
  );
}

function EmptyTray({ children }: { children: ReactNode }) {
  return (
    <div className="tw:flex tw:min-h-[53px] tw:w-full tw:items-center tw:rounded-[9px] tw:border tw:border-dashed tw:border-(--dnd-border) tw:px-[10px] tw:text-[13px] tw:text-(--dnd-muted)">
      {children}
    </div>
  );
}

export function WorkspaceTrays({
  picked: controlled,
  onPick,
}: {
  picked?: AssemblyCard | null;
  onPick?: (item: AssemblyCard | null) => void;
} = {}) {
  const materials = useDndCourseStore(
    useShallow((state) =>
      state.materials.filter(
        (material) => !material.lessonId && material.status === 'ready',
      ),
    ),
  );
  const lessons = useDndCourseStore(
    useShallow((state) => freeLessons(state.lessons, state.modules)),
  );
  const pending = useDndCourseStore((state) => state.pending);
  const processing = useDndCourseStore((state) =>
    state.materials.some((item) => item.status !== 'ready'),
  );
  const drag = useDndCourseStore((state) => state.dragCard);
  const returnTarget = useDndCourseStore(
    (state) => state.dropHint?.targetId === FREE_LESSONS_DROP_TARGET,
  );
  const modules = useDndCourseStore((state) => state.modules);
  const focusRequest = useDndCourseStore((state) => state.focusRequest);
  const trays = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!focusRequest) return;
    const card = Array.from(
      trays.current?.querySelectorAll<HTMLButtonElement>('[data-dnd-card]') ??
        [],
    ).find((button) => focusRequest.ids.includes(button.dataset.dndCard ?? ''));
    if (card && !useDndCourseStore.getState().materialPicker) card.focus();
  }, [focusRequest]);
  const open = useDndCourseStore((state) => state.openInspector);
  const [localPicked, setLocalPicked] = useState<AssemblyCard | null>(null);
  const picked = onPick ? controlled : localPicked;
  const setPicked = onPick || setLocalPicked;
  const [hover, setHover] = useState<string | null>(null);
  const { pickFiles } = useDndActions();
  const activePicked =
    picked &&
    (picked.kind === 'material' ? materials : lessons).some(
      (item) => item.id === picked.id,
    )
      ? picked
      : null;

  const returning =
    picked?.kind === 'lesson' &&
    modules.some((module) => module.lessonIds.includes(picked.id))
      ? picked
      : null;
  const availableLessons = lessons.filter(
    (lesson) => !pending[nodeId.lesson(lesson.id)],
  );
  const lessonForModule =
    (activePicked?.kind === 'lesson'
      ? availableLessons.find((lesson) => lesson.id === activePicked.id)
      : undefined) ??
    (availableLessons.length === 1 ? availableLessons[0] : undefined);

  function resetDrag() {
    const state = useDndCourseStore.getState();
    state.setDragCard(null);
    if (!state.confirm) state.setDropHint(null);
    setHover(null);
  }

  function take(card: Card) {
    if (activePicked?.kind === card.kind && activePicked.id !== card.id) {
      openAssembly(activePicked, card);
      setPicked(null);
      return;
    }
    const next = activePicked?.id === card.id ? null : card;
    setPicked(next);
    if (next)
      useDndCourseStore
        .getState()
        .announce(
          card.kind === 'lesson'
            ? 'Урок выбран. Его можно добавить в новый или существующий модуль.'
            : 'Материал выбран. Выберите второй материал в этой панели, чтобы собрать урок.',
        );
  }

  function accepts(event: DragEvent, card: Card) {
    const source = useDndCourseStore.getState().dragCard;
    return (
      !card.busy &&
      source?.kind === card.kind &&
      source.id !== card.id &&
      (source.kind !== 'lesson' ||
        !modules.some((module) => module.lessonIds.includes(source.id))) &&
      event.dataTransfer.types.includes(DRAG_MIME)
    );
  }

  function cardView(card: Card) {
    const key = nodeId[card.kind](card.id);
    const origin = drag?.kind === card.kind && drag.id === card.id;
    const target = hover === key;
    const pressed =
      activePicked?.kind === card.kind && activePicked.id === card.id;
    const action = card.kind === 'material' ? 'собрать урок' : 'собрать модуль';
    const highlight = (event: DragEvent) => {
      if (!accepts(event, card)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'move';
      setHover(key);
    };
    return (
      <div
        key={key}
        draggable={!card.busy}
        onDragStart={(event) => {
          event.dataTransfer.setData(DRAG_MIME, key);
          event.dataTransfer.effectAllowed = 'move';
          setPicked(null);
          useDndCourseStore
            .getState()
            .setDragCard({ kind: card.kind, id: card.id });
        }}
        onDragEnd={resetDrag}
        className={
          'tw:flex tw:min-h-[53px] tw:min-w-[min(164px,84%)] tw:flex-[1_0_164px] tw:cursor-grab tw:active:cursor-grabbing tw:select-none tw:items-center tw:gap-[4px] tw:rounded-[9px] tw:border tw:border-solid tw:bg-(--dnd-node) tw:px-[7px] ' +
          (target || pressed
            ? 'tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft)'
            : 'tw:border-(--dnd-border)') +
          (origin ? ' tw:border-dashed tw:opacity-55' : '')
        }
        onDragEnter={highlight}
        onDragOver={highlight}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null))
            setHover(null);
        }}
        onDrop={(event) => {
          if (!accepts(event, card)) return;
          event.preventDefault();
          event.stopPropagation();
          const source = useDndCourseStore.getState().dragCard;
          resetDrag();
          if (source) openAssembly(source, card);
        }}
      >
        <button
          type="button"
          className="tw:flex tw:min-w-0 tw:flex-1 tw:items-center tw:gap-[6px] tw:border-0 tw:bg-transparent tw:px-[3px] tw:py-[4px] tw:text-left tw:text-inherit tw:cursor-grab tw:active:cursor-grabbing"
          onClick={() => take(card)}
          draggable={false}
          aria-pressed={pressed}
          disabled={card.busy}
          data-tip={
            card.kind === 'lesson'
              ? `«${card.title}». Выберите для создания модуля или перетащите урок.`
              : `«${card.title}». Перетащите материал на полотно, чтобы создать урок.`
          }
          data-dnd-card={key}
        >
          <Icon
            name={card.kind === 'material' ? 'file' : 'lesson'}
            size={15}
            className="tw:text-(--dnd-muted)"
          />
          <span className="tw:grid tw:min-w-0 tw:gap-[2px]">
            <strong className="tw:truncate tw:text-[13px]! tw:leading-snug!">
              {card.title}
            </strong>
            <small className="tw:truncate tw:text-[12px]! tw:leading-snug! tw:text-(--dnd-muted)">
              {card.detail}
            </small>
          </span>
        </button>
        {card.kind === 'lesson' ? (
          <button
            type="button"
            className="dnd-icon-btn dnd-icon-btn--sm tw:shrink-0"
            data-tip="Редактировать контент"
            aria-label={'Редактировать контент урока «' + card.title + '»'}
            disabled={card.busy}
            onClick={() => open(key, 'content')}
          >
            <Icon name="edit" size={15} />
          </button>
        ) : null}
        {target ? (
          <span role="status" className="tw:sr-only">
            Отпустите, чтобы {action}.
          </span>
        ) : null}
      </div>
    );
  }

  function showParkingTarget(event: DragEvent) {
    const state = useDndCourseStore.getState();
    const source = state.dragCard;
    if (
      source?.kind !== 'lesson' ||
      !event.dataTransfer.types.includes(DRAG_MIME) ||
      !state.modules.some((module) => module.lessonIds.includes(source.id))
    )
      return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    state.setDropHint({ targetId: FREE_LESSONS_DROP_TARGET, valid: true });
  }

  const materialHelp = hover?.startsWith('material:')
    ? 'Отпустите, чтобы собрать урок.'
    : materials.length > 1
      ? 'Перетащите один материал на другой, чтобы собрать из них урок.'
      : materials.length
        ? 'Нажмите «Создать урок», чтобы использовать этот материал.'
        : 'Загруженные документы появятся здесь после обработки.';
  const lessonHelp = returnTarget
    ? 'Отпустите, чтобы вернуть урок в эту панель.'
    : hover?.startsWith('lesson:')
      ? 'Отпустите, чтобы собрать модуль.'
      : activePicked?.kind === 'lesson'
        ? 'Нажмите «Создать модуль» или перетащите урок в нужный модуль.'
        : lessons.length > 1
          ? 'Соедините уроки перетаскиванием или нажмите «Создать модуль».'
          : lessons.length
            ? 'Из этого урока уже можно создать модуль.'
            : 'Сюда можно перетащить урок из модуля.';

  return (
    <div
      ref={trays}
      className="dnd-workspace-trays tw:grid tw:shrink-0 tw:grid-cols-2 tw:gap-[12px] tw:max-700:grid-cols-1 tw:max-700:gap-[8px]"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && activePicked) {
          event.stopPropagation();
          setPicked(null);
        }
      }}
    >
      <Tray
        title="Неиспользованные материалы"
        icon="file"
        count={materials.length}
        help={materialHelp}
        action={
          <div className="tw:flex tw:flex-wrap tw:gap-[5px]">
            {materials.length ? (
              <button
                type="button"
                className="dnd-btn dnd-btn--accent dnd-btn--sm"
                onClick={() =>
                  openLessonAssembly(
                    materials.length === 1 ? [materials[0].id] : [],
                  )
                }
              >
                <Icon name="plus" size={14} />
                Создать урок
              </button>
            ) : null}
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:shrink-0"
              data-tip="Загрузить материал"
              onClick={() => pickFiles()}
            >
              <Icon name="upload" size={14} />
              <span className="tw:@max-[510px]/tray:sr-only">Загрузить</span>
            </button>
          </div>
        }
      >
        {materials.length ? (
          materials.map((item) =>
            cardView({
              kind: 'material',
              id: item.id,
              title: item.fileName,
              detail: [
                item.fileKind || getFileKind(item.fileName),
                formatBytes(item.size),
              ]
                .filter(Boolean)
                .join(' · '),
            }),
          )
        ) : (
          <EmptyTray>
            {processing
              ? 'Статусы загрузки доступны в «Материалах курса»'
              : 'Здесь появятся готовые материалы без урока'}
          </EmptyTray>
        )}
      </Tray>
      <Tray
        data-dnd-free-lessons="true"
        title="Уроки без модуля"
        icon="lesson"
        count={lessons.length}
        help={lessonHelp}
        active={returnTarget}
        onDragEnter={showParkingTarget}
        onDragOver={showParkingTarget}
        onDragLeave={(event) => {
          if (
            !event.currentTarget.contains(event.relatedTarget as Node | null) &&
            useDndCourseStore.getState().dropHint?.targetId ===
              FREE_LESSONS_DROP_TARGET
          )
            useDndCourseStore.getState().setDropHint(null);
        }}
        onDrop={(event) => {
          const state = useDndCourseStore.getState();
          const item = state.dragCard;
          if (
            item?.kind !== 'lesson' ||
            !event.dataTransfer.types.includes(DRAG_MIME)
          )
            return;
          event.preventDefault();
          resetDrag();
          requestLessonParking(item.id);
        }}
        action={
          returning ? (
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm"
              onClick={() => {
                requestLessonParking(returning.id);
                setPicked(null);
              }}
            >
              Вернуть урок
            </button>
          ) : availableLessons.length ? (
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:shrink-0"
              data-tip="Собрать модуль из одного или нескольких уроков"
              onClick={() => {
                useDndCourseStore
                  .getState()
                  .openModuleDialog(
                    lessonForModule ? [lessonForModule.id] : [],
                  );
                setPicked(null);
              }}
            >
              <Icon name="plus" size={14} />
              Создать модуль
            </button>
          ) : null
        }
      >
        {lessons.length ? (
          lessons.map((item) =>
            cardView({
              kind: 'lesson',
              id: item.id,
              title: item.title,
              busy: Boolean(pending[nodeId.lesson(item.id)]),
              detail:
                item.moduleId && !item.isLocal
                  ? 'Отложен в черновике'
                  : item.materialIds.length
                    ? countLabel(item.materialIds.length, WORDS.material)
                    : 'Черновик',
            }),
          )
        ) : (
          <EmptyTray>Созданные уроки появятся здесь</EmptyTray>
        )}
      </Tray>
    </div>
  );
}
