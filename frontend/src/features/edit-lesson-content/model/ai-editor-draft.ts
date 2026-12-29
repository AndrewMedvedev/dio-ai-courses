import { useState, type SetStateAction } from 'react';
import { usePersistenceScope } from '@/entities/session';
import { useLocalState } from '@/shared/lib/storage';
import {
  stripUiFields,
  type EditorBlockFields,
  type EditorBlockPayload,
  type EditorBlockWithId,
} from './block-editor';

// Ключ локального диалога нужен и на HTTP-стендах без randomUUID.
function createConversationKey() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return Array.from(
    globalThis.crypto.getRandomValues(new Uint8Array(16)),
    (byte) => byte.toString(16).padStart(2, '0'),
  ).join('');
}

interface BlockReference {
  key: string;
  blockId: string;
  index: number;
  content: EditorBlockPayload;
}

export interface EditorProposal {
  blockId: string;
  block: EditorBlockFields;
  content: string;
}

interface AiEditorDraft {
  target: BlockReference | null;
  input: string;
  open: boolean;
  proposal: {
    target: BlockReference;
    block: EditorBlockFields;
    content: string;
  } | null;
}

const emptyDraft: AiEditorDraft = {
  target: null,
  input: '',
  open: false,
  proposal: null,
};

function resolveBlock(
  blocks: EditorBlockWithId[],
  reference: BlockReference | null,
): EditorBlockWithId | undefined {
  if (!reference) return undefined;
  const matches = (block: EditorBlockWithId) =>
    JSON.stringify(stripUiFields(block)) === JSON.stringify(reference.content);
  const byId = blocks.find((block) => block.id === reference.blockId);
  if (byId) return matches(byId) ? byId : undefined;
  const atIndex = blocks[reference.index];
  if (atIndex && matches(atIndex)) return atIndex;
  return undefined;
}

export function useAiEditorDraft(
  courseId: string,
  lessonId: string,
  blocks: EditorBlockWithId[],
  tutorialAiOpen?: boolean,
) {
  const scope = usePersistenceScope();
  const key = `ai-editor-draft:${scope}:${courseId}:${lessonId}`;
  const savedDraft = useLocalState(key, emptyDraft);
  const tutorialDraft = useState<AiEditorDraft>(() => {
    if (!tutorialAiOpen) return emptyDraft;
    const index = blocks.findIndex((block) => block.content_type !== 'video');
    if (index < 0) return emptyDraft;
    const block = blocks[index];
    return {
      ...emptyDraft,
      open: true,
      target: {
        key: 'tutorial',
        blockId: block.id,
        index,
        content: stripUiFields(block),
      },
    };
  });
  const [draft, setDraft] =
    tutorialAiOpen === undefined ? savedDraft : tutorialDraft;
  const activeBlock = resolveBlock(blocks, draft.target);
  const proposalBlock = resolveBlock(blocks, draft.proposal?.target ?? null);

  // UI-id блоков пересоздаются после загрузки: восстанавливаем ссылку по содержимому.
  const setActiveBlockId = (blockId: string, nextBlocks = blocks) => {
    const index = nextBlocks.findIndex((block) => block.id === blockId);
    const target =
      index < 0
        ? null
        : {
            key:
              activeBlock?.id === blockId && draft.target
                ? draft.target.key
                : createConversationKey(),
            blockId,
            index,
            content: stripUiFields(nextBlocks[index]),
          };
    setDraft((current) => ({ ...current, target }));
  };
  const setProposal = (proposal: EditorProposal | null) => {
    const index = proposal
      ? blocks.findIndex((block) => block.id === proposal.blockId)
      : -1;
    setDraft((current) => ({
      ...current,
      proposal:
        proposal && index >= 0
          ? {
              target: {
                key: draft.target?.key || createConversationKey(),
                blockId: blocks[index].id,
                index,
                content: stripUiFields(blocks[index]),
              },
              block: proposal.block,
              content: proposal.content,
            }
          : null,
    }));
  };
  return {
    key,
    activeBlockId: activeBlock?.id || '',
    setActiveBlockId,
    conversationId: draft.target?.key || 'none',
    aiInput: draft.input,
    setAiInput: (value: SetStateAction<string>) =>
      setDraft((current) => ({
        ...current,
        input: typeof value === 'function' ? value(current.input) : value,
      })),
    isAiOpen: draft.open,
    setIsAiOpen: (value: SetStateAction<boolean>) =>
      setDraft((current) => ({
        ...current,
        open: typeof value === 'function' ? value(current.open) : value,
      })),
    proposal:
      draft.proposal && proposalBlock
        ? { ...draft.proposal, blockId: proposalBlock.id }
        : null,
    setProposal,
    hasStaleProposal: Boolean(draft.proposal && !proposalBlock),
    staleProposalContent:
      draft.proposal && !proposalBlock ? draft.proposal.content : '',
  };
}
