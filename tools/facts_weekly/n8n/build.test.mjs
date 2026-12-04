// node --test tools/facts_weekly/n8n/  (the weekly facts check's n8n workflow, 2026-12-04)
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { buildWorkflow, buildErrorWorkflow, VERBS } = require('./build.js');

const CFG = { discord: { id: 'd1', name: 'palStack Discord bot' }, ssh: { id: 's1', name: 'jsp-facts SSH (llm)' },
  channel: '111', guild: '222', errorWorkflowId: 'e1', approverUserId: '999' };

test('two triggers: Monday 07:00 and every 10 minutes, New York time', () => {
  const wf = buildWorkflow(CFG);
  const triggers = wf.nodes.filter((n) => n.type === 'n8n-nodes-base.scheduleTrigger');
  assert.equal(triggers.length, 2);
  const crons = triggers.map((n) => JSON.stringify(n.parameters.rule));
  assert.ok(crons.some((c) => c.includes('0 7 * * 1')), crons.join());
  assert.ok(crons.some((c) => c.includes('minutesInterval":10')), crons.join());
  assert.equal(wf.settings.timezone, 'America/New_York');
  assert.equal(wf.settings.errorWorkflow, 'e1');
});

test('every SSH command is one of run.sh\'s steps', () => {
  const ssh = buildWorkflow(CFG).nodes.filter((n) => n.type === 'n8n-nodes-base.ssh');
  assert.ok(ssh.length >= 8);
  for (const n of ssh) {
    const cmd = n.parameters.command;
    const verb = cmd.startsWith('=') ? (cmd.match(/'([a-z]+)\b/) || [])[1] : cmd.split(' ')[0];
    assert.ok(VERBS.includes(verb), `${n.name}: ${cmd}`);
  }
});

test('only two credentials, by the names in the config', () => {
  for (const n of buildWorkflow(CFG).nodes.filter((x) => x.credentials)) {
    for (const c of Object.values(n.credentials)) assert.ok([CFG.discord.id, CFG.ssh.id].includes(c.id), n.name);
  }
});

test('connections point at real nodes, Code nodes parse', () => {
  for (const wf of [buildWorkflow(CFG), buildErrorWorkflow(CFG)]) {
    const names = new Set(wf.nodes.map((n) => n.name));
    for (const [from, outs] of Object.entries(wf.connections)) {
      assert.ok(names.has(from), from);
      for (const branch of outs.main) for (const c of branch) assert.ok(names.has(c.node), c.node);
    }
    for (const n of wf.nodes.filter((x) => x.type === 'n8n-nodes-base.code')) {
      assert.doesNotThrow(() => new Function('$', '$input', '$json', '$getWorkflowStaticData', 'Buffer', n.parameters.jsCode), n.name);
    }
  }
});

test('the approval switch handles every action decide() can answer', () => {
  const sw = buildWorkflow(CFG).nodes.find((n) => n.name === 'Action');
  const keys = JSON.stringify(sw.parameters);
  for (const a of ['remind', 'close', 'void', 'ask_other_work', 'ship', 'missed_run']) assert.ok(keys.includes(`"${a}"`), a);
});

test('test mode marks every message', () => {
  const text = JSON.stringify(buildWorkflow({ ...CFG, testMode: true }));
  assert.ok(text.includes('[test] '));
  assert.ok(!JSON.stringify(buildWorkflow(CFG)).includes('[test] '));
});

test('no secrets in the workflow', () => {
  const text = JSON.stringify(buildWorkflow(CFG));
  assert.doesNotMatch(text, /Bot [A-Za-z0-9._-]{30,}|ghp_|github_pat_|"password"|PRIVATE KEY/);
});

test('only the approver\'s own reaction counts', () => {
  const wf = buildWorkflow({ ...CFG, approverUserId: '999' });
  const urls = wf.nodes.filter((n) => n.type === 'n8n-nodes-base.httpRequest').map((n) => n.parameters.url).join(' ');
  assert.ok(urls.includes('/reactions/%E2%9C%85') && urls.includes('/reactions/%E2%9D%8C'), urls);
  const decideNode = wf.nodes.find((n) => n.name === 'Ask decide');
  assert.ok(decideNode.parameters.jsCode.includes("'999'"));
  assert.ok(!decideNode.parameters.jsCode.includes('r.count'));
  assert.throws(() => buildWorkflow({ ...CFG, approverUserId: '' }), /approverUserId/);
  for (const name of ['Who said yes', 'Who said no']) assert.equal(wf.nodes.find((n) => n.name === name).alwaysOutputData, true, name);
});

const wfx = () => buildWorkflow(CFG);
const outs = (wf, name) => (wf.connections[name] ? wf.connections[name].main.flat().map((c) => c.node) : []);

test('SSH nodes send the bare command (a cwd makes n8n prefix "cd ... ;", which run.sh refuses)', () => {
  for (const n of wfx().nodes.filter((x) => x.type === 'n8n-nodes-base.ssh')) assert.equal(n.parameters.cwd, '', n.name);
});

test('void re-asks with the stored rows', () => {
  const wf = wfx();
  assert.ok(outs(wf, 'Ask again').includes('Render'));
  assert.ok(!outs(wf, 'Say changed').includes('Render'));
});

test('a running ship is marked first, and a failed one stops the polling', () => {
  const wf = wfx();
  const sw = wf.connections.Action.main;
  assert.deepEqual(sw[4].map((c) => c.node), ['Mark shipping']);
  assert.ok(outs(wf, 'Mark shipping').includes('Ship'));
  assert.match(wf.nodes.find((n) => n.name === 'Mark shipping').parameters.jsCode, /shipping = true/);
  assert.match(wf.nodes.find((n) => n.name === 'Clear after ship').parameters.jsCode, /failed = true/);
  assert.match(wf.nodes.find((n) => n.name === 'Anything waiting?').parameters.jsCode, /shipping/);
});

test('no PR to open ends with a line, not a failed render', () => {
  const wf = wfx();
  assert.ok(outs(wf, 'Build ask').includes('PR opened?'));
  assert.ok(outs(wf, 'PR opened?').includes('Render') && outs(wf, 'PR opened?').includes('Post nothing to ask'));
});

test('a paused host posts nothing and keeps the last run', () => {
  assert.match(wfx().nodes.find((n) => n.name === 'After scan').parameters.jsCode, /paused/);
});

test('shipping together with other work says ubuntu needs a normal deploy', () => {
  assert.match(wfx().nodes.find((n) => n.name === 'Ship report').parameters.jsCode, /other_work/);
});
