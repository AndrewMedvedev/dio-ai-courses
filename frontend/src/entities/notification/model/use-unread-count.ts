import { useEffect, useRef, useState } from 'react';
import { fetchUnreadCount } from '../api/notification-api';
import { connectNotificationStream } from '../api/notification-stream';

export function useUnreadCount(
  enabled: boolean,
  revision: number,
  context: string,
  onNotification: () => void,
): number | null {
  const [count, setCount] = useState<number | null>(null);
  const refreshRef = useRef<(() => void) | null>(null);
  const previousRevision = useRef(revision);
  const countContext = useRef(context);

  useEffect(() => {
    if (!enabled) {
      refreshRef.current = null;
      setCount(null);
      countContext.current = context;
      return;
    }

    const controller = new AbortController();
    let stopped = false;
    let streamBusy = false;
    let streamConnected = false;
    let unauthorized = false;
    let fallbackTimer: number | undefined;
    let reconnectTimer: number | undefined;
    let eventTimer: number | undefined;
    let retry = 0;
    let generation = 0;
    let countRequest: Promise<void> | null = null;
    let refreshRequested = false;

    if (countContext.current !== context) {
      countContext.current = context;
      setCount(null);
    }

    const refresh = () => {
      if (stopped || controller.signal.aborted || document.hidden) return;
      if (countRequest) {
        refreshRequested = true;
        return;
      }
      refreshRequested = false;
      countRequest = fetchUnreadCount(controller.signal)
        .then((next) => {
          if (!stopped && !controller.signal.aborted) setCount(next);
        })
        .catch(() => undefined)
        .finally(() => {
          countRequest = null;
          if (refreshRequested && !stopped && !controller.signal.aborted) {
            refreshRequested = false;
            refresh();
          }
        });
    };
    refreshRef.current = refresh;

    const startFallback = () => {
      if (fallbackTimer === undefined && !unauthorized) {
        fallbackTimer = window.setInterval(refresh, 30_000);
      }
    };
    const stopFallback = () => {
      if (fallbackTimer !== undefined) window.clearInterval(fallbackTimer);
      fallbackTimer = undefined;
    };
    const scheduleReconnect = () => {
      if (reconnectTimer !== undefined || stopped || unauthorized) return;
      const delay = Math.min(1_000 * 2 ** retry, 30_000);
      retry += 1;
      reconnectTimer = window.setTimeout(() => {
        reconnectTimer = undefined;
        startStream();
      }, delay);
    };
    const onEvent = () => {
      if (eventTimer !== undefined) return;
      eventTimer = window.setTimeout(() => {
        eventTimer = undefined;
        if (!stopped && !controller.signal.aborted) onNotification();
      }, 100);
    };
    async function runStream(): Promise<void> {
      const current = ++generation;
      try {
        await connectNotificationStream(controller.signal, onEvent, () => {
          if (stopped || current !== generation) return;
          streamConnected = true;
          const reconnecting = retry > 0;
          retry = 0;
          stopFallback();
          if (reconnecting) onEvent();
        });
        if (stopped || current !== generation || controller.signal.aborted)
          return;
        streamConnected = false;
        streamBusy = false;
        startFallback();
        scheduleReconnect();
      } catch (error) {
        if (stopped || current !== generation || controller.signal.aborted)
          return;
        streamConnected = false;
        streamBusy = false;
        if (error instanceof Error && error.name === 'UnauthorizedError') {
          unauthorized = true;
          stopFallback();
          if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer);
          reconnectTimer = undefined;
          return;
        }
        startFallback();
        scheduleReconnect();
      }
    }
    function startStream() {
      if (stopped || unauthorized || streamBusy) return;
      streamBusy = true;
      streamConnected = false;
      void runStream();
    }

    refresh();
    startStream();
    const onVisibilityChange = () => {
      if (document.hidden) return;
      refresh();
      if (!streamConnected && !streamBusy && reconnectTimer === undefined) {
        startStream();
      }
    };
    document.addEventListener('visibilitychange', onVisibilityChange);

    return () => {
      stopped = true;
      generation += 1;
      refreshRef.current = null;
      controller.abort();
      stopFallback();
      if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer);
      if (eventTimer !== undefined) window.clearTimeout(eventTimer);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [enabled, context, onNotification]);

  useEffect(() => {
    if (previousRevision.current === revision) return;
    previousRevision.current = revision;
    refreshRef.current?.();
  }, [revision]);

  return enabled && countContext.current === context ? count : null;
}
