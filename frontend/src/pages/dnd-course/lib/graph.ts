import type { Node } from '@xyflow/react';
import { MODULE_LAYOUT, NODE_SIZE } from '../config/constants';
import { nodeId } from './helpers';
import {
  collapsedModuleHeight,
  lessonOffsetInModule,
  moduleHeight,
  modulesColumn,
} from './layout';
import type { DndDraft } from '../model/types';

export interface NodeData extends Record<string, unknown> {
  entityId: string;
  collapsed?: boolean;
  onToggle?: () => void;
}

export type FlowNode = Node<NodeData>;

type GraphState = Pick<DndDraft, 'modules' | 'positions'>;

export function structureSignature(state: GraphState): string {
  return JSON.stringify([
    state.modules.map(({ id, order, lessonIds }) => [id, order, lessonIds]),
    state.positions,
  ]);
}

export function buildGraph(
  state: GraphState,
  collapsedIds: ReadonlySet<string>,
  toggleModule: (id: string) => void,
): FlowNode[] {
  return modulesColumn(state.modules, state.positions).flatMap(
    ({ id, x, y }) => {
      const module = state.modules.find((item) => item.id === id);
      if (!module) return [];
      const key = nodeId.module(id);
      const collapsed = collapsedIds.has(id);
      const height = collapsed
        ? collapsedModuleHeight(module.lessonIds.length)
        : moduleHeight(module.lessonIds.length);
      const area: FlowNode = {
        id: key,
        type: 'module',
        position: { x, y },
        data: { entityId: id, collapsed, onToggle: () => toggleModule(id) },
        dragHandle: '.dnd-module-head',
        style: { width: MODULE_LAYOUT.width, height },
        width: MODULE_LAYOUT.width,
        height,
        zIndex: 0,
      };
      return collapsed
        ? [area]
        : [
            area,
            ...module.lessonIds.map((lessonId, index): FlowNode => ({
              id: nodeId.lesson(lessonId),
              type: 'lesson',
              parentId: key,
              position: lessonOffsetInModule(index),
              data: { entityId: lessonId },
              style: NODE_SIZE.lesson,
              width: NODE_SIZE.lesson.width,
              height: NODE_SIZE.lesson.height,
              zIndex: 1,
            })),
          ];
    },
  );
}
