const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

test('rest timer starts, follows elapsed time, restarts without duplicate intervals and cleans up', () => {
  let now = 0;
  let nextId = 0;
  const callbacks = new Map();
  const output = { textContent: '' };
  const element = { hidden: true, querySelector: () => output };
  const context = vm.createContext({
    performance: { now: () => now },
    window: {
      setInterval: (callback) => { callbacks.set(++nextId, callback); return nextId; },
      clearInterval: (id) => callbacks.delete(id),
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/rest_timer.js'), 'utf8') + '\nthis.Timer = WorkoutRestTimer;', context);
  const timer = new context.Timer(element);
  timer.start();
  assert.equal(element.hidden, false);
  assert.equal(output.textContent, '00:00');
  now = 65432; // One late callback must reflect the full elapsed time.
  [...callbacks.values()][0]();
  assert.equal(output.textContent, '01:05');
  timer.start();
  assert.equal(output.textContent, '00:00');
  assert.equal(callbacks.size, 1);
  now += 2100;
  [...callbacks.values()][0]();
  assert.equal(output.textContent, '00:02');
  timer.stop();
  timer.stop();
  assert.equal(callbacks.size, 0);
  assert.equal(element.hidden, true);
  timer.start();
  assert.equal(output.textContent, '00:00');
  timer.stop();
});
