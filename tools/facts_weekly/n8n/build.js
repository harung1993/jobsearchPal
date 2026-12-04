'use strict';
// The n8n side of the weekly facts check (2026-12-04): the Monday start, the Discord conversation with Harun and the
// 10-minute look for his reaction. Every real step runs on the llm host through one SSH key that can only call
// tools/facts_weekly/run.sh; n8n holds two credentials (the palStack Discord bot and that key) and the waiting state.
//
//   node build.js <config.json> [--test]   -> prints the workflow JSON ("Planner facts weekly")
//   node build.js <config.json> --errors   -> prints the error workflow ("Planner facts weekly: errors")
// config.json (kept on the machine that deploys, not in this public repo; see config.example.json):
//   { discord: {id, name}, ssh: {id, name}, channel, guild, errorWorkflowId }
const fs = require('fs');

const VERBS = ['scan', 'draft', 'review', 'test', 'push', 'render', 'decide', 'live', 'pr', 'ship', 'close'];
const DISCORD = 'https://discord.com/api/v10';

function builder(prefix) {
  const nodes = [];
  const connections = {};
  let x = 0;
  const add = (name, type, typeVersion, parameters, extra = {}) => {
    nodes.push({ id: `${prefix}-${nodes.length + 1}`, name, type, typeVersion, position: [x, extra.y || 0], parameters,
      ...(extra.node || {}) });
    x += 240;
    return name;
  };
  const link = (from, to, output = 0) => {
    connections[from] = connections[from] || { main: [] };
    while (connections[from].main.length <= output) connections[from].main.push([]);
    connections[from].main[output].push({ node: to, type: 'main', index: 0 });
  };
  const chain = (...names) => names.slice(1).forEach((n, i) => link(names[i], n));
  const newRow = () => { x = 0; };
  return { nodes, connections, add, link, chain, newRow };
}

