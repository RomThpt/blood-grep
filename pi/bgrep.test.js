import assert from 'node:assert/strict'
import test from 'node:test'
import {search} from './bgrep.js'

const ok = {stdout:'hit\n', stderr:'', code:0, killed:false, truncated:false}
const missing = {...ok, code:1, stdout:'', stderr:'spawn bgrep ENOENT'}

function fixture(...responses) {
  const calls = []
  async function exec(command, args, options) {
    calls.push({command, args, options})
    assert.ok(responses.length, 'unexpected extra search')
    return responses.shift()
  }
  return {calls, exec}
}

test('literal arguments preserve special characters and project context', async () => {
  const {calls, exec} = fixture(ok)
  const query = '-n * $(example); $HOME'
  const {signal} = new AbortController()
  const result = await search(exec, {mode:'literal', query, directory:'my dir'}, '/src', signal)
  assert.equal(result.text, 'hit')
  assert.equal(calls[0].command, 'bgrep')
  assert.deepEqual(calls[0].args, ['--no-config', '-n', '-F', '--', query, 'my dir'])
  assert.equal(calls[0].options.cwd, '/src')
  assert.equal(calls[0].options.signal, signal)
})

test('file discovery falls back on a missing binary', async () => {
  const {calls, exec} = fixture(missing, ok)
  assert.equal((await search(exec, {mode:'files'}, '.')).engine, 'rg')
  assert.deepEqual(calls.map(c => c.command), ['bgrep','rg'])
  for (const call of calls) assert.deepEqual(call.args, ['--no-config','--files','--','.'])
})

test('regular expressions use rg on an error, never on a miss', async () => {
  const input = /** @type {const} */ ({mode:'regex', query:'a.*'})
  const {calls, exec} = fixture({...ok, code:2, stderr:'unsupported'}, ok)
  assert.equal((await search(exec, input, '.')).engine, 'rg')
  assert.deepEqual(calls[1].args, ['--no-config','-n','--','a.*','.'])
  const miss = fixture({...ok, code:1, stdout:''})
  assert.equal((await search(miss.exec, input, '.')).text, 'No results')
})

test('semantic mode uses bgrep first and requires opt-in for a ck index', async () => {
  const input = /** @type {const} */ ({mode:'semantic', query:'smart case'})
  const unavailable = {...missing, code:2, stderr:'bgrep: cannot launch bgrep-sem'}
  await assert.rejects(search(fixture(unavailable).exec, input, '.'), /cannot launch/)
  const {calls, exec} = fixture(unavailable, ok)
  const result = await search(exec, {...input, allowCk:true}, '.')
  assert.equal(result.engine, 'ck')
  assert.deepEqual(calls[0].args, ['--sem','--limit','5','--','smart case','.'])
  assert.deepEqual(calls[1].args, ['--sem','--limit','5','--jsonl','--no-snippet','--','smart case','.'])
  const working = fixture(ok)
  assert.equal((await search(working.exec, input, '.')).engine, 'bgrep')
})

test('caps long output, propagates errors and handles cancellation', async () => {
  const input = /** @type {const} */ ({mode:'files'})
  const long = fixture({...ok, stdout:'x'.repeat(20000), killed:true, truncated:true})
  const result = await search(long.exec, input, '.')
  assert.ok(result.truncated && result.text.length < 12100)
  await assert.rejects(search(fixture(missing, {...missing, stderr:'spawn rg ENOENT'}).exec, input, '.'), /rg ENOENT/)
  await assert.rejects(search(fixture({...ok, killed:true}).exec, input, '.'), /timed out/)
  await assert.rejects(search(fixture(missing).exec, input, '.', AbortSignal.abort()), /cancelled/)
  await assert.rejects(search(fixture().exec, {mode:'literal'}, '.'), /query/)
})
