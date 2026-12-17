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
import { MAX_FILE_SIZE_LABEL } from '../config/constants';
import { lessonInsertion } from '../lib/assembly';
import { buildGraph, structureSignature, type FlowNode } from '../lib/graph';
import { nodeId } from '../lib/helpers';
import { findFreeSlot } from '../lib/layout';
import { useDndCourseStore } from '../model/store';
import type { AssemblyCard, DropHint, Rect, XY } from '../model/types';
import {
  openAssembly,
  openLessonAssembly,
  requestLessonTransfer,
  requestMaterialAttach,
  requestLessonParking,
} from './assembly-actions';
import { Icon } from './icons';
import { nodeTypes } from './node-types';
import { useDndActions } from './dnd-actions';

type CanvasTarget =
  | { kind: 'module'; id: string; lessonId?: string; boundary: number }
  | { kind: 'course' | 'lesson' | 'material'; id: string };

interface CardDrop {
  hint?: DropHint;
  commit?: (position: XY) => void;
}

function cardFromNode(node: FlowNode): AssemblyCard | null {
  return node.type === 'lesson' || node.type === 'material'
    ? { kind: node.type, id: node.data.entityId }
    : null;
}

function lessonAt(target: CanvasTarget | null) {
  return target?.kind === 'lesson'
    ? target.id
    : target?.kind === 'module'
      ? target.lessonId
      : undefined;
}

const FIT_OPTIONS: FitViewOptions<FlowNode> = {
  padding: { x: '24px', top: '68px', bottom: '20px' },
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
          nodeColor={(node) => `var(--dnd-${node.type}-card, var(--dnd-node))`}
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
  assemblyDemo?: 'lesson' | 'module' | null;
}

