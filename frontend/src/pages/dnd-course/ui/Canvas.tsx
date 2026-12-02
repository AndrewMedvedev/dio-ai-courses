import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type ReactNode,
} from 'react';
import {
  applyNodeChanges,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  useViewport,
  type FitViewOptions,
} from '@xyflow/react';
import './xyflow.css';
import {
  DRAG_MIME,
  FREE_LESSONS_DROP_TARGET,
  MODULE_LAYOUT,
} from '../config/constants';
import { lessonInsertion } from '../lib/assembly';
import { buildGraph, structureSignature, type FlowNode } from '../lib/graph';
import { countLabel, nodeId, WORDS } from '../lib/helpers';
import { useDndCourseStore } from '../model/store';
import type { AssemblyCard, DropHint, Rect, XY } from '../model/types';
import {
  openLessonAssembly,
  requestLessonTransfer,
  requestMaterialAttach,
  requestLessonParking,
} from './assembly-actions';
import { Icon } from './icons';
import { nodeTypes } from './node-types';
import { FirstMaterial, WorkspaceTrays } from './WorkspaceTrays';

interface CanvasTarget {
  moduleId: string;
  lessonId?: string;
  boundary: number;
}

const FIT_OPTIONS: FitViewOptions<FlowNode> = {
  padding: { x: '24px', top: '100px', bottom: '18px' },
  maxZoom: 1,
};
const COMPACT_FIT_OPTIONS = { padding: 0.07, maxZoom: 1 };

function contains(rect: Rect, point: XY) {
  return (
    point.x >= rect.x &&
    point.x <= rect.x + rect.width &&
    point.y >= rect.y &&
    point.y <= rect.y + rect.height
  );
}

function pointerPosition(event: MouseEvent | TouchEvent): XY | null {
  const pointer =
    'clientX' in event ? event : (event.changedTouches[0] ?? event.touches[0]);
  return pointer ? { x: pointer.clientX, y: pointer.clientY } : null;
}

function ZoomControls({
  fitOptions,
}: {
  fitOptions: FitViewOptions<FlowNode>;
}) {
  const { zoomIn, zoomOut, fitView, zoomTo, setCenter } =
    useReactFlow<FlowNode>();
  const { zoom } = useViewport();
  const [mapOpen, setMapOpen] = useState(true);
  return (
    <>
      {mapOpen ? (
        <MiniMap
          className="dnd-minimap tw:right-[11px] tw:bottom-[58px] tw:m-0 tw:origin-bottom-right tw:overflow-hidden tw:rounded-[10px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:max-700:scale-[0.8]"
          style={{ width: 148, height: 84 }}
          ariaLabel="Мини-карта полотна"
          nodeClassName={(node) => `dnd-minimap-node is-${node.type}`}
          nodeBorderRadius={5}
          maskColor="color-mix(in srgb, var(--dnd-muted) 13%, transparent)"
          maskStrokeColor="var(--dnd-border-strong)"
          maskStrokeWidth={1}
          onClick={(_, point) =>
            void setCenter(point.x, point.y, { zoom, duration: 160 })
          }
          pannable
          zoomable
        />
      ) : null}
      <div
        data-help="dnd-zoom"
        className="tw:absolute tw:right-[11px] tw:bottom-[11px] tw:z-5 tw:flex tw:items-center tw:gap-[2px] tw:rounded-[10px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:p-[3px]"
      >
        <button
          type="button"
          className="dnd-icon-btn dnd-icon-btn--sm"
          aria-label="Уменьшить масштаб"
          data-tip="Уменьшить масштаб"
          onClick={() => void zoomOut({ duration: 160 })}
        >
          <Icon name="zoomOut" size={16} />
        </button>
        <button
          type="button"
          className="dnd-btn dnd-btn--ghost dnd-btn--sm"
          aria-label="Сбросить масштаб"
          data-tip="Вернуть масштаб 100%"
          onClick={() => void zoomTo(1, { duration: 160 })}
        >
          {Math.round(zoom * 100)}%
        </button>
        <button
          type="button"
          className="dnd-icon-btn dnd-icon-btn--sm"
          aria-label="Увеличить масштаб"
          data-tip="Увеличить масштаб"
          onClick={() => void zoomIn({ duration: 160 })}
        >
          <Icon name="zoomIn" size={16} />
        </button>
        <button
          type="button"
          className="dnd-icon-btn dnd-icon-btn--sm"
          aria-label="Вписать полотно"
          data-tip="Показать все модули"
          onClick={() => void fitView({ ...fitOptions, duration: 220 })}
        >
          <Icon name="fit" size={16} />
        </button>
        <button
          type="button"
          className="dnd-icon-btn dnd-icon-btn--sm tw:aria-pressed:bg-(--dnd-accent-soft)!"
          aria-label="Мини-карта полотна"
          aria-pressed={mapOpen}
          data-tip={mapOpen ? 'Скрыть мини-карту' : 'Показать мини-карту'}
          onClick={() => setMapOpen((open) => !open)}
        >
          <Icon name="map" size={16} />
        </button>
      </div>
    </>
  );
}

