import { getLocalStorage } from '@/shared/lib/storage';
import type { HelpGuideId } from './guides';

const seenThisSession = new Set<string>();
const cookieMaxAge = 365 * 24 * 60 * 60;

function storageKey(owner: string, id: HelpGuideId) {
  return `aicolab-help:v1:${owner}:${id}`;
}

function hasSeenCookie(name: string) {
  try {
    return document.cookie
      .split(';')
      .some((part) => part.trim() === `${name}=seen`);
  } catch {
    return false;
  }
}

export function rememberGuide(owner: string, id: HelpGuideId) {
  const key = storageKey(owner, id);
  const name = encodeURIComponent(key);
  seenThisSession.add(key);
  try {
    const secure = window.location.protocol === 'https:' ? '; Secure' : '';
    document.cookie = `${name}=seen; Max-Age=${cookieMaxAge}; Path=/; SameSite=Lax${secure}`;
  } catch {
    // Use local storage if cookies are unavailable.
  }

  try {
    const storage = getLocalStorage();
    if (hasSeenCookie(name)) {
      storage?.removeItem(key);
    } else {
      storage?.setItem(key, 'seen');
    }
  } catch {
    // Keep the mark in memory if browser storage is unavailable.
  }
}

export function hasSeenGuide(owner: string, id: HelpGuideId) {
  const key = storageKey(owner, id);
  if (seenThisSession.has(key) || hasSeenCookie(encodeURIComponent(key))) {
    return true;
  }

  try {
    if (getLocalStorage()?.getItem(key) !== 'seen') return false;
  } catch {
    return false;
  }
  rememberGuide(owner, id);
  return true;
}
