import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('../src/utils/localDates.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
});
const { mondayKey, shiftDate, weekRange } = await import(
  'data:text/javascript;base64,' + Buffer.from(outputText).toString('base64')
);

for (const zone of ['Asia/Kolkata', 'America/Los_Angeles', 'Pacific/Kiritimati', 'Europe/London']) {
  test('Calendar boundaries in ' + zone, () => {
    process.env.TZ = zone;
    assert.equal(mondayKey(new Date(2026, 11, 14, 0, 5)), '2026-12-14');
    assert.equal(mondayKey(new Date(2026, 11, 20, 23, 55)), '2026-12-14');
    assert.equal(shiftDate('2026-03-07', 2), '2026-03-09');
    assert.equal(shiftDate('2026-10-31', 2), '2026-11-02');
    assert.equal(weekRange('2026-12-28', 'en-US'), 'Dec 28, 2026 – Jan 3, 2027');
  });
}
