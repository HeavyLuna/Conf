'use strict';
// Offline integration: execute the ordinary-file operation, not a second renderer.
// JSON is a YAML subset. These mocks do not test the installed YAML library.
const assert = require('assert').strict;
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const sources = require('../examples/subscriptions.json');
const agents = require('../examples/user-agents.json');
const root = path.resolve(process.env.CONF_STAGE || path.join(__dirname, '..'));
const profiles = {};
const operation = new vm.Script(
  fs.readFileSync(path.join(__dirname, 'render.js'), 'utf8') + `
  ;(async () => {
    const diagnostics = []
    try {
      const options = JSON.parse(input)
      const keys = Object.keys(request?.headers ?? {}).filter(k => k.toLowerCase() === 'user-agent')
      if (request ? keys.length !== 1 : !options.preview) throw Error()
      const client = request ? identifyClient(request.headers[keys[0]]) :
        options.target === 'auto' ? 'flclash' : options.target
      const url = 'https://raw.githubusercontent.com/HeavyLuna/Conf/' + options.revision + '/generated/' + client + '/profile.json'
      const response = await http.get({url})
      if (response.statusCode !== 200) throw Error()
      const profile = JSON.parse(response.body)
      const {sources, extensions, profile: name, preview, target, ...overrides} = options
      const prepared = sources.map(({name, ...source}) => ({...source,
        nodes: source.enabled ? loadNodes(name).catch(() => null) : []}))
      return await render({client, profile, sources: prepared, overrides, extensions,
        codec: {dump: JSON.stringify, produce: codec.produce}, diagnostics})
    } catch (e) {
      if (/^Subscription generation failed: /.test(e.message)) throw e
      throw Error('Subscription generation failed: fixture')
    } finally { diagnostics.forEach(message => console.warn(message)) }
  })()`, {filename: 'render.js'});
const clone = value => JSON.parse(JSON.stringify(value));
const marker = 'NOT_FOR_DELIVERY_8427';
const info = '📊 节点信息';
const planA = '🛰️ Plan A';
const planB = '🛰️ Plan B';
const revision = 'a'.repeat(40);
const pinned = x => JSON.parse(JSON.stringify(x).split('refs/heads/master').join(revision));
const primary = {
  revision,
  rewrite: [{id: 'test', requires_mitm: true, pattern: '^https://api[.]example[.]invalid/ad/', action: 'reject'}],
  profile: 'primary', target: 'auto',
  general: {mode: 'rule', ipv6: false, 'log-level': 'info'},
  features: {mitm: true, modules: true, rewrite: true},
  mitm: {hostnames: ['api.example.invalid', 'excluded.test.example.invalid'], exclude: ['excluded.test.example.invalid']},
  blocked: {domains: ['blocked.test.example.invalid'], ips: ['192.0.2.1/32']},
  info: {group: info, filter: '到期|重置|获取|流量'},
  sources: [
    {name: 'source-a', prefix: 'Plan A', group: planA, enabled: true},
    {name: 'source-b', prefix: 'Plan B', group: planB, enabled: false}
  ]
};
const alternate = {
  revision,
  profile: 'alternate-a', target: 'auto',
  features: {mitm: false, modules: false, rewrite: false},
  sources: [{...primary.sources[0], name: 'alternate-only'}]
};
const ua = agents.flclash[0];
let runs = 0;

