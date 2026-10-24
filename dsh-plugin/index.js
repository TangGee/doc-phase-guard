import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createUserMessage } from '@deepseek-ai/dsh-llm';
import * as skillFilesystem from '@deepseek-ai/dsh-skill-filesystem';
import { z } from 'zod';
import { foldEvent, initialState } from './projection.js';

export const name = 'doc-phase-guard';
export const inject = ['agents', 'sessionProjections', 'workingDirectory', 'skills'];

const runtime = fileURLToPath(new URL('./lib/doc_phase_guard_hook.py', import.meta.url));
const skills = fileURLToPath(new URL('./skills/', import.meta.url));
const projectionKey = 'doc-phase-guard:audit-input';

export function runHook(payload, { signal, python = 'python3', stateDir } = {}) {
  return new Promise((resolve, reject) => {
    const env = { ...process.env };
    for (const key of Object.keys(env)) {
      if (key.startsWith('DOC_PHASE_GUARD_')) delete env[key];
    }
    Object.assign(env, {
      DOC_PHASE_GUARD_AGENT: 'dsh',
      DOC_PHASE_GUARD_AGENT_DOC_FILE: 'AGENTS.md',
    });
    if (stateDir) env.DOC_PHASE_GUARD_STATE_DIR = stateDir;
    const child = spawn(python, [runtime], {
      cwd: payload.cwd, env, signal, stdio: ['pipe', 'pipe', 'pipe'],
    });
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    let stdout = '';
    let stderr = '';
    let failure;
    const timer = setTimeout(() => {
      failure = new Error('doc-phase-guard: Python hook timed out');
      child.kill('SIGKILL');
    }, 10000);
    child.on('error', error => { clearTimeout(timer); reject(error); });
    child.stdin.on('error', error => { failure ??= error; });
    child.stdout.on('data', data => {
      stdout += data;
      if (stdout.length > 1000000) {
        failure = new Error('doc-phase-guard: Python hook output too large');
        child.kill('SIGKILL');
      }
    });
    child.stderr.on('data', data => { stderr = (stderr + data).slice(-4000); });
    child.on('close', code => {
      clearTimeout(timer);
      if (failure) return reject(failure);
      if (code !== 0) return reject(new Error(`doc-phase-guard: Python hook exited ${code}: ${stderr}`));
      try {
        const output = JSON.parse(stdout);
        if (!output || typeof output !== 'object' || Array.isArray(output)) {
          throw new Error('invalid hook response');
        }
        resolve(output);
      } catch (error) {
        reject(new Error(`doc-phase-guard: ${error.message}`));
      }
    });
    child.stdin.end(JSON.stringify(payload));
  });
}

function context(text) {
  return createUserMessage({
    content: [{ type: 'text', text }],
    source: { kind: 'doc-phase-guard', form: 'instructions' },
  });
}

export async function apply(ctx, config = {}) {
  const handle = await ctx.sessionProjections.register({
    key: projectionKey,
    stateVersion: 1,
    stateSchema: z.object({
      requestId: z.string(), answerId: z.string(), answer: z.string(),
      plan: z.boolean(), compactSeq: z.number().int(),
    }),
    init: initialState,
    apply: foldEvent,
  });
  // Released dsh uses registry reads; newer builds return a retained reader.
  const stateOf = session => typeof handle?.stateOf === 'function'
    ? handle.stateOf(session) : ctx.sessionProjections.stateOf(session, projectionKey);
  await ctx.plugin(skillFilesystem, {
    providerName: 'doc-phase-guard', includeDefaultRoots: false, customSkillDirs: [skills],
  });
  const compactSeen = new WeakMap();
  const lifetime = new AbortController();
  ctx.effect(() => () => lifetime.abort(), 'doc-phase-guard: stop hook processes');

  async function call(agent, event, signal, extra = {}) {
    const activeSignal = signal ? AbortSignal.any([signal, lifetime.signal]) : lifetime.signal;
    const cwd = await ctx.workingDirectory.ensure(agent, activeSignal);
    return runHook({
      hook_event_name: event, session_id: agent.session.header.id,
      cwd, ...extra,
    }, { signal: activeSignal, python: config.python, stateDir: config.stateDir });
  }

  ctx.on('agent/created', async ({ agent, source, signal }) => {
    const output = await call(agent, 'SessionStart', signal, { source });
    const text = output.hookSpecificOutput?.additionalContext;
    if (text) agent.inject(context(text));
    compactSeen.set(agent, stateOf(agent.session).compactSeq);
  });

  ctx.on('agent/pre-step', async ({ agent, signal }, next) => {
    const current = stateOf(agent.session).compactSeq;
    const downstream = await next();
    if (downstream.kind !== 'enter' || current === compactSeen.get(agent)) return downstream;
    const output = await call(agent, 'SessionStart', signal, { source: 'compact' });
    compactSeen.set(agent, current);
    const text = output.hookSpecificOutput?.additionalContext;
    return text ? { ...downstream, messages: [...downstream.messages, context(text)] } : downstream;
  });

  ctx.on('agent/turn-stopping', async ({ agent, turn, signal }) => {
    const state = stateOf(agent.session);
    const output = await call(agent, 'Stop', signal, {
      turn_id: String(turn), request_id: state.requestId,
      assistant_message_id: state.answerId, last_assistant_message: state.answer,
      collaboration_mode: state.plan ? 'plan' : 'default',
    });
    if (output.decision === 'block') agent.steer(context(output.reason));
    if (output.systemMessage) ctx.logger.warn(output.systemMessage);
  });
}
