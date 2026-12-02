/// <reference types="node" />
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { hasSeenGuide, rememberGuide } from './guide-seen';

function mockBrowser(cookiesEnabled = true) {
  const stored = new Map<string, string>();
  const cookies = new Set<string>();
  let lastCookie = '';
  Object.assign(globalThis, {
    document: {
      get cookie() {
        return [...cookies].join('; ');
      },
      set cookie(value: string) {
        lastCookie = value;
        if (cookiesEnabled) cookies.add(value.split(';', 1)[0]);
      },
    },
    window: {
      location: new URL('https://example.test/'),
      localStorage: {
        getItem: (key: string) => stored.get(key) ?? null,
        setItem: (key: string, value: string) => stored.set(key, value),
        removeItem: (key: string) => stored.delete(key),
      },
    },
  });
  return { stored, cookies, getLastCookie: () => lastCookie };
}

void test('help uses a persistent cookie scoped to the account and guide', () => {
  const browser = mockBrowser();
  assert.equal(hasSeenGuide('account-one', 'home'), false);
  rememberGuide('account-one', 'home');
  assert.equal(
    browser.getLastCookie(),
    'aicolab-help%3Av1%3Aaccount-one%3Ahome=seen; Max-Age=31536000; Path=/; SameSite=Lax; Secure',
  );
  assert.equal(browser.stored.size, 0);
  browser.cookies.add('aicolab-help%3Av1%3Aaccount-one%3Adnd=seen');
  assert.equal(hasSeenGuide('account-one', 'dnd'), true);
  assert.equal(hasSeenGuide('account-one', 'profile'), false);
  assert.equal(hasSeenGuide('account-two', 'home'), false);
});

void test('help migrates legacy seen marks to cookies', () => {
  const browser = mockBrowser();
  const legacyKey = 'aicolab-help:v1:legacy-account:home';
  browser.stored.set(legacyKey, 'seen');
  assert.equal(hasSeenGuide('legacy-account', 'home'), true);
  assert.ok(
    browser.cookies.has('aicolab-help%3Av1%3Alegacy-account%3Ahome=seen'),
  );
  assert.equal(browser.stored.has(legacyKey), false);
});

void test('help retains seen marks when the browser blocks cookies', () => {
  const browser = mockBrowser(false);
  rememberGuide('cookies-blocked', 'home');
  assert.equal(browser.cookies.size, 0);
  assert.equal(
    browser.stored.get('aicolab-help:v1:cookies-blocked:home'),
    'seen',
  );
});