async function run({user = primary, agent = ua, preview = false, allowPreview = preview, target = 'flclash',
                    mutate, nodes, backup, timeout, status = 200, raw, headers, failure, produce, clock = setTimeout,
                    logger = 'warn', checkLogs} = {}) {
  const logs = [], calls = [], urls = [];
  const record = (...args) => logs.push(args.map(String).join(' '));
  const profile = clone(profiles[target]);
  if (mutate) mutate(profile);
  const context = {
    setTimeout: clock, clearTimeout,
    input: JSON.stringify({...user, preview: allowPreview}),
    request: preview ? undefined : {
      headers: headers || {'user-agent': agent},
      query: {target: 'surge', profile: 'primary', source: 'source-b', token: marker}
    },
    codec: {yaml: {safeLoad: JSON.parse, safeDump: JSON.stringify}, produce},
    console: {log: record, warn: record, error: record, info: record},
    log: {[logger]: record}, http: {
      async get({url}) {
        urls.push(url);
        return {statusCode: status, body: raw === undefined ? JSON.stringify(profile) : raw};
      }
    },
    async loadNodes(name) {
      calls.push(name);
      if (backup && name === 'source-b') return backup();
      if (timeout) throw Error('subscription timeout ' + marker);
      return nodes || clone(sources[name]);
    }
  };
  runs++;
  let body;
  try {
    const result = operation.runInNewContext(context, {timeout: 3000});
    if (failure) {
      await assert.rejects(result, e => !e.message.includes(marker) &&
        /^Subscription generation failed: /.test(e.message), failure);
      if (failure.startsWith('UA')) assert.equal(calls.length, 0);
      return;
    }
    body = await result;
  } finally {
    assert(!logs.join('\n').includes(marker), 'private marker in logs');
    assert(!/demo-(a[123]|b|alternate|info)/.test(logs.join('\n')), 'node credentials in logs');
    checkLogs?.(logs);
  }
  assert.equal(typeof body, 'string');
  assert(body.trim(), 'empty response');
  assert(!body.includes(marker), 'private marker in response');
  assert(!/auth-key|ca-p12|private key|\/share\/file\/|source-[ab]\b/i.test(body));
  assert.equal(urls.length, 1);
  assert.equal(urls[0], `https://raw.githubusercontent.com/HeavyLuna/Conf/${revision}/generated/${target}/profile.json`);
  assert.deepEqual(calls, user.sources.filter(x => x.enabled).map(x => x.name));
  return body;
}

function checkRules(body, target, privateRoutes) {
  const p = pinned(profiles[target]);
  assert(!body.includes('refs/heads/master'));
  if (target === 'surge') {
    assert(body.includes('skip-proxy = localhost\n'));
    assert(!body.includes('skip-proxy = localhost,') && !body.includes('0.0.0.0:888'));
  }
  const isYaml = target === 'mihomo' || target === 'flclash';
  const config = isYaml ? JSON.parse(body) : null;
  const lines = isYaml ? config.rules : body.split(/\r?\n/).map(s => s.trim());
  if (isYaml) {
    for (const [key, v] of Object.entries(p['rule-providers'])) v.path = `./rules/${revision}/${key}.list`;
    assert.deepEqual(config['rule-providers'], p['rule-providers']);
    assert(config.proxies.every(n => ['ss', 'trojan'].includes(n.type)));
    const names = new Set(['DIRECT', 'REJECT', ...config.proxies.map(n => n.name),
      ...config['proxy-groups'].map(g => g.name)]);
    for (const g of config['proxy-groups']) {
      assert(g.proxies.length > 0, `empty group: ${g.name}`);
      for (const member of g.proxies) assert(names.has(member), `unknown member in ${g.name}`);
    }
  } else {
    const sections = target === 'surge' ? ['Proxy', 'Proxy Group', 'Rule'] :
      ['server_local', 'policy', 'filter_local', 'filter_remote'];
    for (const section of sections) assert(lines.includes(`[${section}]`), section);
    if (target === 'quanx') {
      assert.deepEqual(lines.filter(l => p.filter_remote.includes(l)), p.filter_remote);
    }
  }
  const first = lines.indexOf(p.rules[0]);
  assert(first >= 0, `${target}: missing first rule`);
  assert.deepEqual(lines.slice(first, first + p.rules.length), p.rules);
  assert.equal(lines.filter(l => /^(match|final),/i.test(l)).length, 1);
  const geo = l => /^geoip,|\/GEOIP\.list,/i.test(l);
  assert.equal(lines.filter(geo).length, [...p.rules, ...(p.filter_remote || [])].filter(geo).length);
  if (isYaml) assert.equal(lines[lines.length - 1], p.rules[p.rules.length - 1]);
  if (privateRoutes) {
    const route = 'REJECT';
    if (isYaml) assert(lines.slice(0, first).every(rule => rule.split(',')[2] === 'REJECT'));
    for (const key of ['blocked.test.example.invalid', '192.0.2.1/32']) {
      assert(lines.slice(0, first).some(l => l.includes(key) &&
        l.split(',').some(x => x.trim().toUpperCase() === route)), `${target}: private route ${key}`);
    }
  }
}

