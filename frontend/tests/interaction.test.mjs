import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

function load(path) {
  const src = readFileSync(new URL(path, import.meta.url), 'utf8');
  const js = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      jsx: ts.JsxEmit.React,
    },
  }).outputText;
  const exports = {};
  new Function('exports', 'require', 'React', js)(exports, () => React, React);
  return exports;
}

test('dropdown exposes all choices and keeps an unlisted prediction', () => {
  const { AttributeSelect } = load('../src/components/wardrobe/AttributeSelect.tsx');
  const html = renderToStaticMarkup(
    React.createElement(AttributeSelect, {
      options: ['Blue', 'Black', 'Blue'],
      label: 'color',
      value: 'Ink',
      onChange() {},
    }),
  );
  assert.match(html, /<select/);
  assert.match(html, /selected="">Ink/);
  assert.equal(html.match(/>Blue</g).length, 1);
  assert.match(html, />Black</);
  assert.match(html, /Enter custom color/);
});

test('activity stays visible until all requests finish, including errors', async () => {
  const { activity } = load('../src/services/activity.ts');
  const events = [];
  const unsubscribe = activity.subscribe(() => events.push(activity.busy()));
  let finish;
  const slow = activity.track(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  await assert.rejects(activity.track(Promise.reject(new Error('offline'))));
  assert.equal(activity.busy(), true);
  finish();
  await slow;
  unsubscribe();
  assert.deepEqual(events, [true, false]);
});
