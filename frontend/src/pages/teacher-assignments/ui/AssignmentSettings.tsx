import { useEffect, useState } from 'react';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { useTeacherDemo } from '../model/store';
import type { AssignmentSettings as Settings } from '../model/types';
import { Button, Heading, Notice, panel } from './controls';

export function AssignmentSettings({
  canEdit,
  onDirty,
}: {
  canEdit: boolean;
  onDirty: (dirty: boolean) => void;
}) {
  const saved = useTeacherDemo((s) => s.settings);
  const setSettings = useTeacherDemo((s) => s.setSettings);
  const [draft, setDraft] = useState<Settings>(saved);
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  useEffect(() => {
    onDirty(dirty);
    return () => onDirty(false);
  }, [dirty, onDirty]);
  return (
    <>
      <Heading
        title="Настройки заданий"
        description="Настройки применяются ко всему курсу «Основы работы с API»."
      />
      <section className={`${panel} tw:grid tw:gap-[28px]`}>
        <h2 className="tw:text-[26px]">Типы заданий</h2>
        <fieldset
          disabled={!canEdit}
          className="tw:m-0 tw:grid tw:gap-[24px] tw:border-0 tw:p-0"
        >
          {[
            [
              'practice',
              'Практические задания',
              'Учащиеся могут начинать практику с загрузкой файла.',
            ],
            [
              'tests',
              'Тесты',
              'Тесты с выбором ответа и с развёрнутым ответом.',
            ],
          ].map(([key, label, description]) => (
            <label key={key} className="tw:flex tw:items-start tw:gap-[14px]">
              <input
                type="checkbox"
                checked={draft[key as 'practice' | 'tests']}
                onChange={(e) => {
                  setDraft({ ...draft, [key]: e.target.checked });
                  setMessage(false);
                }}
                className="tw:mt-[5px]"
              />
              <span>
                <strong className="tw:block tw:mb-[8px] tw:text-[18px]">
                  {label}
                </strong>
                <span className="tw:text-[16px] tw:text-(--muted)">
                  {description}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
        <Notice>
          Отключение типа запрещает новые попытки, но не отменяет начатые.
        </Notice>
      </section>
      <section className={`${panel} tw:mt-[24px] tw:grid tw:gap-[24px]`}>
        <h2 className="tw:text-[26px]">Кто проверяет работы</h2>
        <fieldset
          disabled={!canEdit}
          className="tw:m-0 tw:grid tw:gap-[12px] tw:border-0 tw:p-0"
        >
          {[
            [
              'teacher',
              'Только преподаватель',
              'В очередь попадают сданные работы без преподавательского ревью.',
            ],
            [
              'ai',
              'Только ИИ',
              'Ручная очередь не формируется. Работы доступны во «Всех попытках».',
            ],
            [
              'hybrid',
              'ИИ + преподаватель',
              'В очередь попадают работы с готовым ИИ-ревью и без преподавательского.',
            ],
          ].map(([key, label, description]) => (
            <label
              key={key}
              className={`tw:flex tw:gap-[14px] tw:rounded-[14px] tw:border tw:border-solid tw:p-[20px] ${draft.policy === key ? 'tw:border-(--eyebrow) tw:bg-(--navigation-active)' : 'tw:border-(--line)'}`}
            >
              <input
                type="radio"
                name="evaluation-policy"
                checked={draft.policy === key}
                onChange={() => {
                  setDraft({ ...draft, policy: key as Settings['policy'] });
                  setMessage(false);
                }}
              />
              <span>
                <strong className="tw:mb-[8px] tw:block">{label}</strong>
                <span className="tw:text-[16px] tw:leading-[1.7] tw:text-(--muted)">
                  {description}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
        <Notice warning>
          Новая политика может повлиять на сданные, но ещё не обработанные
          работы. В демо изменения перестраивают очередь.
        </Notice>
      </section>
      <footer className="tw:mt-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px]">
        <p role="status" className="tw:text-[16px] tw:text-(--muted)">
          {message
            ? 'Настройки сохранены в демо.'
            : dirty
              ? 'Есть несохранённые изменения.'
              : 'Изменения вступят в силу после сохранения.'}
        </p>
        {canEdit && (
          <div className="tw:flex tw:gap-[10px]">
            <Button
              disabled={!dirty}
              onClick={() => {
                setDraft(saved);
                setMessage(false);
              }}
            >
              Отменить изменения
            </Button>
            <Button primary disabled={!dirty} onClick={() => setConfirm(true)}>
              Сохранить настройки
            </Button>
          </div>
        )}
      </footer>
      <ConfirmDialog
        open={confirm}
        title="Сохранить настройки?"
        description="Новая политика изменит состав демонстрационной очереди проверок. Уже сохранённые ревью останутся."
        onCancel={() => setConfirm(false)}
        onConfirm={() => {
          setSettings(draft);
          setConfirm(false);
          setMessage(true);
        }}
      />
    </>
  );
}