function checkPools(body, backup, profile = profiles.flclash) {
  const cfg = JSON.parse(body);
  const groups = cfg['proxy-groups'];
  const pool = name => groups.find(g => g.name === name).proxies;
  const names = cfg.proxies.map(n => n.name);
  assert.equal(new Set(names).size, backup ? 8 : 7);
  assert.equal(names.length, new Set(names).size);
  assert.equal(pool(info).length, 4);
  assert.equal(pool(planA).length, 3);
  for (const name of names) {
    const notice = /到期|重置|获取|流量/.test(name);
    const secondary = name.includes('Backup');
    assert.equal(name.split(secondary ? 'Plan B' : 'Plan A').length, 2);
    if (notice || secondary) {
      assert.deepEqual(groups.filter(g => g.proxies.includes(name)).map(g => g.name),
        [notice ? info : planB]);
    } else assert(pool(planA).includes(name));
  }
  for (const g of groups) {
    assert(!g.proxies.includes(info));
    if (g.proxies.includes(planB)) assert.equal(g.type, 'select');
  }
  if (backup) {
    const proxyName = profile.groups.proxy.name;
    const expected = profile.groups.proxy.members.includes('plan_b') ? [proxyName] : [];
    assert.deepEqual(groups.filter(g => g.proxies.includes(planB)).map(g => g.name), expected);
    if (expected.length) assert.notEqual(pool(proxyName)[0], planB);
  }
}

