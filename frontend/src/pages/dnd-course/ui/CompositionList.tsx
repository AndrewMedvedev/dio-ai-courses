import { useRef, useState, type KeyboardEvent } from 'react';
import { moveInList } from '../lib/assembly';
import { Icon } from './icons';

export interface CompositionItem {
  id: string;
  title: string;
  detail?: string;
}

const MIME = 'application/x-dnd-course-order';
const ADD_MIME = 'application/x-dnd-course-add';

export function CompositionList({
  items,
  icon,
  disabled,
  dragWholeRow = false,
  onMove,
  onRemove,
  onOpen,
}: {
  items: CompositionItem[];
  icon: string;
  disabled?: boolean;
  dragWholeRow?: boolean;
  onMove: (id: string, index: number) => void;
  onRemove?: (id: string) => void;
  onOpen?: (id: string) => void;
}) {
  const drag = useRef<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const moveWithKeyboard = (
    event: KeyboardEvent,
    id: string,
    index: number,
  ) => {
    if (disabled || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown'))
      return;
    event.preventDefault();
    const next = index + (event.key === 'ArrowUp' ? -1 : 1);
    if (next >= 0 && next < items.length) onMove(id, next);
  };
  return (
    <ol className="tw:m-0 tw:grid tw:list-none tw:gap-[6px] tw:p-0">
      {items.map((item, index) => (
        <li
          key={item.id}
          draggable={dragWholeRow ? !disabled : undefined}
          tabIndex={dragWholeRow && !disabled ? 0 : undefined}
          aria-label={
            dragWholeRow ? 'Изменить порядок: ' + item.title : undefined
          }
          aria-keyshortcuts={
            dragWholeRow && !disabled ? 'ArrowUp ArrowDown' : undefined
          }
          className={
            'tw:flex tw:min-w-0 tw:items-center tw:gap-[7px] tw:rounded-[9px] tw:border tw:border-solid tw:bg-(--dnd-node) tw:p-[4px_7px] ' +
            (dragWholeRow && !disabled
              ? 'tw:cursor-grab tw:select-none tw:active:cursor-grabbing '
              : '') +
            (target === item.id
              ? 'tw:border-(--dnd-accent-ink)'
              : 'tw:border-(--dnd-border)')
          }
          onKeyDown={
            dragWholeRow
              ? (event) => moveWithKeyboard(event, item.id, index)
              : undefined
          }
          onDragStart={(event) => {
            if (
              disabled ||
              !(event.target instanceof HTMLElement) ||
              !event.target.draggable
            )
              return;
            drag.current = item.id;
            event.dataTransfer.setData(MIME, item.id);
            event.dataTransfer.effectAllowed = 'move';
          }}
          onDragEnd={() => {
            drag.current = null;
            setTarget(null);
          }}
          onDragOver={(event) => {
            if (
              disabled ||
              !drag.current ||
              drag.current === item.id ||
              !event.dataTransfer.types.includes(MIME)
            )
              return;
            event.preventDefault();
            event.dataTransfer.dropEffect = 'move';
            setTarget(item.id);
          }}
          onDragLeave={(event) => {
            if (
              !event.currentTarget.contains(event.relatedTarget as Node | null)
            )
              setTarget(null);
          }}
          onDrop={(event) => {
            if (
              disabled ||
              !drag.current ||
              !event.dataTransfer.types.includes(MIME)
            )
              return;
            event.preventDefault();
            if (drag.current !== item.id) onMove(drag.current, index);
            drag.current = null;
            setTarget(null);
          }}
        >
          {!dragWholeRow && (
            <button
              type="button"
              className="dnd-icon-btn dnd-icon-btn--sm tw:cursor-grab!"
              aria-label={'Изменить порядок: ' + item.title}
              title="Перетащите или используйте стрелки вверх и вниз"
              draggable={!disabled}
              disabled={disabled}
              onKeyDown={(event) => moveWithKeyboard(event, item.id, index)}
            >
              <Icon name="grip" size={16} />
            </button>
          )}
          <span className="dnd-order-num">{index + 1}</span>
          <Icon name={icon} size={15} className="tw:text-(--dnd-muted)" />
          <div className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[2px]">
            {onOpen ? (
              <button
                type="button"
                className={`tw:min-w-0 tw:truncate tw:border-0 tw:bg-transparent tw:p-0 tw:text-left tw:text-[13px]! tw:font-bold tw:text-inherit tw:hover:underline ${dragWholeRow && !disabled ? 'tw:[cursor:inherit]' : 'tw:cursor-pointer'}`}
                data-tip={'Редактировать урок «' + item.title + '»'}
                onClick={() => onOpen(item.id)}
              >
                {item.title}
              </button>
            ) : (
              <strong title={item.title} className="tw:truncate tw:text-[13px]">
                {item.title}
              </strong>
            )}
            {item.detail ? (
              <small className="tw:truncate tw:text-[11px]! tw:text-(--dnd-muted)">
                {item.detail}
              </small>
            ) : null}
          </div>
          {onRemove ? (
            <button
              type="button"
              className="dnd-icon-btn dnd-icon-btn--sm"
              disabled={disabled}
              onClick={() => onRemove(item.id)}
              aria-label={'Убрать «' + item.title + '»'}
            >
              <Icon name="close" size={15} />
            </button>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

export function CompositionPicker({
  items,
  selected,
  icon,
  busy,
  dragWholeRow,
  max,
  onChange,
}: {
  items: CompositionItem[];
  selected: string[];
  icon: string;
  busy?: boolean;
  dragWholeRow?: boolean;
  max?: number;
  onChange: (ids: string[]) => void;
}) {
  const remaining = items.filter((item) => !selected.includes(item.id));
  const [adding, setAdding] = useState(false);
  const [showChoices, setShowChoices] = useState(!selected.length);
  const canAdd = !busy && (max === undefined || selected.length < max);
  const add = (id: string) => {
    if (canAdd && remaining.some((item) => item.id === id))
      onChange([...selected, id]);
  };
  const order = selected.map(
    (id) =>
      items.find((item) => item.id === id) ?? {
        id,
        title: 'Карточка недоступна',
      },
  );
  return (
    <div className="tw:grid tw:gap-[7px]" onDragEnd={() => setAdding(false)}>
      <CompositionList
        items={order}
        icon={icon}
        disabled={busy}
        dragWholeRow={dragWholeRow}
        onMove={(id, index) =>
          onChange(moveInList(selected, selected.indexOf(id), index))
        }
        onRemove={(id) => onChange(selected.filter((item) => item !== id))}
      />
      {order.length > 1 ? (
        <small className="tw:text-[12px]! tw:text-(--dnd-muted)">
          {dragWholeRow
            ? 'Перетащите карточки, чтобы изменить порядок.'
            : 'Перетащите строки за ручки, чтобы изменить порядок.'}
        </small>
      ) : null}
      {remaining.length ? (
        <div
          className={
            'tw:rounded-[8px] tw:border tw:border-dashed tw:p-[7px_9px] tw:text-[12px] ' +
            (adding
              ? 'tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft)'
              : 'tw:border-(--dnd-border) tw:text-(--dnd-muted)')
          }
          onDragOver={(event) => {
            if (canAdd && event.dataTransfer.types.includes(ADD_MIME)) {
              event.preventDefault();
              setAdding(true);
            }
          }}
          onDragLeave={() => setAdding(false)}
          onDrop={(event) => {
            if (!event.dataTransfer.types.includes(ADD_MIME)) return;
            event.preventDefault();
            setAdding(false);
            add(event.dataTransfer.getData(ADD_MIME));
          }}
        >
          {icon === 'file'
            ? 'Перетащите сюда ещё материал'
            : 'Перетащите сюда ещё урок'}
        </div>
      ) : null}
      {remaining.length ? (
        <details
          open={showChoices}
          onToggle={(event) => setShowChoices(event.currentTarget.open)}
          className="tw:rounded-[8px] tw:border tw:border-dashed tw:border-(--dnd-border) tw:p-[7px_9px]"
        >
          <summary className="tw:text-[13px] tw:font-semibold tw:cursor-pointer">
            {icon === 'file'
              ? selected.length
                ? 'Добавить ещё материал'
                : 'Выбрать материалы'
              : 'Добавить ещё урок'}
          </summary>
          <div className="tw:mt-[5px] tw:grid tw:gap-[4px]">
            {remaining.map((item) => (
              <button
                key={item.id}
                type="button"
                className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:justify-start! tw:overflow-hidden"
                title={item.title}
                disabled={!canAdd}
                draggable={canAdd}
                onDragStart={(event) => {
                  event.dataTransfer.setData(ADD_MIME, item.id);
                  event.dataTransfer.effectAllowed = 'move';
                }}
                onClick={() => add(item.id)}
              >
                <Icon name="plus" size={14} />
                <span className="tw:truncate">{item.title}</span>
              </button>
            ))}
          </div>
        </details>
      ) : null}
    </div>
  );
}
