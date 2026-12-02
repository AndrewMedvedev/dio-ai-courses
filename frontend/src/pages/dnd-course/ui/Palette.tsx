import { useState } from 'react';
import { MATERIAL_STATUS, MAX_FILE_SIZE_LABEL } from '../config/constants';
import { formatBytes, nodeId } from '../lib/helpers';
import { useDndCourseStore } from '../model/store';
import { Modal, StatusPill } from './common';
import { useDndActions } from './dnd-actions';
import { Icon } from './icons';

export function Palette() {
  const materials = useDndCourseStore((state) => state.materials);
  const close = useDndCourseStore((state) => state.setPaletteOpen);
  const open = useDndCourseStore((state) => state.openInspector);
  const retry = useDndCourseStore((state) => state.retryMaterial);
  const addFiles = useDndCourseStore((state) => state.addFiles);
  const [fileOver, setFileOver] = useState(false);
  const { pickFiles, requestDelete } = useDndActions();

  return (
    <Modal
      title="Материалы курса"
      description={`Выберите или перетащите файлы. До ${MAX_FILE_SIZE_LABEL} на файл.`}
      icon="file"
      placement="workspace"
      onClose={() => close(false)}
      footer={
        <button
          type="button"
          className="dnd-btn dnd-btn--accent dnd-btn--sm"
          onClick={() => pickFiles()}
        >
          <Icon name="upload" size={16} /> Загрузить материал
        </button>
      }
    >
      <div
        className={`tw:mb-[10px] tw:flex tw:items-center tw:gap-[8px] tw:rounded-[8px] tw:border tw:border-dashed tw:p-[10px] tw:text-[13px] ${fileOver ? 'tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft)' : 'tw:border-(--dnd-border-strong) tw:text-(--dnd-muted)'}`}
        onDragOver={(event) => {
          if (!event.dataTransfer.types.includes('Files')) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = 'copy';
          setFileOver(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null))
            setFileOver(false);
        }}
        onDrop={(event) => {
          if (!event.dataTransfer.files.length) return;
          event.preventDefault();
          setFileOver(false);
          addFiles(Array.from(event.dataTransfer.files));
        }}
      >
        <Icon name="upload" size={16} /> Перетащите файлы сюда
      </div>
      <ul className="tw:m-0 tw:grid tw:min-h-0 tw:list-none tw:gap-[6px] tw:overflow-y-auto tw:p-0">
        {materials.map((material) => {
          const key = nodeId.material(material.id);
          const status =
            MATERIAL_STATUS[material.lessonId ? 'used' : material.status];
          return (
            <li
              key={key}
              className="tw:grid tw:min-w-0 tw:gap-[5px] tw:rounded-[9px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-node) tw:p-[7px]"
            >
              <button
                type="button"
                className="tw:flex tw:min-w-0 tw:items-center tw:gap-[7px] tw:border-0 tw:bg-transparent tw:p-[3px] tw:text-left tw:text-inherit tw:cursor-pointer"
                title={material.fileName}
                onClick={() => open(key, 'main')}
              >
                <Icon name="file" size={16} />
                <strong className="tw:truncate tw:text-[13px]!">
                  {material.fileName}
                </strong>
              </button>
              <div className="tw:flex tw:items-center tw:justify-between tw:gap-[4px]">
                <StatusPill tone={status.tone}>{status.short}</StatusPill>
                <span className="tw:text-[12px] tw:text-(--dnd-muted)">
                  {formatBytes(material.size)}
                </span>
                {!material.lessonId ? (
                  <span className="tw:ml-auto tw:flex">
                    {material.status === 'error' ? (
                      <button
                        type="button"
                        className="dnd-icon-btn dnd-icon-btn--sm"
                        aria-label={
                          'Повторить загрузку «' + material.fileName + '»'
                        }
                        onClick={() => {
                          if (!retry(material.id))
                            pickFiles({ replaceMaterialId: material.id });
                        }}
                      >
                        <Icon name="retry" size={16} />
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="dnd-icon-btn dnd-icon-btn--sm"
                      aria-label={
                        'Удалить материал «' + material.fileName + '»'
                      }
                      onClick={() => requestDelete(key)}
                    >
                      <Icon name="trash" size={15} />
                    </button>
                  </span>
                ) : null}
              </div>
              {material.error ? (
                <p className="tw:m-0 tw:text-[12px]! tw:text-(--dnd-error)">
                  {material.error}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      {!materials.length ? (
        <p className="tw:m-0 tw:text-[13px]! tw:text-(--dnd-muted)">
          Здесь будут видны статусы загруженных документов.
        </p>
      ) : null}
    </Modal>
  );
}
