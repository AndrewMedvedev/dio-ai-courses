import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { Icon, Spinner } from './icons';
import { useDndCourseStore } from '../model/store';
import type { SaveStatus } from '../model/types';

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function PanelField({
  label,
  hint,
  required,
  children,
}: {
  label: string;
  hint?: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="tw:grid tw:min-w-0 tw:gap-[3px] tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:px-[10px] tw:py-[7px] tw:focus-within:border-(--dnd-accent-ink) tw:[&_:is(input,textarea,select)]:w-full tw:[&_:is(input,textarea,select)]:min-w-0 tw:[&_:is(input,textarea,select)]:border-0 tw:[&_:is(input,textarea,select)]:bg-transparent tw:[&_:is(input,textarea,select)]:p-0 tw:[&_:is(input,textarea,select)]:text-[14px]! tw:[&_:is(input,textarea,select)]:leading-snug! tw:[&_:is(input,textarea,select)]:text-(--dnd-text) tw:[&_:is(input,textarea,select)]:outline-none!">
      <span className="tw:text-[12px] tw:font-bold tw:text-(--dnd-muted)">
        {label} {required ? <span aria-hidden="true">*</span> : null}
      </span>
      {children}
      {hint ? (
        <small className="tw:text-[12px]! tw:text-(--dnd-muted)">{hint}</small>
      ) : null}
    </label>
  );
}

