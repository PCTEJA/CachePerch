import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
class Element {
  constructor() { this.children = []; this.attrs = {}; this.listeners = {}; this.dataset = {}; this.value = ''; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  setAttribute(name, value) { this.attrs[name] = value; }
  focus() { this.focused = true; }
  click() { return this.listeners.click(); }
}
const elements = new Map();
const get = name => {
  if (!elements.has(name)) elements.set(name, new Element());
  return elements.get(name);
};
const html = readFileSync(new URL('./index.html', import.meta.url), 'utf8');
const script = /<script>([\s\S]*?)<\/script>/.exec(html)[1];
let clipboard;
const ctx = vm.createContext({
  document: {getElementById:get, createElement:() => new Element()},
  navigator: {clipboard:{writeText:async value => { clipboard = value; }}},
  TextEncoder, TextDecoder
});
vm.runInContext(script, ctx);
const inspect = (trace, prefix='') => {
  get('trace-input').value = trace;
  get('project-input').value = prefix;
  get('inspect').click();
  return JSON.parse(vm.runInContext('JSON.stringify(frames)', ctx));
};
get('iterator').click();
assert.equal(get('count').textContent, '2 frames');
get('results').children[1].click();
await get('copy-frame').click();
assert.equal(clipboard, '/workspace/demo/src/lab/stream.py:11');
get('growing').click();
assert.equal(get('count').textContent, '3 frames');
let prevented = false;
const key = value => ({key:value,preventDefault:()=>{prevented=true;}});
get('results').children[0].listeners.keydown(key('End'));
assert.equal(prevented,true);
assert.equal(get('results').children[2].attrs['aria-pressed'],'true');
assert.equal(get('results').children[2].focused,true);
get('results').children[2].listeners.keydown(key('ArrowUp'));
assert.equal(get('results').children[1].tabIndex,0);
get('results').children[1].listeners.keydown(key('Home'));
assert.equal(get('results').children[0].attrs['aria-pressed'],'true');

const winTrace = String.raw`  File "C:\DEV\demo\logic.py", line 3, in call
    print("<b>not a DOM element</b>")
  File "c:\dev\demonstration\bad.py", line 8, in handled
  File "C:\DEV\demo\..\escape.py", line 9, in bad
  File "C:\DEV\demo\.hidden\bad.py", line 10, in bad`;
let frames = inspect(winTrace, String.raw`c:\dev\demo`);
assert.equal(frames.length, 1);
assert.equal(frames[0].source, 'print("<b>not a DOM element</b>")');
assert.equal(get('frame-detail').children[1].textContent, frames[0].source);
assert.equal(inspect('  File "/Other/a.py", line 1, in f', '/other').length, 0);
assert.match(get('input-status').textContent, /No frames match/);
assert.equal(inspect('  File "local.py", line 0, in f\n  File "local.py", line 1, in f').length, 1);
assert.equal(inspect(Array.from({length:65},(_,i) => `  File "a.py", line ${i+1}, in f`).join('\n')).length,64);
assert.equal(inspect('é'.repeat(131073)).length,0);
assert.match(get('input-status').textContent, /exceeds/);
await get('upload').listeners.change({target:{files:[{
  size: 34, arrayBuffer: async () => new TextEncoder().encode('  File "local.py", line 8, in f')
}]}});
assert.match(get('input-status').textContent, /loaded locally/);
get('inspect').click();
assert.equal(get('count').textContent, '1 frame');
get('clear').click();
assert.equal(get('count').textContent, '0 frames');
assert.equal(get('trace-input').value, '');
assert.equal(get('copy-frame').disabled, true);
console.log('Passed inspector interactions, path filtering, escaping, caps, file input, copy, and clear.');
