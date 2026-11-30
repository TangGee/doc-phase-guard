import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, existsSync, readFileSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Context } from '@deepseek-ai/cordis';
import { Session } from '@deepseek-ai/dsh-session';
import { SessionProjectionRegistry } from '@deepseek-ai/dsh-session-projection';
import { SkillRegistry } from '@deepseek-ai/dsh-skill';
import { createUserMessage, createAssistantMessage } from '@deepseek-ai/dsh-llm';
import { foldEvent, initialState } from '../../dsh-plugin/projection.js';

const directory = dirname(fileURLToPath(import.meta.url));
const root = resolve(directory, '../..');
const home = mkdtempSync(join(directory, '.dsh-test-'));
after(() => rmSync(home, { recursive: true, force: true }));
execFileSync('python3', [join(root, 'install.py'), '--target', 'dsh', '--home', home, '--skip-dsh-add']);
const pluginRoot = join(home, '.dsh/plugins/doc-phase-guard');
const guard = await import(pathToFileURL(join(pluginRoot, 'index.js')));
const done = '完成度审计：已完成所有任务\n文档审计：无需更新 - 本轮只核查用例。\n测试审计：已核查 - 已覆盖正常、边界及异常场景，本轮未执行测试。';
let counter = 0;

async function fixture(t, config = {}, previous) {
  const id = previous?.id ?? `dsh-test-${++counter}`;
  const real = new Context();
  new SessionProjectionRegistry(real);
  new SkillRegistry(real);
  const handlers = new Map();
  const effects = [];
  const warnings = [];
  const ctx = {
    sessionProjections: real.sessionProjections,
    workingDirectory: { ensure: async () => home },
    on: (name, callback) => handlers.set(name, callback),
    effect: setup => effects.push(setup()),
    plugin: (...args) => real.plugin(...args),
    logger: { warn: text => warnings.push(text) },
  };
  await guard.apply(ctx, { stateDir: join(home, id), ...config });
  t.after(async () => {
    for (const dispose of effects) dispose();
    await real.fiber.dispose();
  });
  const session = Session.create(id, previous?.snapshotEvents());
  const injected = [];
  const steered = [];
  const appendUser = (text, kind = 'user') => session.append('user/message', createUserMessage({
    content: [{ type: 'text', text }], source: { kind },
  }), { surfaceOp: 'append' });
  const agent = {
    session,
    inject: message => {
      injected.push(message);
      session.append('user/message', message, { surfaceOp: 'append' });
    },
    steer: message => {
      steered.push(message);
      session.append('user/message', message, { surfaceOp: 'append' });
    },
  };
  const answer = text => session.append('assistant/message', {
    turn: 1, step: 1, stream: [],
    message: createAssistantMessage({ content: [{ type: 'text', text }], source: { provider: 'fixture', model: 'fixture' } }),
  }, { surfaceOp: 'append' });
  const start = (source = 'startup') => handlers.get('agent/created')({ agent, source });
  const stop = () => handlers.get('agent/turn-stopping')({ agent, turn: 1 });
  return { real, session, agent, handlers, appendUser, answer, start, stop, injected, steered, warnings, id };
}

test('installed bundle includes shared runtime and both skills', () => {
  assert.equal(readFileSync(join(pluginRoot, 'lib/doc_phase_guard_hook.py'), 'utf8'), readFileSync(join(root, 'src/doc_phase_guard_hook.py'), 'utf8'));
  for (const name of ['doc-phase-guard', 'doc-phase-guard-init']) {
    assert.ok(existsSync(join(pluginRoot, 'skills', name, 'SKILL.md')));
  }
  const manifest = JSON.parse(readFileSync(join(pluginRoot, 'package.json')));
  assert.equal(manifest.dsh.bundle.patch, './cordis.patch.yml');
});

test('native Cordis mounting registers lifecycle handlers and disposes them', async t => {
  const ctx = new Context();
  new SessionProjectionRegistry(ctx);
  new SkillRegistry(ctx);
  ctx.provide('agents', {});
  ctx.provide('workingDirectory', { ensure: async () => home });
  t.after(() => ctx.fiber.dispose());
  const mounted = await ctx.plugin(guard, { stateDir: join(home, 'native-mount') });
  const session = Session.create('native-mount');
  const contexts = [];
  const agent = { session, inject: message => contexts.push(message), steer: message => contexts.push(message) };
  await ctx.parallel('agent/created', { agent, source: 'startup' });
  assert.equal(contexts.length, 1);
  await ctx.serial('agent/turn-stopping', { agent, turn: 1 });
  assert.equal(contexts.length, 2);
  assert.match(contexts[1].content[0].text, /Test audit/);
  await mounted.dispose();
  await ctx.parallel('agent/created', { agent, source: 'resume' });
  assert.equal(contexts.length, 2);
});

