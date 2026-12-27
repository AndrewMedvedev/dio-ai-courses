export interface ContextualRequestIdentity {
  id: number;
  content: string;
  displayContent?: string;
  conversationKey: string;
  chatInstanceKey: string;
}

export function contextualRequestKey(
  request: ContextualRequestIdentity,
): string {
  return `${request.conversationKey}:${request.chatInstanceKey}:${request.id}`;
}

export function canStartContextualRequest({
  request,
  conversationKey,
  chatInstanceKey,
  isOpen,
  isBusy,
  hasCourseIds,
  handledRequestKey,
}: {
  request: ContextualRequestIdentity | null;
  conversationKey: string;
  chatInstanceKey: string;
  isOpen: boolean;
  isBusy: boolean;
  hasCourseIds: boolean;
  handledRequestKey: string | null;
}): boolean {
  return Boolean(
    request &&
    isOpen &&
    !isBusy &&
    hasCourseIds &&
    request.conversationKey === conversationKey &&
    request.chatInstanceKey === chatInstanceKey &&
    contextualRequestKey(request) !== handledRequestKey,
  );
}