interface CanvasProps {
  isMobile: boolean;
  onOpenOrder: () => void;
  workspacePanel?: ReactNode;
}

function CanvasInner({ isMobile, onOpenOrder, workspacePanel }: CanvasProps) {
  const rf = useReactFlow<FlowNode>();
  const nodesInitialized = useNodesInitialized();
  const signature = useDndCourseStore(structureSignature);
  const title = useDndCourseStore((state) => state.course?.title);
  const materialCount = useDndCourseStore((state) => state.materials.length);
  const hasReadyMaterial = useDndCourseStore((state) =>
    state.materials.some((item) => item.status === 'ready' && !item.lessonId),
  );
  const moduleCount = useDndCourseStore((state) => state.modules.length);
  const lessonCount = useDndCourseStore((state) => state.lessons.length);
  const assignedCount = useDndCourseStore((state) =>
    state.modules.reduce((total, module) => total + module.lessonIds.length, 0),
  );
  const freeLessonCount = lessonCount - assignedCount;
  const floatingHeader = moduleCount > 0 && !isMobile;
  const fitOptions = floatingHeader ? FIT_OPTIONS : COMPACT_FIT_OPTIONS;
  const focusRequest = useDndCourseStore((state) => state.focusRequest);
  const hint = useDndCourseStore((state) => state.dropHint);
  const [fileOver, setFileOver] = useState(false);
  const dragging = useRef(false);
  const hasInitialFit = useRef(false);
  const stage = useRef<HTMLDivElement>(null);
  const graph = useMemo(
    () => buildGraph(useDndCourseStore.getState()),
    // The signature tracks structural changes, avoiding graph rebuilds while dragging.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [signature],
  );
  const [nodes, setNodes] = useState(graph);
  useEffect(() => {
    if (!dragging.current) setNodes(graph);
  }, [graph]);
  useEffect(() => {
    const canvas = stage.current;
    if (!nodesInitialized || !canvas || hasInitialFit.current) return;
    let timer = 0;
    const observer = new ResizeObserver(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        observer.disconnect();
        if (hasInitialFit.current || !canvas.clientHeight) return;
        hasInitialFit.current = true;
        void rf.fitView(fitOptions);
      }, 120);
    });
    observer.observe(canvas);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, [fitOptions, nodesInitialized, rf]);
  useEffect(() => {
    if (!focusRequest) return;
    const frame = window.setTimeout(() => {
      const known = focusRequest.ids.filter((id) => rf.getNode(id));
      if (known.length)
        void rf.fitView({
          nodes: known.map((id) => ({ id })),
          maxZoom: 1,
          padding: 0.25,
          duration: 250,
        });
    }, 90);
    return () => window.clearTimeout(frame);
  }, [focusRequest, rf]);
  useEffect(
    () => () => {
      const state = useDndCourseStore.getState();
      state.setDropHint(null);
      state.setDragCard(null);
    },
    [],
  );

  const available = Boolean(materialCount || lessonCount || moduleCount);
  const rectOf = (node: FlowNode): Rect => ({
    ...(rf.getInternalNode(node.id)?.internals.positionAbsolute ??
      node.position),
    width: node.width ?? 0,
    height: node.height ?? 0,
  });

  function overLessonTray(point: XY) {
    const tray = stage.current?.parentElement?.querySelector(
      '[data-dnd-free-lessons]',
    );
    const rect = tray?.getBoundingClientRect();
    return Boolean(rect && contains(rect, point));
  }

  function targetAt(screen: XY, excludeLesson?: string): CanvasTarget | null {
    if (stage.current) {
      const bounds = stage.current.getBoundingClientRect();
      if (
        !contains(
          {
            x: bounds.left,
            y: bounds.top,
            width: bounds.width,
            height: bounds.height,
          },
          screen,
        )
      )
        return null;
    }
    const point = rf.screenToFlowPosition(screen);
    const all = rf.getNodes();
    const area = [...all]
      .reverse()
      .find((node) => node.type === 'module' && contains(rectOf(node), point));
    if (!area) return null;
    const moduleId = area.data.entityId;
    const module = useDndCourseStore
      .getState()
      .modules.find((item) => item.id === moduleId);
    if (!module) return null;
    const children = all.filter(
      (node) =>
        node.parentId === area.id && node.data.entityId !== excludeLesson,
    );
    const lesson = children.find((node) => contains(rectOf(node), point));
    const next = children.find((node) => {
      const b = rectOf(node);
      return point.y < b.y + b.height / 2;
    });
    const index = next
      ? module.lessonIds.indexOf(next.data.entityId)
      : module.lessonIds.length;
    return { moduleId, lessonId: lesson?.data.entityId, boundary: index };
  }

  function showTarget(source: AssemblyCard, target: CanvasTarget | null) {
    const state = useDndCourseStore.getState();
    const module =
      target && state.modules.find((item) => item.id === target.moduleId);
    let next: DropHint | null = null;
    if (target && module && source.kind === 'lesson') {
      const { index, changed } = lessonInsertion(
        module.lessonIds,
        source.id,
        target.boundary,
      );
      if (changed)
        next = {
          targetId: nodeId.module(module.id),
          valid: true,
          index,
          boundary: target.boundary,
          label: module.title + ' · позиция ' + (index + 1),
        };
    } else if (target && module) {
      const check = target.lessonId
        ? state.validateMaterialsForLesson([source.id], target.lessonId)
        : null;
      next = check?.ok
        ? {
            targetId: nodeId.lesson(target.lessonId ?? ''),
            valid: true,
            label: 'Отпустите, чтобы добавить материал к уроку',
          }
        : {
            targetId: nodeId.module(module.id),
            valid: false,
            reason:
              check?.reason ?? 'Перетащите материал на урок внутри модуля.',
          };
    }
    if (!target && source.kind === 'material')
      next = {
        valid: true,
        targetId: null,
        label: 'Отпустите материал на полотне, чтобы создать урок',
      };
    const current = state.dropHint;
    if (JSON.stringify(current) !== JSON.stringify(next))
      state.setDropHint(next);
  }

  function applyDrop(source: AssemblyCard, target: CanvasTarget | null) {
    if (!target) {
      if (source.kind === 'material') {
        openLessonAssembly([source.id]);
        return;
      }
      if (
        source.kind === 'lesson' &&
        useDndCourseStore
          .getState()
          .modules.some((item) => item.lessonIds.includes(source.id))
      ) {
        useDndCourseStore
          .getState()
          .toast('info', 'Урок остался в своём модуле.');
      }
      return;
    }
    if (source.kind === 'lesson') {
      if (requestLessonTransfer(source.id, target.moduleId, target.boundary))
        showTarget(source, target);
    } else if (target.lessonId)
      requestMaterialAttach(source.id, target.lessonId);
    else
      useDndCourseStore
        .getState()
        .toast('warning', 'Перетащите материал на урок внутри модуля.');
  }

  function stopNodeDrag(event: MouseEvent | TouchEvent, node: FlowNode) {
    dragging.current = false;
    const state = useDndCourseStore.getState();
    state.setDropHint(null);
    state.setDragCard(null);
    const restore = () =>
      setNodes(
        graph.map((item) =>
          item.id === node.id
            ? {
                ...item,
                className:
                  'tw:[&:not(.dragging)]:transition-transform tw:duration-200 tw:ease-out tw:motion-reduce:transition-none',
              }
            : item,
        ),
      );
    const client = pointerPosition(event);
    if (!client || state.confirm || state.moduleDialog || state.materialPicker)
      return restore();
    if (node.type === 'lesson') {
      restore();
      if (overLessonTray(client)) {
        requestLessonParking(node.data.entityId);
        return;
      }
      applyDrop(
        { kind: 'lesson', id: node.data.entityId },
        targetAt(client, node.data.entityId),
      );
      return;
    }
    const origin = graph.find((item) => item.id === node.id);
    if (!origin || node.type !== 'module') return restore();
    const bounds = stage.current?.getBoundingClientRect();
    if (
      !bounds ||
      !contains(
        {
          x: bounds.left,
          y: bounds.top,
          width: bounds.width,
          height: bounds.height,
        },
        client,
      )
    )
      return restore();
    const visibleTop = rf.screenToFlowPosition({
      x: bounds.left,
      y: bounds.top + 10,
    }).y;
    const x = node.position.x;
    const y = Math.max(node.position.y, visibleTop);
    if (Math.hypot(x - origin.position.x, y - origin.position.y) < 3)
      return restore();
    const moved = {
      x,
      y,
      width: node.width ?? MODULE_LAYOUT.width,
      height: node.height ?? 0,
    };
    const areas = graph.filter((item) => item.type === 'module');
    if (
      areas.some((item) => {
        if (item.id === node.id) return false;
        const rect = rectOf(item);
        return (
          moved.x < rect.x + rect.width &&
          moved.x + moved.width > rect.x &&
          moved.y < rect.y + rect.height &&
          moved.y + moved.height > rect.y
        );
      })
    ) {
      state.toast('info', 'Отпустите модуль на свободном месте полотна.');
      return restore();
    }
    const positions = Object.fromEntries(
      areas.map((item) => [item.id, item.position]),
    );
    positions[node.id] = { x: Math.round(x), y: Math.round(y) };
    state.setPositions(positions);
    state.announce('Модуль перемещён. Порядок курса сохранён.');
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    if (
      event.target instanceof Element &&
      event.target.closest('.dnd-modal-backdrop')
    )
      return;
    const hasFiles = event.dataTransfer.types.includes('Files');
    const card = useDndCourseStore.getState().dragCard;
    if (!hasFiles && (!card || !event.dataTransfer.types.includes(DRAG_MIME)))
      return;
    event.preventDefault();
    event.dataTransfer.dropEffect = hasFiles ? 'copy' : 'move';
    if (hasFiles) setFileOver(true);
    else if (card)
      showTarget(
        card,
        targetAt(
          { x: event.clientX, y: event.clientY },
          card.kind === 'lesson' ? card.id : undefined,
        ),
      );
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    if (
      event.target instanceof Element &&
      event.target.closest('.dnd-modal-backdrop')
    )
      return;
    const state = useDndCourseStore.getState();
    const card = state.dragCard;
    if (
      !event.dataTransfer.files.length &&
      (!card || !event.dataTransfer.types.includes(DRAG_MIME))
    )
      return;
    event.preventDefault();
    setFileOver(false);
    state.setDropHint(null);
    const target = targetAt(
      { x: event.clientX, y: event.clientY },
      card?.kind === 'lesson' ? card.id : undefined,
    );
    if (event.dataTransfer.files.length) {
      state.addFiles(event.dataTransfer.files, {
        attachToLessonId: target?.lessonId,
      });
    } else if (card) {
      state.setDragCard(null);
      applyDrop(card, target);
    }
  }

  return (
    <div className="tw:relative tw:flex tw:h-full tw:min-h-0 tw:flex-col tw:gap-[10px] tw:[--canvas-gutter:clamp(12px,2vw,30px)] tw:px-(--canvas-gutter) tw:pb-[16px] tw:max-767:h-auto tw:max-767:min-h-full tw:max-700:[--canvas-gutter:4px] tw:max-700:pb-[6px]">
      <div
        className={
          'tw:flex tw:min-w-0 tw:flex-wrap tw:items-center tw:justify-between tw:gap-[8px_16px] tw:pt-[clamp(14px,1.8vw,26px)] ' +
          (floatingHeader
            ? 'tw:pointer-events-none tw:absolute tw:inset-x-(--canvas-gutter) tw:top-0'
            : '')
        }
      >
        <div className="tw:relative tw:z-1 tw:min-w-0">
          <h2
            className="tw:m-0 tw:truncate tw:text-[clamp(21px,2.4vw,32px)]! tw:leading-[1.25]! tw:font-bold tw:tracking-[-0.035em]! tw:text-(--dnd-heading) tw:[font-family:Unbounded,Manrope,sans-serif]! tw:max-700:whitespace-normal tw:max-700:wrap-anywhere"
            title={title}
          >
            {title}
          </h2>
          <p className="tw:mt-[7px] tw:mb-0 tw:text-[14px]! tw:leading-snug! tw:text-(--dnd-muted)">
            {moduleCount > 0
              ? [
                  countLabel(moduleCount, WORDS.module),
                  countLabel(assignedCount, WORDS.lesson) + ' в курсе',
                  freeLessonCount > 0 ? freeLessonCount + ' без модуля' : '',
                ]
                  .filter(Boolean)
                  .join(' · ')
              : freeLessonCount > 0
                ? countLabel(freeLessonCount, WORDS.lesson) + ' без модуля'
                : available
                  ? 'Материалы курса'
                  : 'Курс создан'}
          </p>
        </div>
        {moduleCount > 0 ? (
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:pointer-events-auto tw:relative tw:z-10 tw:min-h-[38px]! tw:shrink-0 tw:bg-(--dnd-panel)!"
            onClick={onOpenOrder}
          >
            <Icon name="list" size={16} />
            Порядок курса
          </button>
        ) : null}
      </div>
      <div
        ref={stage}
        className="dnd-canvas tw:relative tw:min-h-0 tw:flex-1 tw:ml-[calc(-1*var(--canvas-gutter))] tw:overflow-clip tw:[&_.react-flow]:overflow-clip! tw:[&_.react-flow__pane]:cursor-grab tw:[&_.react-flow__pane.dragging]:cursor-grabbing tw:[&_.react-flow__node-lesson.dragging]:z-[1100]! tw:max-767:min-h-[240px]"
        onDragEnter={onDragOver}
        onDragOver={onDragOver}
        onDragLeave={(event) => {
          if (
            !event.currentTarget.contains(event.relatedTarget as Node | null)
          ) {
            setFileOver(false);
            useDndCourseStore.getState().setDropHint(null);
          }
        }}
        onDrop={onDrop}
      >
        {moduleCount > 0 ? (
          <ReactFlow
            nodes={nodes}
            nodeTypes={nodeTypes}
            nodesConnectable={false}
            panOnDrag={[0, 1, 2]}
            selectNodesOnDrag={false}
            onNodesChange={(changes) =>
              setNodes((current) =>
                applyNodeChanges(
                  changes.filter((change) => change.type !== 'remove'),
                  current,
                ),
              )
            }
            onNodeDragStart={(_, node) => {
              dragging.current = true;
              hasInitialFit.current = true;
              if (node.type === 'lesson')
                useDndCourseStore
                  .getState()
                  .setDragCard({ kind: 'lesson', id: node.data.entityId });
            }}
            onNodeDrag={(event, node) => {
              const point = pointerPosition(event);
              if (!point || node.type !== 'lesson') return;
              if (overLessonTray(point)) {
                if (
                  useDndCourseStore.getState().dropHint?.targetId !==
                  FREE_LESSONS_DROP_TARGET
                )
                  useDndCourseStore.getState().setDropHint({
                    targetId: FREE_LESSONS_DROP_TARGET,
                    valid: true,
                  });
              } else
                showTarget(
                  { kind: 'lesson', id: node.data.entityId },
                  targetAt(point, node.data.entityId),
                );
            }}
            onNodeDragStop={stopNodeDrag}
            onMoveStart={(event) => {
              if (event) hasInitialFit.current = true;
            }}
            onMoveEnd={(_, viewport) =>
              useDndCourseStore.getState().setViewport(viewport)
            }
            fitView
            fitViewOptions={fitOptions}
            aria-label="Холст конструктора курса"
            minZoom={0.25}
            maxZoom={2}
            panOnScroll
            autoPanOnNodeDrag={false}
            zoomOnPinch
            zoomOnDoubleClick={false}
            deleteKeyCode={null}
            nodeDragThreshold={5}
            elevateNodesOnSelect={false}
            multiSelectionKeyCode={null}
            selectionKeyCode={null}
            proOptions={{ hideAttribution: true }}
          >
            <ZoomControls fitOptions={fitOptions} />
          </ReactFlow>
        ) : (
          <div className="tw:grid tw:h-full tw:place-items-center tw:overflow-y-auto tw:p-[10px]">
            {!available ? (
              <FirstMaterial />
            ) : (
              <div className="tw:grid tw:max-w-[460px] tw:justify-items-center tw:gap-[10px] tw:text-center">
                <span className="tw:mb-[6px] tw:grid tw:size-[58px] tw:place-items-center tw:rounded-[15px] tw:bg-(--dnd-accent-soft) tw:text-(--dnd-accent-ink) tw:max-700:size-[44px]">
                  <Icon
                    name={
                      lessonCount
                        ? 'lesson'
                        : hasReadyMaterial
                          ? 'check'
                          : 'file'
                    }
                    size={28}
                  />
                </span>
                <h3 className="tw:m-0 tw:text-[clamp(18px,2vw,25px)]! tw:leading-snug! tw:font-extrabold tw:text-(--dnd-heading)">
                  {freeLessonCount > 1
                    ? 'Соберите первый модуль'
                    : freeLessonCount === 1
                      ? 'Из урока уже можно создать модуль'
                      : hasReadyMaterial
                        ? materialCount === 1
                          ? 'Первый материал загружен'
                          : 'Материалы готовы'
                        : 'Материалы курса'}
                </h3>
                <p className="tw:m-0 tw:text-[14px]! tw:leading-relaxed! tw:text-(--dnd-muted)">
                  {freeLessonCount > 1
                    ? 'Перетащите один свободный урок на другой или нажмите «Создать модуль».'
                    : freeLessonCount === 1
                      ? 'Нажмите «Создать модуль» в панели «Уроки без модуля».'
                      : hasReadyMaterial
                        ? 'В панели «Неиспользованные материалы» нажмите «Создать урок» или перетащите материал на полотно.'
                        : 'Готовые материалы появятся в нижней панели после обработки.'}
                </p>
              </div>
            )}
          </div>
        )}
        {hint?.label || (hint?.reason && !hint.targetId) ? (
          <div
            role="status"
            className={
              'tw:pointer-events-none tw:absolute tw:bottom-[12px] tw:left-[12px] tw:z-10 tw:flex tw:max-w-[calc(100%-24px)] tw:items-center tw:gap-[7px] tw:rounded-[9px] tw:border tw:border-solid tw:bg-(--dnd-panel) tw:p-[7px_10px] tw:text-[12px] tw:font-semibold ' +
              (hint.valid
                ? 'tw:border-(--dnd-accent-ink) tw:text-(--dnd-accent-ink)'
                : 'tw:border-(--dnd-error) tw:text-(--dnd-error)')
            }
          >
            <Icon name={hint.valid ? 'arrowRight' : 'alert'} size={15} />
            {hint.label || hint.reason}
          </div>
        ) : null}
        {fileOver ? (
          <div className="tw:pointer-events-none tw:absolute tw:inset-[5px] tw:z-15 tw:grid tw:place-items-center tw:rounded-[14px] tw:border-2 tw:border-dashed tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft) tw:p-[15px] tw:text-center tw:font-bold tw:text-(--dnd-accent-ink)">
            <span className="tw:flex tw:items-center tw:gap-[8px] tw:rounded-[9px] tw:bg-(--dnd-panel) tw:p-[10px]">
              <Icon name="upload" /> Отпустите файлы, чтобы загрузить материалы
            </span>
          </div>
        ) : null}
        {workspacePanel}
      </div>
      {available ? (
        <div className="tw:shrink-0 tw:min-1180:ml-[58px]">
          <WorkspaceTrays />
        </div>
      ) : null}
    </div>
  );
}

export function Canvas(props: CanvasProps) {
  return (
    <ReactFlowProvider>
      <CanvasInner {...props} />
    </ReactFlowProvider>
  );
}