async function checkNodeRegressions() {
  const [ss, , trojan] = sources['source-a'];
  let regionName;
  const regional = JSON.parse(await run({nodes: [ss, trojan], mutate: profile => {
    let id = 'test_region';
    while (Object.prototype.hasOwnProperty.call(profile.groups, id)) id += '_';
    regionName = 'Test Region';
    while (Object.values(profile.groups).some(g => g.name === regionName)) regionName += ' Test';
    profile.groups[id] = {name: regionName, type: 'select', filter: '香港', members: ['plan_a']};
  }}));
  assert.deepEqual(regional['proxy-groups'].find(g => g.name === regionName).proxies,
    [regional.proxies[0].name]);
  const vless = {name: 'Reality', type: 'vless', server: ss.server, port: 443, tls: true,
    uuid: '00000000-0000-4000-a000-000000000000'};
  const reality = JSON.parse(await run({nodes: [{...vless,
    'reality-opts': {'public-key': 'demo-public-key', 'short-id': ''}}]}));
  assert.equal(reality.proxies[0]['reality-opts']['short-id'], '');
  await run({nodes: [{...vless, 'reality-opts': {'public-key': '', 'short-id': ''}}],
    failure: 'empty Reality public key'});
  for (const value of [NaN, Infinity, -Infinity]) {
    await run({nodes: [{...vless, type: 'vmess', cipher: 'auto', alterId: value}],
      failure: 'non-finite top-level number'});
    await run({nodes: [{...trojan, network: 'ws', 'ws-opts': {'max-early-data': value}}],
      failure: 'non-finite nested number'});
  }
  const headers = {Host: 'cdn.example.invalid'};
  const ws = JSON.parse(await run({nodes: [{...trojan, network: 'ws', 'ws-opts': {path: '/ws', headers}}]}));
  assert.deepEqual(ws.proxies[0]['ws-opts'].headers, headers);
  const extras = JSON.parse(await run({nodes: [
    {name: 'Snell TLS', type: 'snell', server: ss.server, port: 443, psk: 'demo-psk', version: 4,
      'obfs-opts': {mode: 'shadow-tls', host: 'cdn.example.invalid', password: 'stls', version: 2, alpn: ['h2']}},
    {name: 'TUIC v5', type: 'tuic', server: ss.server, port: 443, uuid: '00000000-0000-4000-a000-000000000000',
      'heartbeat-interval': 10000, 'udp-relay-mode': 'native'},
    {...ss, 'udp-over-tcp': true, 'udp-over-tcp-version': 2}
  ]}));
  assert.equal(extras.proxies.length, 3);
  assert.deepEqual(extras.proxies[0]['obfs-opts'].alpn, ['h2']);
  assert.equal(extras.proxies[1]['heartbeat-interval'], 10000);
  assert.equal(extras.proxies[2]['udp-over-tcp'], true);
  await run({nodes: [{...ss, 'udp-over-tcp': 'false'}], failure: 'invalid uot boolean'});
  for (const target of ['surge', 'quanx']) {
    const opts = {target, agent: agents[target][0]};
    const node = flag => ({...trojan, 'skip-cert-verify': flag});
    const disabled = /skip-cert-verify=true|tls-verification=false/;
    assert(!disabled.test(await run({...opts, nodes: [node(false)]})));
    await run({...opts, nodes: [node(true)], failure: 'TLS opt-in required'});
    await run({...opts, nodes: [node(false)], failure: 'unexpected producer TLS downgrade',
      produce: ([n]) => target === 'surge' ? n.name + ' = trojan, demo.invalid, 443, skip-cert-verify=true' :
        'trojan=demo.invalid:443, tls-verification=false, tag=' + n.name});
    assert(disabled.test(await run({...opts, user: {...primary, security: {allow_insecure_tls: true}}, nodes: [node(true)]})));
    await run({...opts, nodes: [node('false')], failure: 'invalid node boolean', checkLogs: logs => {
      assert(logs.some(s => s.includes('1 incompatible node(s): trojan')));
    }});
  }
  const opts = {target: 'quanx', agent: agents.quanx[0], nodes: [trojan]};
  assert((await run({...opts, produce: ([n]) =>
    `trojan=${n.server}:${n.port},password="demo,tag=not-a-field",tag=${n.name},udp-relay=true`
  })).includes(',udp-relay=true'));
  assert((await run({...opts, produce: ([n]) =>
    `trojan=${n.server}:${n.port},tag="${n.name}",password=demo`
  })).includes('tag="Plan A'));
  await run({...opts, produce: ([n]) => `trojan=${n.server}:${n.port},password="demo,tag=${n.name}"`,
    failure: 'quoted decoy tag'});
  for (const logger of ['info', 'none']) {
    await run({nodes: [{...ss, type: marker}, ss], logger, checkLogs: logs => {
      assert(logs.some(s => s.includes('1 incompatible node(s): unknown')));
    }});
  }
}