function CanvasInner({
  isMobile,
  onOpenOrder,
  workspacePanel,
  assemblyDemo,
}: CanvasProps) {
  const rf = useReactFlow<FlowNode>();
  const nodesInitialized = useNodesInitialized();
  const signature = useDndCourseStore(structureSignature);
  const moduleCount = useDndCourseStore((state) => state.modules.length);
  const { pickFiles } = useDndActions();
  const floatingHeader = !isMobile;
  const fitOptions = floatingHeader ? FIT_OPTIONS : COMPACT_FIT_OPTIONS;
  const focusRequest = useDndCourseStore((state) => state.focusRequest);
  const hint = useDndCourseStore((state) => state.dropHint);
  const [fileOver, setFileOver] = useState(false);
  const dragging = useRef(false);
  const hasInitialFit = useRef(false);
  const stage = useRef<HTMLDivElement>(null);
  const demoCursor = useRef<SVGSVGElement>(null);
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
    if (!nodesInitialized || !canvas || hasInitialFit.current || assemblyDemo)
      return;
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
  }, [assemblyDemo, fitOptions, nodesInitialized, rf]);
  useEffect(() => {
    const canvas = stage.current;
    const cursor = demoCursor.current;
    if (!assemblyDemo || !nodesInitialized || !canvas || !cursor) return;

    const kind = assemblyDemo === 'lesson' ? 'material' : 'lesson';
    const [target, source] = rf
      .getNodes()
      .filter((node) => node.type === kind && !node.parentId);
    if (!source || !target) return;

    const originalViewport = rf.getViewport();
    const originalCourse = useDndCourseStore.getState().course?.id;
    const animations: Animation[] = [];
    let active = true;
    let sourceWrapper: HTMLElement | null = null;
    let targetCard: HTMLElement | null = null;
    let targetTimer = 0;
    let frame = 0;
    const openForm = () => {
      if (!active || useDndCourseStore.getState().course?.id !== originalCourse)
        return;
      animations.forEach((animation) => animation.cancel());
      sourceWrapper?.classList.remove('tw:z-[1100]!');
      targetCard?.classList.remove('tw:border-(--dnd-accent-ink)!');
      openAssembly(
        { kind, id: source.data.entityId },
        { kind, id: target.data.entityId },
      );
    };
    const reducedMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)',
    ).matches;
    const play = async () => {
      if (reducedMotion) {
        openForm();
        return;
      }
      const wide = window.innerWidth >= 900 && canvas.clientWidth >= 600;
      await rf.fitView({
        nodes: [target, source],
        maxZoom: 1,
        padding: {
          x: '24px',
          top: `${Math.min(60, canvas.clientHeight * 0.16)}px`,
          right: wide
            ? `${Math.min(390, canvas.clientWidth * 0.48)}px`
            : '24px',
          bottom: wide
            ? '24px'
            : `${Math.min(220, canvas.clientHeight * 0.44)}px`,
        },
      });
      if (!active) return;
      frame = window.requestAnimationFrame(() => {
        sourceWrapper = canvas.querySelector<HTMLElement>(
          `.react-flow__node[data-id="${source.id}"]`,
        );
        const sourceCard =
          sourceWrapper?.querySelector<HTMLElement>('.dnd-node');
        targetCard = canvas.querySelector<HTMLElement>(
          `.react-flow__node[data-id="${target.id}"] .dnd-node`,
        );
        if (!sourceCard || !targetCard) {
          openForm();
          return;
        }
        const bounds = canvas.getBoundingClientRect();
        const card = sourceCard.getBoundingClientRect();
        const { zoom } = rf.getViewport();
        const x = target.position.x - source.position.x + 8;
        const y = target.position.y - source.position.y + 8;
        const startX = card.left - bounds.left + card.width * 0.65;
        const startY = card.top - bounds.top + card.height * 0.55;
        const from = `translate(${startX}px, ${startY}px)`;
        const to = `translate(${startX + x * zoom}px, ${startY + y * zoom}px)`;
        const timing = { duration: 1650, fill: 'both' } as const;
        sourceWrapper?.classList.add('tw:z-[1100]!');
        const drag = sourceCard.animate(
          [
            { transform: 'translate(0, 0)', offset: 0 },
            {
              transform: 'translate(0, 0)',
              offset: 0.28,
              easing: 'ease-in-out',
            },
            { transform: `translate(${x}px, ${y}px)`, offset: 0.78 },
            { transform: `translate(${x}px, ${y}px)`, offset: 1 },
          ],
          timing,
        );
        animations.push(
          drag,
          cursor.animate(
            [
              { transform: from, opacity: 0, offset: 0 },
              { transform: from, opacity: 1, offset: 0.18 },
              {
                transform: from,
                opacity: 1,
                offset: 0.28,
                easing: 'ease-in-out',
              },
              { transform: to, opacity: 1, offset: 0.78 },
              { transform: to, opacity: 1, offset: 1 },
            ],
            timing,
          ),
        );
        targetTimer = window.setTimeout(() => {
          targetCard?.classList.add('tw:border-(--dnd-accent-ink)!');
        }, timing.duration * 0.65);
        void drag.finished.then(openForm, () => undefined);
      });
    };
    void play();
    return () => {
      active = false;
      window.cancelAnimationFrame(frame);
      window.clearTimeout(targetTimer);
      animations.forEach((animation) => animation.cancel());
      sourceWrapper?.classList.remove('tw:z-[1100]!');
      targetCard?.classList.remove('tw:border-(--dnd-accent-ink)!');
      if (
        !reducedMotion &&
        useDndCourseStore.getState().course?.id === originalCourse
      )
        void rf.setViewport(originalViewport);
    };
  }, [assemblyDemo, nodesInitialized, rf]);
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

  const rectOf = (node: FlowNode): Rect => ({
    ...(rf.getInternalNode(node.id)?.internals.positionAbsolute ??
      node.position),
    width: node.width ?? 0,
    height: node.height ?? 0,
  });

  function targetAt(screen: XY, excludedId?: string): CanvasTarget | null {
    const point = rf.screenToFlowPosition(screen);
    const all = rf.getNodes().filter((node) => node.id !== excludedId);
    const root = all.find(
      (node) => !node.parentId && contains(rectOf(node), point),
    );
    if (!root) return null;
    const id = root.data.entityId;
    if (root.type !== 'module') {
      return root.type === 'course' ||
        root.type === 'lesson' ||
        root.type === 'material'
        ? { kind: root.type, id }
        : null;
    }
    const module = useDndCourseStore
      .getState()
      .modules.find((item) => item.id === id);
    if (!module) return null;
    const children = all.filter((node) => node.parentId === root.id);
    const lesson = children.find((node) => contains(rectOf(node), point));
    const next = children.find((node) => {
      const bounds = rectOf(node);
      return point.y < bounds.y + bounds.height / 2;
    });
    const boundary = next
      ? module.lessonIds.indexOf(next.data.entityId)
      : module.lessonIds.length;
    return { kind: 'module', id, lessonId: lesson?.data.entityId, boundary };
  }

  function planCardDrop(
    source: AssemblyCard,
    target: CanvasTarget | null,
    assigned: boolean,
  ): CardDrop | null {
    const state = useDndCourseStore.getState();
    if (source.kind === 'lesson') {
      if (!target && assigned) {
        return {
          hint: {
            targetId: null,
            valid: true,
            label: 'Отпустите на свободном месте, чтобы вынести урок из модуля',
          },
          commit: (position) => requestLessonParking(source.id, position),
        };
      }
      if (target?.kind === 'module') {
        const module = state.modules.find((item) => item.id === target.id);
        if (!module) return {};
        const { index, changed } = lessonInsertion(
          module.lessonIds,
          source.id,
          target.boundary,
        );
        if (!changed) return {};
        return {
          hint: {
            targetId: nodeId.module(module.id),
            valid: true,
            index,
            boundary: target.boundary,
            label: module.title + ' · позиция ' + (index + 1),
          },
          commit: () => {
            requestLessonTransfer(source.id, module.id, target.boundary);
          },
        };
      }
      if (target?.kind === 'lesson' && !assigned) {
        const hint = {
          targetId: nodeId.lesson(target.id),
          valid: true,
          label: 'Отпустите, чтобы собрать модуль',
        };
        return {
          hint,
          commit: () => openAssembly(source, { kind: 'lesson', id: target.id }),
        };
      }
      return null;
    }

    const material = state.materials.find((item) => item.id === source.id);
    if (!target || material?.status !== 'ready' || material.lessonId)
      return null;
    const lessonId = lessonAt(target);
    if (lessonId) {
      const check = state.validateMaterialsForLesson([source.id], lessonId);
      return check.ok
        ? {
            hint: {
              targetId: nodeId.lesson(lessonId),
              valid: true,
              label: 'Отпустите, чтобы добавить материал в конец урока',
            },
            commit: () => requestMaterialAttach(source.id, lessonId),
          }
        : {
            hint: {
              targetId: nodeId.lesson(lessonId),
              valid: false,
              reason: check.reason,
            },
          };
    }
    if (target.kind === 'material') {
      const check = state.validateMaterialsForLesson([target.id, source.id]);
      return check.ok
        ? {
            hint: {
              targetId: nodeId.material(target.id),
              valid: true,
              label: 'Отпустите, чтобы собрать урок',
            },
            commit: () =>
              openAssembly(source, { kind: 'material', id: target.id }),
          }
        : {
            hint: {
              targetId: nodeId.material(target.id),
              valid: false,
              reason: check.reason,
            },
          };
    }
    return null;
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
    const bounds = stage.current?.getBoundingClientRect();
    if (
      !client ||
      !bounds ||
      state.confirm ||
      state.moduleDialog ||
      state.materialPicker ||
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

    const visibleOrigin = rf.screenToFlowPosition({
      x: bounds.left + 10,
      y: bounds.top + 10,
    });
    const moved = rectOf(node);
    const position = {
      x: Math.round(Math.max(moved.x, visibleOrigin.x)),
      y: Math.round(Math.max(moved.y, visibleOrigin.y)),
    };
    const source = cardFromNode(node);
    const plan =
      source &&
      planCardDrop(source, targetAt(client, node.id), Boolean(node.parentId));
    if (plan) {
      restore();
      if (plan.commit) {
        plan.commit(position);
        if (plan.hint?.targetId && useDndCourseStore.getState().confirm)
          state.setDropHint(plan.hint);
      } else if (plan.hint?.reason) {
        state.toast('warning', plan.hint.reason);
      }
      return;
    }
    if (node.parentId) {
      state.toast(
        'info',
        'Отпустите урок на свободном месте полотна или внутри модуля.',
      );
      return restore();
    }

    const roots = graph.filter((item) => !item.parentId);
    const origin = roots.find((item) => item.id === node.id)?.position;
    if (origin?.x === position.x && origin.y === position.y) return restore();
    const free = findFreeSlot(
      position,
      { width: moved.width, height: moved.height },
      roots
        .filter((item) => item.id !== node.id)
        .map((item) => ({
          ...item.position,
          width: item.width ?? 0,
          height: item.height ?? 0,
        })),
    );
    if (free.y !== position.y) {
      state.toast('info', 'Отпустите карточку на свободном месте полотна.');
      return restore();
    }
    const positions = Object.fromEntries(
      roots.map((item) => [item.id, item.position]),
    );
    positions[node.id] = position;
    state.setPositions(positions);
    state.announce(
      node.type === 'module'
        ? 'Модуль перемещён. Новый порядок сохранён.'
        : 'Карточка перемещена.',
    );
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    if (
      !event.dataTransfer.types.includes('Files') ||
      (event.target instanceof Element &&
        event.target.closest('.dnd-modal-backdrop'))
    )
      return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'copy';
    setFileOver(true);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    if (
      !event.dataTransfer.files.length ||
      (event.target instanceof Element &&
        event.target.closest('.dnd-modal-backdrop'))
    )
      return;
    event.preventDefault();
    setFileOver(false);
    const point = { x: event.clientX, y: event.clientY };
    const target = targetAt(point);
    useDndCourseStore.getState().addFiles(event.dataTransfer.files, {
      position: target ? null : rf.screenToFlowPosition(point),
      attachToLessonId: lessonAt(target),
    });
  }

  return (
    <div className="tw:relative tw:flex tw:h-full tw:min-h-0 tw:flex-col tw:[--canvas-gutter:clamp(12px,2vw,30px)] tw:pr-(--canvas-gutter) tw:pb-[12px] tw:max-700:[--canvas-gutter:8px]">
      <div
        className={
          'tw:pointer-events-none tw:flex tw:flex-wrap tw:items-center tw:justify-end tw:gap-[6px] tw:py-[10px] tw:pl-(--canvas-gutter) ' +
          (floatingHeader
            ? 'tw:absolute tw:inset-x-0 tw:top-0 tw:z-10 tw:pr-(--canvas-gutter)'
            : '')
        }
      >
        <button
          type="button"
          className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:pointer-events-auto tw:bg-(--dnd-panel)!"
          onClick={() => openLessonAssembly()}
        >
          <Icon name="plus" size={16} /> Урок с нуля
        </button>
        <button
          type="button"
          data-help="dnd-upload-material"
          className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:pointer-events-auto tw:bg-(--dnd-panel)!"
          data-tip={'Документы до ' + MAX_FILE_SIZE_LABEL + ' на файл'}
          onClick={() => pickFiles()}
        >
          <Icon name="upload" size={16} /> Загрузить материал
        </button>
        {moduleCount > 0 ? (
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:pointer-events-auto tw:bg-(--dnd-panel)!"
            onClick={onOpenOrder}
          >
            <Icon name="list" size={16} /> Порядок модулей
          </button>
        ) : null}
      </div>
      <div
        ref={stage}
        className="dnd-canvas tw:relative tw:min-h-0 tw:flex-1 tw:overflow-clip tw:[&_.react-flow]:overflow-clip! tw:[&_.react-flow__pane]:cursor-grab tw:[&_.react-flow__pane.dragging]:cursor-grabbing tw:[&_.react-flow__node.dragging]:z-[1100]! tw:max-767:min-h-[240px]"
        onDragEnter={onDragOver}
        onDragOver={onDragOver}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null))
            setFileOver(false);
        }}
        onDrop={onDrop}
      >
        <ReactFlow
          nodes={nodes}
          nodeTypes={nodeTypes}
          nodesConnectable={false}
          panOnDrag={[0, 1, 2]}
          elementsSelectable={false}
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
            const state = useDndCourseStore.getState();
            state.setDropHint(null);
            state.setDragCard(cardFromNode(node));
          }}
          onNodeDrag={(event, node) => {
            const point = pointerPosition(event);
            const source = cardFromNode(node);
            if (!point || !source) return;
            const state = useDndCourseStore.getState();
            const plan = planCardDrop(
              source,
              targetAt(point, node.id),
              Boolean(node.parentId),
            );
            const next = plan?.hint ?? null;
            if (JSON.stringify(state.dropHint) !== JSON.stringify(next))
              state.setDropHint(next);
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
        {assemblyDemo ? (
          <svg
            ref={demoCursor}
            aria-hidden="true"
            width="24"
            height="26"
            viewBox="0 0 19 21"
            className="tw:pointer-events-none tw:absolute tw:top-0 tw:left-0 tw:z-[12] tw:fill-(--dnd-text) tw:stroke-(--dnd-panel) tw:stroke-2 tw:opacity-0"
          >
            <path d="M3 2v14l4-3 3 6 3-1-3-6h5L3 2Z" />
          </svg>
        ) : null}
        {hint?.label || hint?.reason ? (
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