test('real dsh session projection feeds startup and Stop continuation', async t => {
  const f = await fixture(t);
  await f.start();
  assert.equal(f.injected.length, 1);
  assert.equal(f.injected[0].source.kind, 'doc-phase-guard');
  assert.match(f.injected[0].content[0].text, /Test guard/);
  assert.ok(!existsSync(join(home, f.id)));
  const names = (await f.real.skills.list({ cwd: home })).map(skill => skill.name);
  assert.deepEqual(names.sort(), ['doc-phase-guard', 'doc-phase-guard-init']);
  f.appendUser('Review the clarified login requirements.');
  f.answer(done);
  await f.stop();
  assert.equal(f.steered.length, 1);
  assert.match(f.steered[0].content[0].text, /Test audit/);
  f.answer(done);
  await f.stop();
  assert.equal(f.steered.length, 1);
  f.appendUser('Review the clarified login requirements.');
  f.answer(done);
  await f.stop();
  assert.equal(f.steered.length, 2);
});

test('resuming reconstructs request identity without replaying hook context as user input', async t => {
  const original = await fixture(t);
  original.appendUser('Finish login.');
  original.answer(done);
  await original.stop();
  const resumed = await fixture(t, {}, original.session);
  await resumed.start('resume');
  resumed.answer(done);
  await resumed.stop();
  assert.equal(resumed.steered.length, 0);
  const separate = await fixture(t);
  separate.appendUser('Finish login.');
  separate.answer(done);
  await separate.stop();
  assert.equal(separate.steered.length, 1);
});

test('foreign injected context cannot create a new request or supply an answer', async t => {
  const f = await fixture(t);
  f.appendUser('Finish the feature.');
  f.answer(done);
  await f.stop();
  f.appendUser(done, 'tool-reminder');
  await f.stop();
  assert.equal(f.steered.length, 2);
  f.answer(done);
  await f.stop();
  assert.equal(f.steered.length, 2);
  f.appendUser('unrelated context', 'doc-phase-guard');
  await f.stop();
  assert.equal(f.steered.length, 2);
});

test('planning bypasses Stop and execution revisits deferred audits', async t => {
  const f = await fixture(t);
  f.appendUser('Plan the feature.');
  f.session.append('plan/mode', { active: true });
  f.answer('Plan only.');
  await f.stop();
  assert.equal(f.steered.length, 0);
  f.session.append('plan/mode', { active: false });
  f.appendUser('Implement it.');
  f.answer(done);
  await f.stop();
  assert.match(f.steered[0].content[0].text, /Test review deferred in Plan Mode remains pending/);
});

test('retry cap warns without endless steering', async t => {
  const f = await fixture(t);
  f.appendUser('Finish the feature.');
  for (let i = 0; i < 5; i++) {
    f.answer('Not audited.');
    await f.stop();
  }
  assert.equal(f.steered.length, 3);
  assert.ok(f.warnings.some(text => text.includes('audit has not passed')));
});

test('compaction reinjects guidance once on the next entered step', async t => {
  const f = await fixture(t);
  await f.start('resume');
  f.session.append('compaction/end', {});
  const preStep = f.handlers.get('agent/pre-step');
  const next = async () => ({ kind: 'enter', messages: [] });
  const result = await preStep({ agent: f.agent }, next);
  assert.equal(result.messages.length, 1);
  assert.match(result.messages[0].content[0].text, /Test guard/);
  assert.equal((await preStep({ agent: f.agent }, next)).messages.length, 0);
});

test('workspace goal is read without depending on a Claude transcript', async t => {
  writeFileSync(join(home, 'AGENT_GOAL.md'), 'Complete login and expiry handling.');
  t.after(() => rmSync(join(home, 'AGENT_GOAL.md')));
  const f = await fixture(t);
  f.appendUser('Continue.');
  f.answer('Done.');
  await f.stop();
  assert.match(f.steered[0].content[0].text, /Complete login and expiry handling/);
  assert.match(f.steered[0].content[0].text, /AGENTS.md/);
});

test('missing Python fails visibly rather than silently passing the audit', async t => {
  const f = await fixture(t, { python: join(home, 'missing-python') });
  await assert.rejects(f.start(), /ENOENT/);
});

test('projection excludes reasoning and interrupted answers', () => {
  const state = initialState();
  assert.equal(foldEvent(state, { type: 'tool/result', data: { content: done } }), state);
  const event = { type: 'assistant/message', seq: 2, data: { message: {
    source: { kind: 'model' }, content: [{ type: 'thinking', text: done }, { type: 'text', text: 'actual answer' }],
  } } };
  assert.equal(foldEvent(state, event).answer, 'actual answer');
  assert.equal(foldEvent(state, { ...event, data: { ...event.data, interrupted: true } }).answer, '');
});