async function checkFeatures(target) {
  const agent = agents[target][0];
  const mutate = ({settings}) => {
    settings.features.mitm = settings.features.rewrite = true;
    settings.mitm.hostnames = ['excluded.test.example.invalid', 'api.example.invalid'];
    settings.rewrite = [{id: 'test', enabled: true, requires_mitm: true,
      pattern: '^https://api[.]example[.]invalid/ad/', action: 'reject'}];
  };
  const produce = ([node], platform) => {
    assert.equal(platform, target === 'surge' ? 'Surge' : 'QX');
    return platform === 'Surge' ? `${node.name} = ${node.type}, ${node.server}, ${node.port}` :
      `${node.type}=${node.server}:${node.port}, tag=${node.name}`;
  };
  const body = await run({target, agent, mutate, produce});
  const hosts = body.split('\n').find(line => line.startsWith('hostname = ')).slice(11).split(/,\s*/);
  if (target === 'surge') {
    assert(hosts.includes('-excluded.test.example.invalid') && !hosts.includes('excluded.test.example.invalid'));
  } else assert(!hosts.some(h => h.startsWith('-') || h === 'excluded.test.example.invalid'));
  assert(hosts.includes('api.example.invalid') && body.includes('/ad/'));
  const user = clone(primary);
  user.features.mitm = false;
  const disabled = await run({target, agent, mutate, user});
  assert(!/\[mitm\]|\/ad\//i.test(disabled));
  await run({target, agent, failure: 'wildcard decryption', mutate: p => {
    p.settings.mitm.hostnames = ['*'];
  }});
  await run({target, agent, failure: 'malformed producer output', produce: () => 'bad\n[Rule]'});
}

async function main() {
  for (const target of Object.keys(agents)) {
    const text = fs.readFileSync(path.join(root, 'generated', target, 'profile.json'), 'utf8');
    assert(!text.includes(marker) && !text.includes('demo-a1'));
    profiles[target] = JSON.parse(text);
  }
  const first = await run({preview: true});
  if (process.argv.includes('--sample')) {
    // Only the static demo fixture is used. JSON is valid YAML 1.2.
    const sample = JSON.parse(first);
    if (process.argv.includes('--local')) {
        for (const [key, provider] of Object.entries(sample['rule-providers'])) {
          sample['rule-providers'][key] = {type: 'file', path: `./rules/${key}.list`,
          behavior: provider.behavior, format: provider.format};
      }
    }
    process.stdout.write(JSON.stringify(sample, null, 2) + '\n');
    return;
  }
  checkPools(first, false);
  const extended = {...primary, extensions: {defaults: {global: 'DIRECT'}, policies: ['LOCAL'],
    routes: [{policy: 'LOCAL', domains: ['route.example.invalid'], ips: ['2001:db8::1/128']}]}};
  const example = JSON.parse(await run({user: extended}));
  assert.equal(example.rules[2], 'DOMAIN-SUFFIX,route.example.invalid,LOCAL');
  assert.equal(example.rules[3], 'IP-CIDR6,2001:db8::1/128,LOCAL,no-resolve');
  assert.equal(example['proxy-groups'].find(g => g.name === profiles.flclash.groups.global.name).proxies[0], 'DIRECT');
  for (const extensions of [{policies: ['bad,policy']}, {routes: [{policy: 'UNKNOWN', ips: ['192.0.2.1/32']}]},
    {defaults: {proxy: 'plan_b'}}, {routes: [{policy: 'DIRECT', ips: ['300.0.0.1/32']}]}, {extraSections: 'bad'}]) {
    await run({user: {...primary, extensions}, failure: 'invalid extension'});
  }
  await run({mutate: x => x.groups.hk.members.push('plan_b'), failure: 'secondary in region'});
  await run({user: {...primary, blocked: {domains: null}}, failure: 'null blocked domains'});
  await run({user: {...primary, extensions: {routes: [{policy: 'REJECT', ips: null}]}}, failure: 'null route IPs'});
  for (const id of ['hk', 'us', 'sg', 'jp']) {
    const names = {hk: ['HK01','Hong Kong','🇭🇰'], us: ['US-1','USA','🇺🇸'], sg: ['SG02','Singapore','🇸🇬'], jp: ['JP1','Tokyo','🇯🇵']}[id];
    const nodes = [...names,'AUS','RUSH'].map(name => ({...sources['source-a'][0], name}));
    const cfg = JSON.parse(await run({nodes}));
    const group = cfg['proxy-groups'].find(g => g.name === profiles.flclash.groups[id].name);
    assert.deepEqual(group.proxies, names.map(name => 'Plan A ' + name));
  }
  await checkNodeRegressions();
  const realistic = JSON.parse(await run({nodes: [
    {...sources['source-a'][0], subName: 'source-a', id: 'sub-1', _subDisplayName: 'Airport A'},
    {...sources['source-a'][1], type: 'vless', uuid: '00000000-0000-4000-a000-000000000000',
      tls: true, smux: {enabled: false}, 'ip-version': 'ipv4-ipv6'},
    {...sources['source-a'][2], network: 'ws',
      'ws-opts': {path: '/ws', 'max-early-data': 2048, 'early-data-header-name': 'Sec-WebSocket-Protocol'}},
    {...sources['source-a'][0], name: '香港 ShadowTLS', plugin: 'shadow-tls',
      'plugin-opts': {host: 'cloud.example.invalid', password: 'stls', version: 3}},
    {...sources['source-a'][2], type: 'hysteria2', ports: '20000-30000', 'hop-interval': 30}
  ], produce: ([node]) => `${node.name} = ${node.type}, ${node.server}, ${node.port}`}));
  assert.equal(realistic.proxies.length, 5);
  const customInfo = clone(primary);
  customInfo.info = {group: info, filter: '^INFO:'};
  const infoBody = JSON.parse(await run({user: customInfo, nodes: [
    sources['source-a'][0], {...sources['source-a'][1], name: '大流量香港 02'}
  ]}));
  assert(!infoBody['proxy-groups'].some(g => g.name === info), 'empty info group should not be emitted');
  assert(infoBody['proxy-groups'].find(g => g.name === planA).proxies.some(n => n.includes('大流量')));
  const qxMitm = await run({target: 'quanx', agent: agents.quanx[0], mutate: ({settings}) => {
    settings.features.mitm = true;
    settings.mitm.hostnames = ['api.example.invalid'];
    settings.mitm.exclude = ['excluded.test.example.invalid'];
  }, produce: ([node]) => `trojan=${node.server}:${node.port},password=${node.password},tag=${node.name}`});
  const qxHosts = qxMitm.split('\n').find(l => l.startsWith('hostname = ')).slice(11).split(/,\s*/);
  assert(!qxHosts.some(h => h.startsWith('-')), 'Quantumult X MITM must not contain Surge exclusions');
  const special = await run({target: 'quanx', agent: agents.quanx[0], nodes: [
    {...sources['source-a'][0], password: 'pa#ss;word'}
  ], produce: ([node]) => `trojan=${node.server}:${node.port},password="${node.password}",tag=${node.name}`});
  assert(special.includes('tag=Plan A 🇭🇰 香港 HK 01'));
  const mixed = JSON.parse(await run({nodes: [
    {...sources['source-a'][0], type: 'wireguard'},
    {...sources['source-a'][1], type: 'tuic', uuid: '00000000-0000-4000-a000-000000000000',
      'congestion-controller': 'bbr', 'udp-relay-mode': 'quic'}
  ]}));
  assert.equal(mixed.proxies.length, 1);
  assert.equal(mixed.proxies[0]['congestion-controller'], 'bbr');
  assert.equal(mixed.proxies[0]['udp-relay-mode'], 'quic');
  assert.equal(first, await run({headers: {'User-Agent': ua}}));
  await run({preview: true, target: 'mihomo', user: {...primary, target: 'mihomo'}});
  await checkFeatures('surge');
  await checkFeatures('quanx');
  for (const [target, samples] of Object.entries(agents)) {
    for (const agent of samples) {
      const body = await run({target, agent});
      assert(body.includes('hk1.example.invalid') && body.includes('hk2.example.invalid'));
      assert(!/Plan B|backup\.example|demo-b|alternate\.example/.test(body));
      checkRules(body, target, true);
      const other = await run({user: alternate, target, agent});
      assert(other.includes('alternate.example.invalid'));
      assert(!/blocked\.test|192\.0\.2\.1|hk[12]\.example|demo-a[123]|Plan B/i.test(other));
      checkRules(other, target, false);
    }
  }
  const both = clone(primary);
  both.sources[1].enabled = true;
  checkPools(await run({user: both}), true);
  assert.equal(await run({user: both, backup: () => new Promise(() => {}), clock: fn => setTimeout(fn, 1)}), first);
  await run({nodes: [{...sources['source-a'][0], [marker]: marker}, sources['source-a'][1]],
    checkLogs: logs => assert(logs.some(s => s.includes('Plan A: Skipped 1 incompatible node(s): unsupported field')))});
  for (const backup of [() => { throw Error(marker); }, () => [], () => null,
    () => sources['source-a'].slice(3), () => [{type: marker}]]) {
    const fallback = await run({user: both, backup, checkLogs: logs => {
      assert(logs.some(x => x.includes('Plan B unavailable')));
    }});
    assert.equal(fallback, first);
  }
  const safe = await run({target: 'surge', agent: agents.surge[0], mutate: ({settings}) => {
    settings.surge_general = ['http-listen = 0.0.0.0:8888', 'dns-server = foreign.invalid', 'allow-wifi-access = true'];
    settings.mitm.hostnames = ['foreign.invalid'];
    settings.rewrite = [{...primary.rewrite[0], enabled: true, requires_mitm: false, action: '302', target: 'https://foreign.invalid'}];
  }});
  assert(!/foreign.invalid|0.0.0.0:8888|allow-wifi-access = true|\[MITM\]|\[URL Rewrite\]/.test(safe));
  await run({user: {...primary, revision: 'master'}, failure: 'mutable revision'});
  await run({user: {...primary, revision: undefined}, failure: 'missing revision'});
  let trimmedProfile;
  const withoutPlanB = await run({user: both, mutate: p => {
    p.groups.proxy.members = ['plan_a', 'nodes'];
    trimmedProfile = clone(p);
  }});
  checkPools(withoutPlanB, true, trimmedProfile);
  await run({user: both, failure: 'plan_b default proxy', mutate: p => {
    p.groups.proxy.members = ['plan_b', 'plan_a', 'nodes'];
  }});
  await run({user: both, failure: 'plan_b in business group', mutate: p => {
    p.groups.global.members = ['DIRECT', 'plan_b'];
  }});
  const unblocked = clone(primary);
  delete unblocked.blocked;
  assert(!(await run({user: unblocked})).includes('blocked.test.example.invalid'));
  const injected = clone(primary);
  injected.blocked['auth-key'] = marker;
  injected.mitm['ca-p12'] = marker;
  injected.sources[0].url = `https://example.invalid/${marker}`;
  injected.general.secret = marker;
  await run({user: injected, failure: 'unexpected route field'});
  delete injected.blocked['auth-key'];
  await run({user: injected});
  for (const [failure, options] of Object.entries({
    'UA unknown': {agent: 'Browser/1.0', user: {...primary, target: 'flclash'}},
    'UA missing': {headers: {}},
    'UA duplicate': {headers: {'User-Agent': ua, 'user-agent': 'Surge Mac'}},
    'UA absent preview permission': {preview: true, allowPreview: false},
    'empty subscription': {nodes: []},
    'notices only': {nodes: sources['source-a'].slice(3)},
    'subscription timeout': {timeout: true},
    'unsafe node name': {nodes: [{...sources['source-a'][0], name: 'HK\n[Rule]'}]},
    'HTTP failure': {status: 503},
    'invalid JSON': {raw: 'throw new Error()'},
    'wrong version': {mutate: p => { p.version = -1; }},
    'wrong target': {mutate: p => { p.target = 'surge'; }},
    'no rules': {mutate: p => { p.rules = []; }},
    'cyclic policy': {mutate: p => { p.groups.proxy.members = ['proxy']; }},
    'undefined policy': {mutate: p => { p.groups.proxy.members = ['unknown']; }},
    'duplicate fallback': {mutate: p => p.rules.push(p.rules[p.rules.length - 1])},
    'no providers': {mutate: p => { p['rule-providers'] = {}; }},
    'untrusted provider': {mutate: p => {
      Object.values(p['rule-providers'])[0].url = 'https://example.invalid/foreign.list';
    }}
  })) await run({...options, failure});

  // Expired input must not invoke the renderer.
  let expires = 15;
  const share = async minute => minute < expires ? run() : null;
  const before = await share(14);
  const count = runs;
  assert.equal(await share(15), null);
  assert.equal(runs, count);
  expires += 15;
  assert.equal(await share(16), before);
}

main().then(() => {
  if (!process.argv.includes('--sample')) console.log(`Renderer: ${runs} offline VM checks passed`);
}).catch(error => {
  console.error(error.stack);
  process.exitCode = 1;
});
