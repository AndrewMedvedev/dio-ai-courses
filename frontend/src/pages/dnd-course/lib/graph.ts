import type { Node } from '@xyflow/react';
import { MODULE_LAYOUT, NODE_SIZE } from '../config/constants';
import { isFreeMaterial, nodeId } from './helpers';
import {
  lessonOffsetInModule,
  moduleHeight,
  modulesColumn,
  resolveFreePositions,
} from './layout';
import type { DndDraft } from '../model/types';

export interface NodeData extends Record<string, unknown> {
  entityId: string;
}

export type FlowNode = Node<NodeData>;

type GraphState = Pick<
  DndDraft,
  'course' | 'materials' | 'lessons' | 'modules' | 'positions'
>;

export function structureSignature(state: GraphState): string {
  return JSON.stringify([
    state.course?.id,
    state.modules.map(({ id, order, lessonIds }) => [id, order, lessonIds]),
    state.materials.filter(isFreeMaterial).map(({ id }) => id),
    state.lessons.map(({ id }) => id),
    state.positions,
  ]);
}

export function buildGraph(state: GraphState): FlowNode[] {
  const modules = modulesColumn(state.modules, state.positions).flatMap(
    ({ id, x, y }) => {
      const module = state.modules.find((item) => item.id === id);
      if (!module) return [];
      const key = nodeId.module(id);
      const height = moduleHeight(module.lessonIds.length);
      const area: FlowNode = {
        id: key,
        type: 'module',
        position: { x, y },
        data: { entityId: id },
        dragHandle: '.dnd-module-head',
        style: { width: MODULE_LAYOUT.width, height },
        width: MODULE_LAYOUT.width,
        height,
        zIndex: 0,
      };
      return [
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
  const positions = resolveFreePositions(state);
  const loose = (
    type: 'course' | 'lesson' | 'material',
    id: string,
    entityId: string,
  ): FlowNode => ({
    id,
    type,
    position: positions[id],
    data: { entityId },
    style: NODE_SIZE[type],
    ...NODE_SIZE[type],
  });
  return [
    ...(state.course ? [loose('course', 'course', state.course.id)] : []),
    ...modules,
    ...state.lessons
      .filter(({ id }) => positions[nodeId.lesson(id)])
      .map(({ id }) => loose('lesson', nodeId.lesson(id), id)),
    ...state.materials
      .filter(({ id }) => positions[nodeId.material(id)])
      .map(({ id }) => loose('material', nodeId.material(id), id)),
  ];
}
