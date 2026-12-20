import { useRef, useState } from 'react';
import { ChatButton, ChatCard, ChatProgress, ChatTyping } from './ChatParts';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';

type MaterialKind = 'course' | 'module' | 'lesson';

export type GenerationControlProps = {
  title: string;
  material: MaterialKind;
  progress?: number;
  canCancel?: boolean;
} & (
  | {
      state: 'running' | 'cancelling';
      onCancel: () => Promise<void>;
      onNewScenario?: never;
    }
  | {
      state: 'cancelled';
      onNewScenario: () => void;
      onCancel?: never;
    }
);

const materialLabels: Record<MaterialKind, string> = {
  course: 'курса',
  module: 'модуля',
  lesson: 'урока',
};

export function GenerationControl(props: GenerationControlProps) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const requestInFlightRef = useRef(false);

  const confirmCancel = async () => {
    if (requestInFlightRef.current || props.state === 'cancelled') return;
    requestInFlightRef.current = true;
    setBusy(true);
    setError('');
    try {
      await props.onCancel();
      setConfirmOpen(false);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Не удалось остановить генерацию. Проверьте её состояние и повторите попытку.',
      );
    } finally {
      requestInFlightRef.current = false;
      setBusy(false);
    }
  };

  if (props.state === 'cancelled') {
    return (
      <ChatCard
        title="Генерация отменена"
        role="status"
        actions={
          <ChatButton variant="primary" onClick={props.onNewScenario}>
            {props.material === 'course' ? 'Новый чат' : 'Начать заново'}
          </ChatButton>
        }
      />
    );
  }

  return (
    <>
      <ChatCard
        className="agent-chat-status"
        role="status"
        title={props.title}
        actions={
          props.canCancel === false ? undefined : props.state === 'running' ? (
            <ChatButton
              size="sm"
              disabled={busy}
              onClick={() => setConfirmOpen(true)}
            >
              Отменить генерацию
            </ChatButton>
          ) : (
            <ChatButton
              size="sm"
              disabled={busy}
              onClick={() => void confirmCancel()}
            >
              Повторить остановку
            </ChatButton>
          )
        }
      >
        {props.state === 'cancelling' || busy ? (
          <ChatTyping label="Останавливаем генерацию…" />
        ) : (
          <ChatTyping label="Генерация идёт" />
        )}
        {props.progress !== undefined ? (
          <ChatProgress value={props.progress} label="Прогресс генерации" />
        ) : null}
        <span className="tw:text-(--muted)">
          {props.state === 'cancelling'
            ? 'Ожидаем подтверждение остановки от сервера.'
            : 'Можно оставить страницу — генерация продолжится в фоне.'}
        </span>
        {error ? (
          <span role="alert" className="tw:text-[#93392f]">
            {error}
          </span>
        ) : null}
      </ChatCard>
      <ConfirmDialog
        open={confirmOpen}
        title="Остановить генерацию?"
        description={`Генерация ${materialLabels[props.material]} будет остановлена.`}
        confirmLabel="Остановить"
        cancelLabel="Продолжить генерацию"
        busyLabel="Останавливаем…"
        onCancel={() => setConfirmOpen(false)}
        onConfirm={confirmCancel}
      />
    </>
  );
}