function buildWorkflow(cfg) {
  if (!cfg.approverUserId) throw new Error('config needs approverUserId (Harun\'s Discord user id)');
  const T = cfg.testMode ? '[test] ' : '';
  const { nodes, connections, add, link, chain, newRow } = builder('pf');
  const code = (name, js, y) => add(name, 'n8n-nodes-base.code', 2, { mode: 'runOnceForAllItems', jsCode: js }, { y });
  const ssh = (name, command, y) => add(name, 'n8n-nodes-base.ssh', 1,
    { authentication: 'privateKey', command, cwd: '' },   // a cwd makes n8n send "cd ... ;", which run.sh refuses
    { y, node: { credentials: { sshPrivateKey: cfg.ssh } } });
  const discord = (name, method, url, body, y) => add(name, 'n8n-nodes-base.httpRequest', 4.2, {
    method, url, authentication: 'predefinedCredentialType', nodeCredentialType: 'discordBotApi',
    ...(body ? { sendBody: true, specifyBody: 'json', jsonBody: body } : {}),
    options: { timeout: 30000, response: { response: { neverError: true } } },
  }, { y, node: { credentials: { discordBotApi: cfg.discord } } });
  const CH = `${DISCORD}/channels/${cfg.channel}/messages`;
  const post = (name, textExpr, y) => discord(name, 'POST', CH,
    `={{ JSON.stringify({ content: ${JSON.stringify(T)} + ${textExpr}, allowed_mentions: { parse: [] } }) }}`, y);
  const reply = (name, textExpr, y) => discord(name, 'POST', CH,
    `={{ JSON.stringify({ content: ${JSON.stringify(T)} + ${textExpr}, allowed_mentions: { parse: [] }, `
    + `message_reference: { message_id: $getWorkflowStaticData('global').pending.msg } }) }}`, y);
  const parse = (from) => `JSON.parse($('${from}').first().json.stdout)`;
  const b64 = 'Buffer.from(JSON.stringify(payload)).toString("base64").replace(/\\+/g, "-").replace(/\\//g, "_")';

  // ---------------- Monday: scan, draft, review, test, push, ask ----------------
  add('Monday 07:00', 'n8n-nodes-base.scheduleTrigger', 1.2,
    { rule: { interval: [{ field: 'cronExpression', expression: '0 7 * * 1' }] } });
  ssh('Scan', 'scan');
  code('After scan', [
    `const r = ${parse('Scan')};`,
    "const st = $getWorkflowStaticData('global');",
    'if (r.paused) return [];   // paused on the host: say nothing, keep the last run',
    'st.last_run = r.last_run;',
    "const today = new Date().toISOString().slice(0, 10);",
    "const branch = (st.pending && st.pending.branch) || `facts/weekly-${today}`;",
    'return [{ json: { ...r, branch, today } }];',
  ].join('\n'));
  add('Needs Claude?', 'n8n-nodes-base.if', 2, { conditions: { options: { caseSensitive: true, typeValidation: 'loose' },
    combinator: 'and', conditions: [{ leftValue: '={{ $json.needs_claude }}', rightValue: true,
      operator: { type: 'boolean', operation: 'true', singleValue: true } }] } });
  post('Post quiet week', "$('After scan').first().json.message", 200);
  ssh('Draft', "={{ 'draft ' + $('After scan').first().json.branch }}", -200);
  ssh('Review', "={{ 'review ' + $('After scan').first().json.branch }}", -200);
  ssh('Test', 'test', -200);
  code('After tests', [
    `const t = ${parse('Test')};`,
    `const rv = ${parse('Review')};`,
    "const changes = rv.rows.filter((r) => ['fix', 'hide', 'no_change'].includes(r.outcome));",
    "const needs = rv.needs_you.map((r) => `${r.what} (${r.why || 'see the PR'})`).join('; ');",
    "if (!t.passed) return [{ json: { go: false, text: 'Planner check did not run: the planner tests failed on the drafted changes, so nothing was opened.\\n' + t.tail.slice(-1500) } }];",
    "if (!changes.length) return [{ json: { go: false, text: 'Planner check: something changed but no line needed a fix' + (needs ? '. Needs you: ' + needs : '') } }];",
    'return [{ json: { go: true, rows: rv.rows } }];',
  ].join('\n'), -200);
  add('Anything to ask?', 'n8n-nodes-base.if', 2, { conditions: { options: { caseSensitive: true, typeValidation: 'loose' },
    combinator: 'and', conditions: [{ leftValue: '={{ $json.go }}', rightValue: true,
      operator: { type: 'boolean', operation: 'true', singleValue: true } }] } }, { y: -200 });
  post('Post no-ask line', "$('After tests').first().json.text", 0);
  ssh('Push', "={{ 'push ' + $('After scan').first().json.branch }}", -400);
  code('Build ask', [
    `const p = ${parse('Push')};`,
    "const st = $getWorkflowStaticData('global');",
    "if (!p.pr) return [{ json: { opened: false, text: 'Planner check: drafted changes left nothing to commit, so there is nothing to approve this week.' } }];",
    "const report = $('After scan').first().json;",
    "const payload = { items: Object.entries(report.kinds || {}).flatMap(([k, n]) => Array(n).fill({ kind: k })),",
    "  rows: $('After tests').first().json.rows, pr_url: p.pr_url, week_of: report.today };",
    'st.ask = { payload, pr: p.pr, head: p.head, branch: report.branch, base: p.base, version: p.version };',
    `return [{ json: { opened: true, arg: ${b64} } }];`,
  ].join('\n'), -400);
  add('PR opened?', 'n8n-nodes-base.if', 2, { conditions: { options: { caseSensitive: true, typeValidation: 'loose' },
    combinator: 'and', conditions: [{ leftValue: '={{ $json.opened }}', rightValue: true,
      operator: { type: 'boolean', operation: 'true', singleValue: true } }] } }, { y: -400 });
  post('Post nothing to ask', "$('Build ask').first().json.text", -300);
  ssh('Render', "={{ 'render ' + $json.arg }}", -400);
  post('Post ask', `JSON.parse($('Render').first().json.stdout).text`, -400);
  code('Save ask', [
    "const st = $getWorkflowStaticData('global');",
    "const old = st.pending && st.pending.msg;",
    "const msg = $('Post ask').first().json.id;",
    "st.pending = { ...st.ask, msg, asked: new Date().toISOString(), reminded: false, waiting_for: 'batch' };",
    'return [{ json: { old: old || null } }];',
  ].join('\n'), -400);
  add('Old ask to remove?', 'n8n-nodes-base.if', 2, { conditions: { options: { caseSensitive: true, typeValidation: 'loose' },
    combinator: 'and', conditions: [{ leftValue: '={{ $json.old }}', rightValue: '',
      operator: { type: 'string', operation: 'notEmpty', singleValue: true } }] } }, { y: -400 });
  discord('Delete old ask', 'DELETE', `={{ '${CH}/' + $json.old }}`, null, -400);

  chain('Monday 07:00', 'Scan', 'After scan', 'Needs Claude?');
  link('Needs Claude?', 'Draft', 0);
  link('Needs Claude?', 'Post quiet week', 1);
  chain('Draft', 'Review', 'Test', 'After tests', 'Anything to ask?');
  link('Anything to ask?', 'Push', 0);
  link('Anything to ask?', 'Post no-ask line', 1);
  chain('Push', 'Build ask', 'PR opened?');
  link('PR opened?', 'Render', 0);
  link('PR opened?', 'Post nothing to ask', 1);
  chain('Render', 'Post ask', 'Save ask', 'Old ask to remove?');
  link('Old ask to remove?', 'Delete old ask', 0);

  // ---------------- Every 10 minutes: read the reaction, act ----------------
  newRow();
  add('Every 10 minutes', 'n8n-nodes-base.scheduleTrigger', 1.2,
    { rule: { interval: [{ field: 'minutes', minutesInterval: 10 }] } }, { y: 700 });
  code('Anything waiting?', [
    "const st = $getWorkflowStaticData('global');",
    'const p = st.pending || {};',
    "const stale = st.last_run && (Date.now() - Date.parse(st.last_run)) > 8 * 86400000 && st.missed_alerted !== st.last_run;",
    'if (p.shipping) return [];   // a ship is running: it moves the head and closes the PR itself',
    'if (!p.pr && !stale) return [];',
    'return [{ json: { pr: p.pr || null, msg: p.msg || null } }];',
  ].join('\n'), 700);
  // Who reacted, not how many: only the approver's own ✅ or ❌ counts.
  discord('Who said yes', 'GET', `={{ $('Anything waiting?').first().json.msg ? '${CH}/' + $('Anything waiting?').first().json.msg + '/reactions/%E2%9C%85?limit=100' : '${DISCORD}/gateway' }}`, null, 700);
  discord('Who said no', 'GET', `={{ $('Anything waiting?').first().json.msg ? '${CH}/' + $('Anything waiting?').first().json.msg + '/reactions/%E2%9D%8C?limit=100' : '${DISCORD}/gateway' }}`, null, 700);
  // An empty reaction list is no items; keep going so 'no answer yet' still reaches decide.
  nodes.filter((n) => ['Who said yes', 'Who said no'].includes(n.name)).forEach((n) => { n.alwaysOutputData = true; });
  ssh('PR state', "={{ 'pr ' + ($('Anything waiting?').first().json.pr || 0) }}", 700);
  ssh('What is live', 'live', 700);
  code('Ask decide', [
    "const st = $getWorkflowStaticData('global');",
    `const approver = '${cfg.approverUserId}';`,
    "const by = (node) => { const users = $(node).all().map((i) => i.json); return users.some((u) => u && u.id === approver) ? 1 : 0; };",
    "const reactions = { '✅': by('Who said yes'), '❌': by('Who said no') };",
    "let pr = null; try { pr = JSON.parse($('PR state').first().json.stdout); } catch (e) { pr = null; }",
    `const live = { ...${parse('What is live')}, batch_base: (st.pending || {}).base };`,
    "const pending = { ...(st.pending || {}), last_run: st.last_run, missed_alerted: st.missed_alerted };",
    'const payload = { pending, reactions, pr, live, now: new Date().toISOString().slice(0, 19) };',
    `return [{ json: { arg: ${b64}, pr } }];`,
  ].join('\n'), 700);
  ssh('Decide', "={{ 'decide ' + $json.arg }}", 700);
  code('Route', [
    `const d = ${parse('Decide')};`,
    "const st = $getWorkflowStaticData('global');",
    "const p = st.pending || {};",
    `const link = 'https://discord.com/channels/${cfg.guild}/${cfg.channel}/' + p.msg;`,
    "const day = new Date().toISOString().slice(0, 10);",
    "return [{ json: { action: d.action, pr: p.pr, head: p.head, day, link } }];",
  ].join('\n'), 700);
  const acts = ['remind', 'close', 'void', 'ask_other_work', 'ship', 'missed_run'];
  add('Action', 'n8n-nodes-base.switch', 3.2, { rules: { values: acts.map((a) => ({ outputKey: a, renameOutput: true,
    conditions: { options: { caseSensitive: true, typeValidation: 'strict' }, combinator: 'and',
      conditions: [{ leftValue: '={{ $json.action }}', rightValue: a, operator: { type: 'string', operation: 'equals' } }] } })) },
  options: { fallbackOutput: 'none' } }, { y: 700 });
  chain('Every 10 minutes', 'Anything waiting?', 'Who said yes', 'Who said no', 'PR state', 'What is live', 'Ask decide', 'Decide',
    'Route', 'Action');

  // remind
  reply('Remind', "'Still waiting for you: react ✅ to publish these planner facts everywhere, ❌ to close them.'", 500);
  code('Mark reminded', "$getWorkflowStaticData('global').pending.reminded = true;\nreturn [{ json: {} }];", 500);
  chain('Remind', 'Mark reminded');
  link('Action', 'Remind', 0);
  // close
  ssh('Close PR', "={{ 'close ' + $('Route').first().json.pr }}", 600);
  reply('Say closed', "'Closed. Nothing changed on the planner.'", 600);
  code('Clear after close', "const st = $getWorkflowStaticData('global');\ndelete st.pending; delete st.ask;\nreturn [{ json: {} }];", 600);
  chain('Close PR', 'Say closed', 'Clear after close');
  link('Action', 'Close PR', 1);
  // void: the PR changed since Harun saw it; ask again with the same rows and the new head
  code('Ask again', [
    "const st = $getWorkflowStaticData('global');",
    "const pr = $('Ask decide').first().json.pr || {};",
    'st.ask = { ...st.pending, head: pr.head };',
    'const payload = st.ask.payload;',
    `return [{ json: { arg: ${b64} } }];`,
  ].join('\n'), 800);
  reply('Say changed', "'This batch changed after this message, so this ✅ does nothing. A fresh ask follows.'", 800);
  chain('Say changed', 'Ask again', 'Render');
  link('Action', 'Say changed', 2);
  // ask_other_work
  reply('Ask other work', "'Other work is waiting to go live in jobsearchPal or on palstack.io. React ✅ on THIS message to ship it all together with these facts, ❌ to close the facts batch.'", 900);
  code('Wait for other work', [
    "const st = $getWorkflowStaticData('global');",
    "st.pending.msg = $('Ask other work').first().json.id;",
    "st.pending.waiting_for = 'other_work'; st.pending.asked = new Date().toISOString(); st.pending.reminded = false;",
    'return [{ json: {} }];',
  ].join('\n'), 900);
  chain('Ask other work', 'Wait for other work');
  link('Action', 'Ask other work', 3);
  // ship
  code('Mark shipping', "$getWorkflowStaticData('global').pending.shipping = true;\nreturn [{ json: {} }];", 1000);
  ssh('Ship', "={{ 'ship ' + [$('Route').first().json.pr, $('Route').first().json.head, $('Route').first().json.day, $('Route').first().json.link].join(' ') }}", 1000);
  code('Ship report', [
    `const r = ${parse('Ship')};`,
    "const lines = (r.live || []).map((l) => '- ' + l);",
    "let text = r.ok ? 'Live. ' + (r.test ? 'Test mode: nothing was merged.' : '') : `Stopped at \"${r.failed_step}\": ${r.error}`;",
    "if (lines.length) text += '\\n' + lines.join('\\n');",
    "if (r.rollback && (r.rollback.homepage || r.rollback.demo)) text += `\\nRollback: palbuild rollback homepage (to ${r.rollback.homepage || '-'}); jobsdemo from ${r.rollback.demo || '-'}.`;",
    "if (r.ok && r.docmost === false) text += '\\nNot in Docmost yet (written to the unpublished list on llm).';",
    "if (r.ok && !r.test && ($getWorkflowStaticData('global').pending || {}).waiting_for === 'other_work') text += '\\nubuntu: other work went out with these facts, so ubuntu needs a normal deploy (its hourly pull only takes facts).';",
    "if (!r.ok) text += '\\nPolling has stopped. Fix it by hand, then react ❌ here to clear it.';",
    'return [{ json: { text, ok: r.ok } }];',
  ].join('\n'), 1000);
  reply('Say shipped', "$('Ship report').first().json.text", 1000);
  code('Clear after ship', [
    "const st = $getWorkflowStaticData('global');",
    "if ($('Ship report').first().json.ok) { delete st.pending; delete st.ask; }",
    "else { st.pending.shipping = false; st.pending.failed = true; st.pending.msg = $('Say shipped').first().json.id || st.pending.msg; }",
    'return [{ json: {} }];',
  ].join('\n'), 1000);
  chain('Mark shipping', 'Ship', 'Ship report', 'Say shipped', 'Clear after ship');
  link('Action', 'Mark shipping', 4);
  // missed_run
  post('Say missed', "'Planner check did not run: no run since ' + String($getWorkflowStaticData('global').last_run).slice(0, 10)", 1100);
  code('Mark missed', "const st = $getWorkflowStaticData('global');\nst.missed_alerted = st.last_run;\nreturn [{ json: {} }];", 1100);
  chain('Say missed', 'Mark missed');
  link('Action', 'Say missed', 5);

  return { name: 'Planner facts weekly', nodes, connections,
    settings: { executionOrder: 'v1', timezone: 'America/New_York', errorWorkflow: cfg.errorWorkflowId,
      executionTimeout: 3600, saveManualExecutions: true } };
}