/** Модальное окно с клавиатурной навигацией и возвратом фокуса. */
export function Modal({
  title,
  description,
  onClose,
  closeDisabled = false,
  children,
  footer,
  size = 'md',
  className = '',
  initialFocusSelector,
  placement = 'center',
  dimBackdrop = true,
  icon,
  chatHostRef,
}: {
  title: ReactNode;
  description?: ReactNode;
  onClose?: () => void;
  closeDisabled?: boolean;
  children?: ReactNode;
  footer?: ReactNode;
  size?: 'sm' | 'md' | 'editor';
  className?: string;
  initialFocusSelector?: string;
  placement?: 'center' | 'workspace';
  dimBackdrop?: boolean;
  icon?: string;
  chatHostRef?: (element: HTMLDivElement | null) => void;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const [dimensions, setDimensions] = useState<{
    width?: number;
    height?: number;
  }>({});
  const resizeStart = useRef<{
    x: number;
    y: number;
    width: number;
    height: number;
  } | null>(null);
  const titleId = useId();
  const descriptionId = useId();
  const closeRef = useRef(onClose);
  const closeDisabledRef = useRef(closeDisabled);
  closeRef.current = onClose;
  closeDisabledRef.current = closeDisabled;

  useEffect(() => {
    const returnTo = document.activeElement as HTMLElement | null;
    const dialog = dialogRef.current;
    const first =
      (initialFocusSelector &&
        dialog?.querySelector<HTMLElement>(initialFocusSelector)) ||
      dialog?.querySelector<HTMLElement>(FOCUSABLE);
    (first || dialog)?.focus({ preventScroll: true });

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        if (!closeDisabledRef.current) closeRef.current?.();
        return;
      }
      if (event.key !== 'Tab' || !dialog) return;
      const items = [...dialog.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
        (item) => item.offsetParent !== null,
      );
      if (!items.length) return;
      const firstItem = items[0];
      const lastItem = items[items.length - 1];
      if (event.shiftKey && document.activeElement === firstItem) {
        event.preventDefault();
        lastItem.focus();
      } else if (!event.shiftKey && document.activeElement === lastItem) {
        event.preventDefault();
        firstItem.focus();
      }
    };
    dialog?.addEventListener('keydown', onKeyDown);
    return () => {
      dialog?.removeEventListener('keydown', onKeyDown);
      if (returnTo?.isConnected) returnTo.focus({ preventScroll: true });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const workspace = placement === 'workspace';
  const editor = size === 'editor';
  const editorSize = (dialog: HTMLDivElement, axis: 'width' | 'height') => {
    const size = dialog.getBoundingClientRect()[axis];
    if (axis === 'height') return size;
    const chatWidth = getComputedStyle(dialog).getPropertyValue(
      '--editor-chat-width',
    );
    return size - (Number.parseFloat(chatWidth) || 0);
  };

  const resizeEditor = (axis: 'width' | 'height', value: number) => {
    setDimensions((previous) => ({
      ...previous,
      [axis]: Math.max(axis === 'width' ? 420 : 260, value),
    }));
  };

  const startResize = (event: ReactPointerEvent<HTMLElement>) => {
    if (event.button !== 0 || !event.isPrimary || !dialogRef.current) return;
    resizeStart.current = {
      x: event.clientX,
      y: event.clientY,
      width: editorSize(dialogRef.current, 'width'),
      height: editorSize(dialogRef.current, 'height'),
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const moveResize = (
    event: ReactPointerEvent<HTMLElement>,
    axis: 'width' | 'height' | 'both',
  ) => {
    const start = resizeStart.current;
    if (!start || !event.currentTarget.hasPointerCapture(event.pointerId))
      return;
    if (axis !== 'height')
      resizeEditor('width', start.width + start.x - event.clientX);
    if (axis !== 'width')
      resizeEditor('height', start.height + start.y - event.clientY);
  };

  const resizeWithKeyboard = (
    event: ReactKeyboardEvent<HTMLButtonElement>,
    axis: 'width' | 'height',
  ) => {
    const { key } = event;
    const grow = axis === 'width' ? 'ArrowLeft' : 'ArrowUp';
    const shrink = axis === 'width' ? 'ArrowRight' : 'ArrowDown';
    if ((key !== grow && key !== shrink) || !dialogRef.current) return;
    event.preventDefault();
    const delta = event.shiftKey ? 48 : 16;
    resizeEditor(
      axis,
      editorSize(dialogRef.current, axis) + (key === grow ? delta : -delta),
    );
  };

  const position = editor
    ? 'tw:fixed tw:top-(--app-header-height) tw:right-0 tw:bottom-0 tw:left-[var(--app-navigation-width,0px)] tw:z-[35] tw:grid-cols-[minmax(0,1fr)] tw:grid-rows-[minmax(0,1fr)] tw:items-end tw:justify-items-end tw:pr-[16px] tw:pb-[16px] tw:transition-[left] tw:duration-200 tw:ease-in-out tw:motion-reduce:transition-none tw:[.is-dnd-fullscreen_&]:top-0 tw:[.is-dnd-fullscreen_&]:left-0 tw:max-767:pr-0 tw:max-767:pb-0'
    : workspace
      ? 'tw:absolute tw:inset-0 tw:z-[35] tw:items-stretch tw:justify-items-end tw:p-[3px_8px_8px] tw:max-767:fixed tw:max-767:items-end tw:max-767:justify-items-stretch tw:max-767:p-0 tw:[@media(min-width:768px)_and_(max-height:730px)]:fixed tw:[@media(min-width:768px)_and_(max-height:730px)]:items-center tw:[@media(min-width:768px)_and_(max-height:730px)]:p-[16px]'
      : 'tw:fixed tw:inset-0 tw:z-[1000] tw:place-items-center tw:p-[16px] tw:max-767:items-end tw:max-767:justify-items-stretch tw:max-767:p-0';
  const backdrop = editor
    ? 'tw:bg-black/20'
    : workspace
      ? 'tw:bg-black/10 tw:dark:bg-black/20'
      : 'tw:bg-black/45';
  const width = editor
    ? 'tw:relative tw:[--editor-chat-width:0px] tw:w-[min(calc(var(--editor-width,1040px)+var(--editor-chat-width)),100%)] tw:max-w-full tw:has-[.ai-chat-panel]:grid tw:has-[.ai-chat-panel]:grid-rows-[minmax(0,3fr)_minmax(0,2fr)] tw:min-1180:has-[.ai-chat-panel]:[--editor-chat-width:380px] tw:min-1180:has-[.ai-chat-panel]:grid-cols-[minmax(0,min(var(--editor-chat-width),34%))_minmax(0,1fr)] tw:min-1180:has-[.ai-chat-panel]:grid-rows-[minmax(0,1fr)]'
    : workspace
      ? 'tw:w-[min(454px,100%)]'
      : size === 'sm'
        ? 'tw:w-[min(440px,100%)]'
        : 'tw:w-[min(560px,100%)]';
  const panelHeight = editor
    ? 'tw:h-[min(var(--editor-height,760px),100%)] tw:max-h-full!'
    : workspace
      ? 'tw:max-h-full tw:[@media(min-width:768px)_and_(max-height:730px)]:max-h-[min(76dvh,620px)]'
      : 'tw:max-h-[min(88dvh,820px)]';

  return (
    <div
      className={`dnd-modal-backdrop tw:grid tw:animate-dnd-fade-160 ${position} ${dimBackdrop ? backdrop : 'tw:bg-transparent'}`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !closeDisabled) onClose?.();
      }}
    >
      <div
        ref={dialogRef}
        className={`dnd-modal tw:[.dnd-builder[data-dnd-tutorial]_&]:animate-none! tw:flex tw:min-h-0 tw:min-w-0 tw:flex-col tw:overflow-hidden tw:rounded-[16px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:text-(--dnd-text) tw:max-767:w-full tw:max-767:max-h-[90dvh] tw:max-767:rounded-[18px_18px_0_0] ${dimBackdrop ? 'tw:[box-shadow:var(--dnd-shadow-lg)]' : 'tw:shadow-none'} ${width} ${panelHeight} ${workspace ? `dnd-modal--side ${editor ? '' : 'tw:animate-dnd-slide-right'}` : 'tw:animate-dnd-pop-200'} ${className}`}
        style={
          editor
            ? ({
                '--editor-width':
                  dimensions.width === undefined
                    ? undefined
                    : `${dimensions.width}px`,
                '--editor-height':
                  dimensions.height === undefined
                    ? undefined
                    : `${dimensions.height}px`,
              } as CSSProperties)
            : undefined
        }
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
      >
        {editor && chatHostRef ? (
          <div
            ref={chatHostRef}
            className="tw:order-last tw:min-h-0 tw:min-w-0 tw:overflow-hidden tw:empty:hidden tw:border-0 tw:border-t tw:border-solid tw:border-(--dnd-border) tw:min-1180:order-first tw:min-1180:border-t-0 tw:min-1180:border-r"
          />
        ) : null}
        <div
          className={
            editor
              ? 'tw:flex tw:min-h-0 tw:min-w-0 tw:flex-1 tw:flex-col'
              : 'tw:contents'
          }
        >
          <header
            className={`dnd-modal-head tw:flex tw:shrink-0 tw:items-center tw:gap-[10px] tw:px-[16px] tw:py-[13px] ${workspace ? 'tw:border-0 tw:border-b tw:border-solid tw:border-(--dnd-border)' : ''}`}
          >
            {icon ? (
              <span className="tw:grid tw:size-[42px] tw:shrink-0 tw:place-items-center tw:rounded-[10px] tw:bg-(--dnd-accent-soft) tw:text-(--dnd-accent-ink)">
                <Icon name={icon} size={22} />
              </span>
            ) : null}
            <div className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[3px]">
              <h2
                className="tw:m-0 tw:text-[20px]! tw:leading-snug! tw:font-extrabold tw:tracking-[-0.02em]! tw:text-(--dnd-heading)"
                id={titleId}
              >
                {title}
              </h2>
              {description ? (
                <p
                  id={descriptionId}
                  className="dnd-modal-description tw:m-0 tw:text-[13px]! tw:leading-snug! tw:text-(--dnd-muted)"
                >
                  {description}
                </p>
              ) : null}
            </div>
            <button
              type="button"
              className="dnd-icon-btn tw:shrink-0"
              onClick={onClose}
              disabled={closeDisabled}
              aria-label="Закрыть окно"
              data-tip="Закрыть"
            >
              <Icon name="close" size={18} />
            </button>
          </header>
          <div
            data-lesson-editor-scroll={editor ? '' : undefined}
            className="dnd-modal-body tw:min-h-0 tw:flex-1 tw:overflow-y-auto tw:overscroll-contain tw:[scrollbar-width:thin] tw:[scrollbar-color:var(--scrollbar-thumb)_transparent] tw:px-[16px] tw:py-[12px]"
          >
            {children}
          </div>
          {footer ? (
            <footer
              className={`dnd-modal-foot tw:flex tw:shrink-0 tw:flex-wrap tw:gap-[8px] tw:border-0 tw:border-t tw:border-solid tw:border-(--dnd-border) tw:px-[16px] tw:py-[11px] ${workspace ? '' : 'tw:justify-end'}`}
            >
              {footer}
            </footer>
          ) : null}
        </div>
        {editor &&
          (['width', 'height'] as const).map((axis) => (
            <button
              key={axis}
              type="button"
              data-help="dnd-editor-resize"
              aria-label={
                axis === 'height'
                  ? 'Изменить высоту редактора'
                  : 'Изменить ширину редактора'
              }
              title={
                axis === 'height'
                  ? 'Потяните за верхний край, чтобы изменить высоту'
                  : 'Потяните за левый край, чтобы изменить ширину'
              }
              className={`tw:absolute tw:z-10 tw:touch-none tw:select-none tw:border-0 tw:bg-transparent tw:p-0 tw:text-(--dnd-muted) tw:hover:text-(--dnd-accent-ink) ${axis === 'height' ? 'tw:top-0 tw:left-1/4 tw:h-[10px] tw:w-1/2 tw:cursor-ns-resize' : 'tw:top-[12px] tw:bottom-0 tw:left-0 tw:w-[10px] tw:cursor-ew-resize'}`}
              onPointerDown={startResize}
              onPointerMove={(event) => moveResize(event, axis)}
              onLostPointerCapture={() => {
                resizeStart.current = null;
              }}
              onKeyDown={(event) => resizeWithKeyboard(event, axis)}
            >
              <span
                aria-hidden="true"
                className={`tw:pointer-events-none tw:absolute tw:rounded-full tw:bg-current ${axis === 'height' ? 'tw:top-[3px] tw:left-1/2 tw:h-[3px] tw:w-[28px] tw:-translate-x-1/2' : 'tw:top-1/2 tw:left-[3px] tw:h-[28px] tw:w-[3px] tw:-translate-y-1/2'}`}
              />
            </button>
          ))}
        {editor && (
          <div
            aria-hidden="true"
            data-help="dnd-editor-resize"
            className="tw:absolute tw:top-0 tw:left-0 tw:z-10 tw:size-[20px] tw:cursor-nwse-resize tw:touch-none tw:select-none tw:bg-transparent"
            onPointerDown={startResize}
            onPointerMove={(event) => moveResize(event, 'both')}
            onLostPointerCapture={() => {
              resizeStart.current = null;
            }}
          />
        )}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  dimBackdrop = true,
}: {
  dimBackdrop?: boolean;
}) {
  const confirm = useDndCourseStore((state) => state.confirm);
  const closeConfirm = useDndCourseStore((state) => state.closeConfirm);
  const [busy, setBusy] = useState(false);

  useEffect(() => setBusy(false), [confirm]);

  if (!confirm) return null;

  const cancel = () => {
    closeConfirm();
    confirm.onCancel?.();
  };
  const accent = confirm.tone === 'accent';

  const run = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await confirm.onConfirm?.();
      if (result !== false) closeConfirm();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={confirm.title}
      className="dnd-confirm-dialog"
      dimBackdrop={dimBackdrop}
      onClose={cancel}
      closeDisabled={busy}
      size="sm"
      initialFocusSelector="[data-autofocus]"
      footer={
        <>
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost"
            onClick={cancel}
            disabled={busy}
            data-autofocus
          >
            Отмена
          </button>
          <button
            type="button"
            className={
              accent
                ? 'dnd-btn dnd-btn--accent'
                : 'dnd-btn dnd-btn--danger tw:[.page_.dnd-builder_&]:border-(--dnd-error) tw:[.page_.dnd-builder_&]:text-(--tooltip-text) tw:[.page_.dnd-builder_&]:[background:var(--dnd-error)]'
            }
            onClick={run}
            disabled={busy}
            aria-busy={busy}
          >
            {busy ? (
              <Spinner size={14} />
            ) : (
              <Icon name={accent ? 'check' : 'trash'} size={16} />
            )}
            {busy
              ? confirm.pendingLabel || 'Удаляем…'
              : confirm.confirmLabel || 'Удалить'}
          </button>
        </>
      }
    >
      <p className="dnd-confirm-text tw:[.page_.dnd-builder_&]:m-[0_0_8px] tw:[.page_.dnd-builder_&]:text-[0.9rem]">
        {confirm.message}
      </p>
      {confirm.details?.length ? (
        <dl className="tw:my-[9px] tw:grid tw:grid-cols-2 tw:gap-[7px]">
          {confirm.details.map(({ label, value }) => (
            <div
              key={label}
              className="tw:min-w-0 tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:p-[8px]"
            >
              <dt className="tw:text-[12px]! tw:font-semibold tw:text-(--dnd-muted)">
                {label}
              </dt>
              <dd className="tw:m-0 tw:mt-[3px] tw:wrap-anywhere tw:text-[13px]! tw:font-bold">
                {value}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {confirm.consequences?.length ? (
        <ul className="dnd-confirm-list tw:[.page_.dnd-builder_&]:m-[0] tw:[.page_.dnd-builder_&]:pl-[18px] tw:[.page_.dnd-builder_&]:grid tw:[.page_.dnd-builder_&]:gap-[4px] tw:[.page_.dnd-builder_&_li]:text-(--dnd-muted) tw:[.page_.dnd-builder_&_li]:text-[0.84rem]">
          {confirm.consequences.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : null}
    </Modal>
  );
}

/** Кнопка-меню с клавиатурной навигацией. Используется как альтернатива перетаскиванию. */
export type MenuItem =
  | { key: string; type: 'separator' }
  | { key: string; type: 'label'; label: string }
  | {
      key: string;
      type?: 'item';
      label: string;
      icon?: string;
      hint?: string;
      danger?: boolean;
      disabled?: boolean;
      onSelect?: () => void;
    };

export function ActionMenu({
  label,
  icon = 'more',
  items,
  className = '',
  buttonClassName = 'dnd-node-btn',
  showLabel = false,
  disabled = false,
  align = 'start',
  iconSize = 16,
}: {
  label: string;
  icon?: string;
  /** Пункты меню или функция, которая собирает их при открытии. */
  items: MenuItem[] | (() => MenuItem[]);
  className?: string;
  buttonClassName?: string;
  showLabel?: boolean;
  disabled?: boolean;
  align?: string;
  iconSize?: number;
}) {
  const [menuHost, setMenuHost] = useState<HTMLElement | null>(null);
  const open = Boolean(menuHost);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuId = useId();
  const resolvedItems =
    typeof items === 'function' ? (open ? items() : []) : items;

  const close = useCallback((focusButton = false) => {
    setMenuHost(null);
    if (focusButton) buttonRef.current?.focus({ preventScroll: true });
  }, []);

  useLayoutEffect(() => {
    const anchor = buttonRef.current;
    const menu = menuRef.current;
    if (!menuHost || !anchor || !menu) return undefined;

    function placeMenu() {
      if (!anchor || !menu) return;
      const gap = 8;
      const bounds = anchor.getBoundingClientRect();
      const width = menu.offsetWidth;
      const desiredHeight = Math.min(280, menu.scrollHeight + 2);
      const below = window.innerHeight - bounds.bottom - gap * 2;
      const above = bounds.top - gap * 2;
      const opensAbove = desiredHeight > below && above > below;
      const height = Math.min(
        desiredHeight,
        Math.max(0, opensAbove ? above : below),
      );
      const left = align === 'end' ? bounds.right - width : bounds.left;

      menu.style.left =
        Math.max(gap, Math.min(left, window.innerWidth - width - gap)) + 'px';
      menu.style.top =
        Math.max(
          gap,
          opensAbove ? bounds.top - height - gap : bounds.bottom + gap,
        ) + 'px';
      menu.style.maxHeight = height + 'px';
    }

    const onOutside = (event: Event) => {
      const target = event.target as Node;
      if (!rootRef.current?.contains(target) && !menu.contains(target)) close();
    };

    placeMenu();
    menu
      .querySelector<HTMLElement>('[role="menuitem"]:not([disabled])')
      ?.focus({ preventScroll: true });
    document.addEventListener('pointerdown', onOutside, true);
    document.addEventListener('wheel', onOutside, {
      capture: true,
      passive: true,
    });
    window.addEventListener('resize', placeMenu);
    window.addEventListener('scroll', placeMenu, true);
    return () => {
      document.removeEventListener('pointerdown', onOutside, true);
      document.removeEventListener('wheel', onOutside, true);
      window.removeEventListener('resize', placeMenu);
      window.removeEventListener('scroll', placeMenu, true);
    };
  }, [menuHost, align, close]);

  const onMenuKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const options = [
      ...(menuRef.current?.querySelectorAll<HTMLElement>(
        '[role="menuitem"]:not([disabled])',
      ) ?? []),
    ];
    const index = options.indexOf(document.activeElement as HTMLElement);
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      options[(index + 1) % options.length]?.focus();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      options[(index - 1 + options.length) % options.length]?.focus();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      close(true);
    } else if (event.key === 'Tab') {
      close(true);
    }
  };

  return (
    <div
      className={`dnd-menu nodrag nopan tw:relative tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] ${className}`}
      ref={rootRef}
    >
      <button
        ref={buttonRef}
        type="button"
        className={`tw:text-[0.96rem] tw:leading-[1.45] tw:[.page_.dnd-builder_&.dnd-icon-btn]:inline-grid tw:[.page_.dnd-builder_&.dnd-node-btn]:inline-grid tw:[.page_.dnd-builder_.dnd-topbar_&.dnd-icon-btn]:w-[42px] tw:[.page_.dnd-builder_&.dnd-node-btn]:w-[46px] tw:[.page_.dnd-builder_&.dnd-icon-btn--sm]:w-[30px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:w-[36px] tw:[.page_.dnd-builder_.dnd-topbar_&.dnd-icon-btn]:h-[42px] tw:[.page_.dnd-builder_&.dnd-node-btn]:h-[46px] tw:[.page_.dnd-builder_&.dnd-icon-btn--sm]:h-[30px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:h-[36px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:flex-[none] tw:[.page_.dnd-builder_&.dnd-icon-btn]:rounded-[9px] tw:[.page_.dnd-builder_&.dnd-node-btn]:rounded-[12px] tw:[.page_.dnd-builder_&.dnd-icon-btn--sm]:rounded-[8px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:border-solid tw:[.page_.dnd-builder_&.dnd-node-btn]:border-solid tw:[.page_.dnd-builder_&.dnd-icon-btn]:border-[transparent] tw:[.page_.dnd-builder_&.dnd-node-btn]:border-[transparent] tw:[&.dnd-node-btn[aria-expanded=true]]:border-(--dnd-border) tw:[.page_.dnd-builder_&.dnd-icon-btn]:text-(--dnd-text) tw:[.page_.dnd-builder_&.dnd-node-btn]:text-(--dnd-muted) tw:[&.dnd-node-btn[aria-expanded=true]]:text-(--dnd-text) tw:[.page_.dnd-builder_&.dnd-icon-btn]:cursor-pointer tw:[.page_.dnd-builder_&.dnd-node-btn]:cursor-pointer tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:[place-items:center] tw:[.page_.dnd-builder_&.dnd-node-btn]:[place-items:center] tw:[.page_.dnd-builder_&.dnd-icon-btn]:[border-width:1px] tw:[.page_.dnd-builder_&.dnd-node-btn]:[border-width:1px] tw:[.page_.dnd-builder_&.dnd-icon-btn]:[background:transparent] tw:[.page_.dnd-builder_&.dnd-node-btn]:[background:transparent] tw:[&.dnd-node-btn[aria-expanded=true]]:[background:var(--dnd-panel-2)] tw:[&.dnd-icon-btn:disabled]:cursor-not-allowed tw:[&.dnd-node-btn:disabled]:cursor-not-allowed tw:[.page_.dnd-builder_&.dnd-icon-btn]:[transition:background_0.15s,_border-color_0.15s,_color_0.15s] tw:[.page_.dnd-builder_&.dnd-node-btn]:[transition:background_0.15s,_color_0.15s,_border-color_0.15s] tw:[&.dnd-icon-btn:disabled]:opacity-[0.4] tw:[&.dnd-node-btn:disabled]:opacity-[0.35] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:text-[length:inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] tw:[.page_.dnd-builder_&.dnd-icon-btn:hover:not(:disabled)]:border-(--dnd-border) tw:[.page_.dnd-builder_&.dnd-node-btn:hover:not(:disabled)]:border-(--dnd-border) tw:[.page_.dnd-builder_&.dnd-node-btn:hover:not(:disabled)]:text-(--dnd-text) tw:[.page_.dnd-builder_&.dnd-icon-btn:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[.page_.dnd-builder_&.dnd-node-btn:hover:not(:disabled)]:[background:var(--dnd-panel-2)] ${buttonClassName ?? ''}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={showLabel ? undefined : label}
        data-tip={showLabel || open ? undefined : label}
        disabled={disabled}
        onClick={(event) => {
          event.stopPropagation();
          const host = event.currentTarget.closest<HTMLElement>('.dnd-builder');
          setMenuHost((current) => (current ? null : (host ?? document.body)));
        }}
      >
        <Icon name={icon} size={iconSize} />
        {showLabel ? <span>{label}</span> : null}
      </button>
      {menuHost
        ? createPortal(
            <div
              id={menuId}
              ref={menuRef}
              className={`dnd-menu-list tw:fixed tw:z-[100] tw:w-[min(248px,calc(100vw_-_16px))] tw:[.page_.dnd-builder_&]:overflow-y-auto tw:[.page_.dnd-builder_&]:p-[6px] tw:[.page_.dnd-builder_&]:rounded-[12px] tw:[.page_.dnd-builder_&]:[border:1px_solid_var(--dnd-border)] tw:[.page_.dnd-builder_&]:[background:var(--dnd-panel)] tw:[.page_.dnd-builder_&]:[box-shadow:var(--dnd-shadow-lg)] tw:[.page_.dnd-builder_&]:animate-dnd-pop-160 nowheel`}
              role="menu"
              aria-label={label}
              onKeyDown={onMenuKeyDown}
            >
              {resolvedItems.map((item) =>
                item.type === 'separator' ? (
                  <div
                    key={item.key}
                    className="dnd-menu-sep tw:[.page_.dnd-builder_&]:h-[1px] tw:[.page_.dnd-builder_&]:m-[4px_6px] tw:[.page_.dnd-builder_&]:[background:var(--dnd-border)]"
                    role="separator"
                  />
                ) : item.type === 'label' ? (
                  <div
                    key={item.key}
                    className="dnd-menu-label tw:[.page_.dnd-builder_&]:p-[6px_10px_2px] tw:[.page_.dnd-builder_&]:text-[0.7rem] tw:[.page_.dnd-builder_&]:font-[800] tw:[.page_.dnd-builder_&]:tracking-[0.06em] tw:[.page_.dnd-builder_&]:uppercase tw:[.page_.dnd-builder_&]:text-(--dnd-muted)"
                  >
                    {item.label}
                  </div>
                ) : (
                  <button
                    key={item.key}
                    type="button"
                    role="menuitem"
                    className={`dnd-menu-item tw:[.page_.dnd-builder_&]:flex tw:[.page_.dnd-builder_&]:items-center tw:[.page_.dnd-builder_&]:flex-wrap tw:[.page_.dnd-builder_&]:gap-[8px] tw:[.page_.dnd-builder_&]:w-[100%] tw:[.page_.dnd-builder_&]:min-h-[34px] tw:[.page_.dnd-builder_&]:p-[6px_10px] tw:[.page_.dnd-builder_&]:rounded-[8px] tw:[.page_.dnd-builder_&]:text-(--dnd-text) tw:[.page_.dnd-builder_&.is-danger]:text-(--dnd-error) tw:[.page_.dnd-builder_&]:text-left tw:[.page_.dnd-builder_&]:text-[0.84rem] tw:[.page_.dnd-builder_&]:cursor-pointer tw:[.page_.dnd-builder_&]:[border:0] tw:[.page_.dnd-builder_&]:[background:transparent] tw:[.page_.dnd-builder_&:disabled]:cursor-not-allowed tw:[.page_.dnd-builder_&:disabled]:opacity-[0.5] tw:[.page_.dnd-builder_&:focus-visible]:[background:var(--dnd-panel-2)] tw:[.page_.dnd-builder_&:focus-visible]:[outline:none] tw:[.page_.dnd-builder_&:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[.page_.dnd-builder_&:hover:not(:disabled)]:[outline:none] tw:[.page_.dnd-builder_&_span]:flex-[1] tw:[.page_.dnd-builder_&_span]:min-w-[0] tw:[.page_.dnd-builder_&_span]:overflow-hidden tw:[.page_.dnd-builder_&_span]:text-ellipsis tw:[.page_.dnd-builder_&_span]:whitespace-nowrap tw:[.page_.dnd-builder_&_small]:w-[100%] tw:[.page_.dnd-builder_&_small]:pl-[24px] tw:[.page_.dnd-builder_&_small]:text-(--dnd-muted) tw:[.page_.dnd-builder_&_small]:text-[0.72rem] ${item.danger ? 'is-danger' : ''}`}
                    disabled={item.disabled}
                    title={item.hint || item.label}
                    onClick={(event) => {
                      event.stopPropagation();
                      close(true);
                      item.onSelect?.();
                    }}
                  >
                    {item.icon ? <Icon name={item.icon} size={16} /> : null}
                    <span>{item.label}</span>
                    {item.hint && item.disabled ? (
                      <small>{item.hint}</small>
                    ) : null}
                  </button>
                ),
              )}
            </div>,
            menuHost,
          )
        : null}
    </div>
  );
}

export function Toasts() {
  const toasts = useDndCourseStore((state) => state.toasts);
  const dismiss = useDndCourseStore((state) => state.dismissToast);
  return (
    <div
      className="dnd-toasts tw:fixed tw:right-[16px] tw:bottom-[16px] tw:z-[1100] tw:grid tw:gap-[8px] tw:w-[min(400px,_calc(100vw_-_32px))] tw:pointer-events-none tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]"
      aria-live="polite"
      aria-relevant="additions"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`dnd-toast tw:pointer-events-auto tw:flex tw:items-start tw:gap-[10px] tw:p-[12px_12px_12px_14px] tw:rounded-[14px] tw:border-solid tw:border-(--dnd-border) tw:[border-width:1px] tw:[border-left-width:4px] tw:[background:var(--dnd-panel)] tw:[box-shadow:var(--dnd-shadow-lg)] tw:animate-dnd-rise-toast tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&.dnd-toast--success]:[border-left-color:var(--dnd-ok)] tw:[&.dnd-toast--error]:[border-left-color:var(--dnd-error)] tw:[&.dnd-toast--warning]:[border-left-color:var(--dnd-warn)] tw:[&.dnd-toast--info]:[border-left-color:var(--dnd-info)] dnd-toast--${toast.type}`}
          role={toast.type === 'error' ? 'alert' : 'status'}
        >
          <Icon
            name={
              toast.type === 'success'
                ? 'check'
                : toast.type === 'error' || toast.type === 'warning'
                  ? 'alert'
                  : 'info'
            }
            size={18}
          />
          <p className="tw:tracking-[0.012em] tw:flex-[1] tw:m-[0] tw:[&&&]:text-[0.86rem] tw:[&&&]:leading-[1.4] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:text-[0.86rem] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[&&&&]:leading-[1.4] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]">
            {toast.text}
          </p>
          {toast.retry ? (
            <button
              type="button"
              className="dnd-toast-action tw:[.page_.dnd-builder_&]:inline-flex tw:[.page_.dnd-builder_&]:items-center tw:[.page_.dnd-builder_&]:gap-[4px] tw:[.page_.dnd-builder_&]:p-[4px_8px] tw:[.page_.dnd-builder_&]:rounded-[8px] tw:[.page_.dnd-builder_&]:text-(--dnd-text) tw:[.page_.dnd-builder_&]:font-[700] tw:[.page_.dnd-builder_&]:text-[0.78rem] tw:[.page_.dnd-builder_&]:cursor-pointer tw:[.page_.dnd-builder_&]:[border:1px_solid_var(--dnd-border)] tw:[.page_.dnd-builder_&]:[background:var(--dnd-node)]"
              onClick={() => {
                dismiss(toast.id);
                toast.retry?.();
              }}
            >
              <Icon name="retry" size={14} />
              Повторить
            </button>
          ) : null}
          <button
            type="button"
            className="dnd-icon-btn dnd-icon-btn--sm tw:text-[0.96rem] tw:leading-[1.45] tw:inline-grid tw:w-[30px] tw:h-[30px] tw:flex-[none] tw:rounded-[8px] tw:border-solid tw:border-[transparent] tw:text-(--dnd-text) tw:cursor-pointer tw:[place-items:center] tw:[border-width:1px] tw:[background:transparent] tw:disabled:cursor-not-allowed tw:[transition:background_0.15s,_border-color_0.15s,_color_0.15s] tw:disabled:opacity-[0.4] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:text-[length:inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] tw:[&:hover:not(:disabled)]:border-(--dnd-border) tw:[&:hover:not(:disabled)]:[background:var(--dnd-panel-2)]"
            onClick={() => dismiss(toast.id)}
            aria-label="Скрыть уведомление"
            title="Скрыть"
          >
            <Icon name="close" size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}

export function LiveRegion() {
  const announcement = useDndCourseStore((state) => state.announcement);
  return (
    <div
      className="dnd-visually-hidden tw:absolute! tw:w-[1px]! tw:h-[1px]! tw:p-[0]! tw:m-[-1px]! tw:overflow-hidden! tw:whitespace-nowrap! tw:[clip:rect(0_0_0_0)]! tw:[border:0]! tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px]"
      aria-live="polite"
      role="status"
    >
      {announcement}
    </div>
  );
}

export function SaveIndicator({
  status,
  error,
}: {
  status: SaveStatus | null | undefined;
  error?: string;
}) {
  if (!status) return null;
  const map: Record<string, { text: string; icon: string | null }> = {
    dirty: { text: 'Есть несохранённые изменения', icon: 'edit' },
    saving: { text: 'Сохраняем…', icon: null },
    saved: { text: 'Сохранено', icon: 'check' },
    error: { text: 'Ошибка сохранения', icon: 'alert' },
  };
  const item = map[status];
  if (!item) return null;
  return (
    <span
      className={`dnd-save tw:inline-flex tw:items-center tw:gap-[5px] tw:text-[0.76rem] tw:font-[650] tw:text-(--dnd-muted) tw:[.page_.dnd-builder_&.dnd-save--saved]:text-(--dnd-ok) tw:[.page_.dnd-builder_&.dnd-save--dirty]:text-(--dnd-warn) tw:[&.dnd-save--error]:text-(--dnd-error) tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[.page_.dnd-builder_&.dnd-save--saved]:animate-dnd-pulse dnd-save--${status}`}
      role="status"
      title={status === 'error' && error ? error : item.text}
    >
      {item.icon ? <Icon name={item.icon} size={14} /> : <Spinner size={12} />}
      {item.text}
    </span>
  );
}

export function StatusPill({
  tone,
  icon,
  children,
  busy = false,
}: {
  tone: string;
  icon?: string | null;
  children?: ReactNode;
  busy?: boolean;
}) {
  return (
    <span
      className={`dnd-pill tw:inline-flex tw:items-center tw:gap-[4px] tw:p-[2px_8px] tw:rounded-[999px] tw:text-[0.74rem] tw:font-[700] tw:whitespace-nowrap tw:[.page_.dnd-builder_.dnd-node_&]:p-[3px_10px] tw:[.page_.dnd-builder_.dnd-node_&]:text-[0.95rem] tw:[border:1px_solid_transparent] tw:[.page_.dnd-builder_&.dnd-pill--progress]:text-(--dnd-info) tw:[.page_.dnd-builder_&.dnd-pill--ok]:text-(--dnd-ok) tw:[.page_.dnd-builder_&.dnd-pill--error]:text-(--dnd-error) tw:[.page_.dnd-builder_&.dnd-pill--used]:text-(--dnd-accent-ink) tw:[.page_.dnd-builder_&.dnd-pill--warn]:text-(--dnd-warn) tw:[.page_.dnd-builder_&.dnd-pill--muted]:text-(--dnd-muted) tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[.page_.dnd-builder_&.dnd-pill--progress]:[background:var(--dnd-info-bg)] tw:[.page_.dnd-builder_&.dnd-pill--ok]:[background:var(--dnd-ok-bg)] tw:[.page_.dnd-builder_&.dnd-pill--error]:[background:var(--dnd-error-bg)] tw:[.page_.dnd-builder_&.dnd-pill--used]:[background:var(--dnd-accent-soft)] tw:[.page_.dnd-builder_&.dnd-pill--warn]:[background:var(--dnd-warn-bg)] tw:[.page_.dnd-builder_&.dnd-pill--muted]:[background:var(--dnd-panel-2)] dnd-pill--${tone}`}
    >
      {busy ? (
        <Spinner size={11} />
      ) : icon ? (
        <Icon name={icon} size={13} />
      ) : null}
      {children}
    </span>
  );
}
