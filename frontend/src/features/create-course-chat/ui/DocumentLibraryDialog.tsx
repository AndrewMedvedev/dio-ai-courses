import { useCallback, useEffect, useRef, useState } from 'react';
import { AppModal } from '@/shared/ui/app-modal';
import { ChatButton } from '@/shared/ui/ai-chat';
import {
  getDocumentsLibrary,
  type DocumentPurpose,
  type LibraryItem,
} from '@/shared/api';

const PAGE_SIZE = 50;
const PURPOSE_LABELS: Record<DocumentPurpose, string> = {
  general: 'Общие материалы',
  theory: 'Теория',
  practice: 'Практика',
  requirements: 'Требования',
  curriculum: 'Учебная программа',
  assessment: 'Оценивание',
  reference: 'Справочные материалы',
};

interface Props {
  scope: string;
  onCancel: () => void;
  onConfirm: (items: LibraryItem[]) => void;
}

export function DocumentLibraryDialog({ scope, onCancel, onConfirm }: Props) {
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [selected, setSelected] = useState<LibraryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [offset, setOffset] = useState(0);
  const [retryOffset, setRetryOffset] = useState<number | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const sequenceRef = useRef(0);
  const busyRef = useRef(false);

  const requestPage = useCallback(
    async (pageOffset: number, append: boolean) => {
      if (busyRef.current) return;
      busyRef.current = true;
      const sequence = ++sequenceRef.current;
      const controller = new AbortController();
      controllerRef.current = controller;
      setLoading(true);
      setError('');
      try {
        const page = await getDocumentsLibrary({
          offset: pageOffset,
          limit: PAGE_SIZE,
          signal: controller.signal,
        });
        if (sequence !== sequenceRef.current || controller.signal.aborted)
          return;
        setItems((current) => {
          const source = append ? current : [];
          const known = new Set(source.map((item) => item.documentId));
          const uniquePage = page.filter((item) => {
            if (known.has(item.documentId)) return false;
            known.add(item.documentId);
            return true;
          });
          return [...source, ...uniquePage];
        });
        setOffset(pageOffset + page.length);
        setHasMore(page.length === PAGE_SIZE);
        setRetryOffset(null);
        if (!append) setSelected([]);
      } catch (reason: unknown) {
        if (sequence === sequenceRef.current && !controller.signal.aborted) {
          setError(
            reason instanceof Error
              ? reason.message
              : 'Не удалось загрузить библиотеку.',
          );
          setRetryOffset(pageOffset);
        }
      } finally {
        if (sequence === sequenceRef.current) {
          busyRef.current = false;
          controllerRef.current = null;
          setLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    setItems([]);
    setSelected([]);
    setOffset(0);
    setHasMore(false);
    setRetryOffset(null);
    setError('');
    setLoading(true);
    void requestPage(0, false);
    return () => {
      sequenceRef.current += 1;
      busyRef.current = false;
      controllerRef.current?.abort();
      controllerRef.current = null;
    };
  }, [requestPage, scope]);

  const toggle = (item: LibraryItem) => {
    setSelected((current) =>
      current.some((entry) => entry.documentId === item.documentId)
        ? current.filter((entry) => entry.documentId !== item.documentId)
        : [...current, item],
    );
  };

  return (
    <AppModal
      open
      size="md"
      title="Выбрать из библиотеки"
      description="Выбранные названия будут добавлены в текст сообщения. Это не ограничивает источники генерации."
      onClose={onCancel}
      footer={
        <>
          <ChatButton onClick={onCancel}>Отмена</ChatButton>
          <ChatButton
            variant="primary"
            disabled={selected.length === 0}
            onClick={() => onConfirm(selected)}
          >
            Добавить выбранные ({selected.length})
          </ChatButton>
        </>
      }
    >
      {loading && items.length === 0 ? (
        <p role="status">Загружаю библиотеку…</p>
      ) : null}
      {error ? (
        <div role="alert">
          <p>{error}</p>
          <ChatButton
            size="sm"
            onClick={() =>
              void requestPage(retryOffset ?? 0, (retryOffset ?? 0) > 0)
            }
          >
            Повторить
          </ChatButton>
        </div>
      ) : null}
      {!loading && !error && items.length === 0 ? (
        <p>В библиотеке пока нет документов.</p>
      ) : null}
      <ul className="tw:m-0 tw:max-h-[min(48dvh,420px)] tw:space-y-[8px] tw:overflow-y-auto tw:p-0 tw:list-none">
        {items.map((item) => {
          const checked = selected.some(
            (entry) => entry.documentId === item.documentId,
          );
          return (
            <li key={item.documentId}>
              <label className="tw:flex tw:cursor-pointer tw:items-center tw:gap-[10px] tw:rounded-[12px] tw:border tw:border-(--line) tw:p-[12px]">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggle(item)}
                />
                <span className="tw:min-w-0 tw:flex-1">
                  <span className="tw:block tw:break-words">
                    {item.title?.trim() || 'Документ без названия'}
                  </span>
                  <span className="tw:text-[12px] tw:text-(--muted)">
                    {PURPOSE_LABELS[item.purpose]}
                    {item.isRequired ? ' · Обязательный материал' : ''}
                  </span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {hasMore ? (
        <ChatButton
          size="sm"
          disabled={loading}
          onClick={() => void requestPage(offset, true)}
        >
          {loading ? 'Загружаю…' : 'Показать ещё'}
        </ChatButton>
      ) : null}
    </AppModal>
  );
}