function buildErrorWorkflow(cfg) {
  const { nodes, connections, add, chain } = builder('pfe');
  add('On error', 'n8n-nodes-base.errorTrigger', 1, {});
  add('Tell Harun', 'n8n-nodes-base.httpRequest', 4.2, {
    method: 'POST', url: `${DISCORD}/channels/${cfg.channel}/messages`, authentication: 'predefinedCredentialType',
    nodeCredentialType: 'discordBotApi', sendBody: true, specifyBody: 'json',
    jsonBody: "={{ JSON.stringify({ content: 'Planner check did not run: ' + ($json.execution.lastNodeExecuted || 'a step') + ', ' + String(($json.execution.error || {}).message || 'unknown error').slice(0, 300), allowed_mentions: { parse: [] } }) }}",
    options: { timeout: 30000 },
  }, { node: { credentials: { discordBotApi: cfg.discord } } });
  chain('On error', 'Tell Harun');
  return { name: 'Planner facts weekly: errors', nodes, connections, settings: { executionOrder: 'v1' } };
}

module.exports = { buildWorkflow, buildErrorWorkflow, VERBS };

if (require.main === module) {
  const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  if (process.argv.includes('--test')) cfg.testMode = true;
  const wf = process.argv.includes('--errors') ? buildErrorWorkflow(cfg) : buildWorkflow(cfg);
  process.stdout.write(JSON.stringify(wf, null, 1) + '\n');
}
