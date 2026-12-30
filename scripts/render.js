// API 1: the caller resolves resources and passes only the selected data.
const RENDER_API = 1
function identifyClient(ua) {
  if (typeof ua !== 'string' || /[\x00-\x1f\x7f\u2028\u2029]/.test(ua)) throw new Error('invalid client')
  if (/quantumult(?:%20|\s)*x/i.test(ua)) return 'quanx'
  if (/\bsurge(?:mac|ios)?\b/i.test(ua)) return 'surge'
  if (/\bflclash\b/i.test(ua)) return 'flclash'
  if (/\b(?:mihomo|clash)\b/i.test(ua)) return 'mihomo'
  throw new Error('unsupported client')
}

async function render({client: target, profile: p, sources, overrides: user = {},
                       extensions = {}, codec, diagnostics = []}) {
  const repo = 'https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/'
  const root = repo + 'generated/'
  let stage = 'profile input'
  function check(ok) { if (!ok) throw new Error('invalid input') }
  function object(x) { return x && typeof x === 'object' && !Array.isArray(x) }
  function line(s) {
    check(typeof s === 'string' && s.trim() && !/[\x00-\x1f\x7f\u2028\u2029]/.test(s))
    return s
  }
  function label(s) {
    check(line(s) === s.trim() && !/[,="\\#;]|:\/\//.test(s))
    return s
  }
  try {
    check(object(user) && Array.isArray(sources) && object(extensions))
    check(Object.keys(user).every(k => ['revision','blocked','security','mitm','rewrite','info','general','features'].includes(k)))
    check(Object.keys(extensions).every(k => ['routes', 'policies', 'defaults'].includes(k)))
    check(['surge', 'quanx', 'mihomo', 'flclash'].includes(target))
    const surge = target === 'surge', qx = target === 'quanx', yaml = !surge && !qx
    stage = 'public profile'
    // Only a locally reviewed immutable revision can select public resources.
    check(/^[0-9a-f]{40}$/.test(line(user.revision)))
    const pinned = repo.replace('refs/heads/master', user.revision)
    const pin = value => value.split(repo).join(pinned)
    check(object(p))
    check(p.version === 1 && p.target === target && object(p.groups) && object(p.settings))
    const settings = p.settings
    check(object(settings.features) && object(settings.general) && object(settings.mitm))
    check(Array.isArray(settings.modules) && Array.isArray(settings.rewrite))
    const flags = {}
    for (const key of ['mitm', 'modules', 'rewrite']) {
      flags[key] = user.features?.[key] === undefined ? false : user.features[key]
      check(typeof flags[key] === 'boolean')
    }
    const general = {}
    for (const key of ['ipv6', 'mode', 'log-level']) general[key] = user.general?.[key] ?? settings.general[key]
    check(typeof general.ipv6 === 'boolean' && general.mode === 'rule')
    check(['silent', 'error', 'warning', 'info', 'debug'].includes(general['log-level']))

    stage = 'policy groups'
    const builtins = ['DIRECT', 'REJECT']
    const names = new Set([...builtins, 'GLOBAL'])
    function reserve(name) {
      check(!names.has(label(name)))
      names.add(name)
      return name
    }
    const defaults = extensions.defaults ?? {}
    check(object(defaults) && Object.keys(defaults).every(k => Object.prototype.hasOwnProperty.call(p.groups, k)))
    const entries = Object.entries(p.groups).map(([id, g]) => {
      if (!Object.prototype.hasOwnProperty.call(defaults, id)) return [id, g]
      const first = defaults[id]
      check(first !== 'plan_b' && g.members.includes(first))
      return [id, {...g, members: [first, ...g.members.filter(x => x !== first)]}]
    })
    const policies = new Set(builtins)
    for (const [id, group] of entries) {
      check(!['plan_a', 'plan_b', ...builtins].includes(id) && group.type === 'select')
      check(Array.isArray(group.members) && group.members.length)
      if (group.members.includes('plan_b')) check(id === 'proxy' && p.groups[id].members[0] !== 'plan_b' && !group.filter)
      if (id === 'nodes' || group.filter) check(group.members.length === 1 && group.members[0] === 'plan_a')
      policies.add(reserve(group.name))
    }
    const visited = new Set(), active = new Set()
    function visit(id) {
      if (visited.has(id) || builtins.includes(id) || ['plan_a', 'plan_b'].includes(id)) return
      check(Object.prototype.hasOwnProperty.call(p.groups, id) && !active.has(id))
      active.add(id)
      p.groups[id].members.forEach(visit)
      active.delete(id)
      visited.add(id)
    }
    for (const id of ['proxy', 'nodes', ...Object.keys(p.groups)]) visit(id)

    stage = 'public rules'
    function policy(value) {
      const name = line(value).trim().replace(/^"([^"]+)"$/, '$1')
      check(policies.has(name) || (qx && ['direct', 'reject'].includes(name)))
    }
    function resource(url) {
      const base = surge ? repo + 'surge/rule/' : root + target + '/rules/'
      check(line(url).startsWith(base) && /^[\w-]+\.list$/.test(url.slice(base.length)))
    }
    const providers = {}
    if (yaml) {
      check(object(p['rule-providers']))
      for (const [key, provider] of Object.entries(p['rule-providers'])) {
        const {type, behavior, format, url, path, interval} = provider
        check(/^[\w-]+$/.test(key) && key !== '__proto__' && type === 'http' && behavior === 'classical' && format === 'text')
        resource(url)
        check(path === `./rules/${key}.list` && url.endsWith(`/${key}.list`) && Number.isInteger(interval) && interval > 0)
        providers[key] = {type, behavior, format, url: pin(url), path: `./rules/${user.revision}/${key}.list`, interval}
      }
    }
    if (qx) {
      check(Array.isArray(p.filter_remote) && p.filter_remote.length)
      for (const remote of p.filter_remote) {
        const [url, ...args] = line(remote).split(/,\s*/)
        resource(url)
        check(args.length === 4 && /^tag=[\w-]+$/.test(args[0]) && url.endsWith('/' + args[0].slice(4) + '.list'))
        check(args[1].startsWith('force-policy=') && /^update-interval=[1-9]\d*$/.test(args[2]) && args[3] === 'enabled=true')
        policy(args[1].slice(13))
      }
    }
    check(Array.isArray(p.rules) && p.rules.length)
    let hasSet = false
    p.rules.forEach((rule, index) => {
      const [kind, arg, dest, option, ...extra] = line(rule).split(/,\s*/)
      check(!extra.length && line(arg))
      const type = kind.toUpperCase()
      const last = index === p.rules.length - 1
      if (last) {
        check(type === (yaml ? 'MATCH' : 'FINAL'))
        check(option === undefined && (dest === undefined || (surge && dest === 'dns-failed')))
      }
      else check(['RULE-SET', 'GEOIP', 'IP-CIDR', 'IP-CIDR6', 'DOMAIN', 'DOMAIN-SUFFIX'].includes(type))
      policy(last ? arg : dest)
      if (type === 'RULE-SET') {
        if (yaml) check(Object.prototype.hasOwnProperty.call(providers, arg))
        else if (arg !== 'LAN') resource(arg)
        hasSet = true
      }
      if (option !== undefined) check(option === 'no-resolve' || (surge && option === 'extended-matching'))
    })
    check(hasSet || qx)

    stage = 'private routes'
    const privateRules = []
    const external = extensions.policies ?? []
    check(Array.isArray(external) && (!qx || !external.length))
    for (const name of external) {
      check(/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(line(name)) && !['DIRECT','REJECT','GLOBAL','PASS'].includes(name.toUpperCase()))
      reserve(name)
    }
    const notes = []
    function domain(s) {
      check(line(s).length <= 253 && s.includes('.') && s.split('.').every(part =>
        /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(part)))
      return s.toLowerCase()
    }
    function appendRoutes(spec, policy) {
      check(object(spec) && Object.keys(spec).every(k => ['domains', 'ips'].includes(k)))
      const {domains = [], ips = []} = spec
      check(Array.isArray(domains) && Array.isArray(ips))
      check(['DIRECT', 'REJECT'].includes(policy) || external.includes(policy))
      const route = qx ? policy.toLowerCase() : policy
      for (const host of domains) {
        privateRules.push(`${qx ? 'HOST-SUFFIX' : 'DOMAIN-SUFFIX'},${domain(host)},${route}`)
      }
      for (const cidr of ips) {
        const [ip, bits, ...extra] = line(cidr).split('/')
        const v6 = ip.includes(':')
        check(!extra.length && /^\d+$/.test(bits) && +bits > 0 && +bits <= (v6 ? 128 : 32))
        if (v6) {
          const sides = ip.split('::')
          const chunks = sides.filter(Boolean).flatMap(s => s.split(':'))
          check(sides.length === 1 ? chunks.length === 8 : sides.length === 2 && chunks.length < 8)
          check(chunks.every(chunk => /^[a-f0-9]{1,4}$/i.test(chunk)))
        } else check(ip.split('.').length === 4 && ip.split('.').every(n => /^(0|[1-9]\d{0,2})$/.test(n) && +n <= 255))
        privateRules.push(`${v6 ? qx ? 'IP6-CIDR' : 'IP-CIDR6' : 'IP-CIDR'},${cidr},${route}${qx ? '' : ',no-resolve'}`)
      }
    }
    if (user.blocked !== undefined) appendRoutes(user.blocked, 'REJECT')
    check(Array.isArray(extensions.routes ?? []))
    for (const {policy, ...spec} of extensions.routes ?? []) appendRoutes(spec, policy)

    stage = 'subscriptions'
    const plans = sources
    check(plans.length <= 2 && plans[0]?.enabled === true)
    const nodes = [], groups = [], info = []
    const infoName = reserve(user.info?.group ?? '📊 节点信息')
    const infoText = user.info?.filter === undefined ? '到期|重置|获取|流量' : user.info.filter
    const infoPattern = infoText ? new RegExp(infoText) : null
    const pools = []
    function addGroup(name, proxies) {
      groups.push({name, type: 'select', proxies: proxies.length ? proxies : ['REJECT']})
    }
    function warn(note) {
      diagnostics.push(note)
    }
    async function produce(node) {
      if (typeof codec.produce === 'function') {
        const result = line((await codec.produce([node], surge ? 'Surge' : 'QX')).trim())
        if (user.security?.allow_insecure_tls !== true) {
          check(!/(?:^|,)\s*(?:skip-cert-verify\s*=\s*(?:true|1)|tls-verification\s*=\s*(?:false|0))\s*(?:,|$)/i.test(result))
        }
        if (surge) check(result.split('=')[0].trim() === node.name)
        else {
          // Split only on commas outside quoted values (e.g. passwords).
          const fields = result.match(/(?:"(?:\\.|[^"\\])*"|[^",])+/g) || []
          check(fields.join(',') === result)
          const tags = fields.slice(1).map(s => s.trim()).filter(s => /^tag\s*=/.test(s))
          check(tags.length === 1)
          const tag = tags[0].slice(tags[0].indexOf('=') + 1).trim()
          check(tag === node.name || tag === `"${node.name}"`)
        }
        return result
      }
      // Minimal fallback for installations without a native producer. Never drop transport options.
      check(['ss','trojan'].includes(node.type) && !node.plugin && (!node.network || node.network === 'tcp'))
      const supported = ['name', 'type', 'server', 'port', 'cipher', 'password', 'udp', 'network',
        ...(node.type === 'trojan' ? ['sni', 'skip-cert-verify'] : [])]
      check(Object.keys(node).every(k => supported.includes(k)))
      check(!/[,;#"\\]/.test(node.password) && (!node.cipher || /^[\w-]+$/.test(node.cipher)))
      const host = node.server.includes(':') ? `[${node.server}]` : node.server
      const ss = node.type === 'ss'
      const params = surge ? [`${node.name} = ${node.type}`, host, node.port] : [`${ss ? 'shadowsocks' : 'trojan'}=${host}:${node.port}`]
      if (ss) params.push(`${surge ? 'encrypt-method' : 'method'}=${node.cipher}`)
      params.push('password=' + node.password)
      if (!ss) {
        if (qx) params.push('over-tls=true')
        if (node.sni) params.push(`${surge ? 'sni' : 'tls-host'}=${domain(node.sni)}`)
        if (node['skip-cert-verify']) params.push(surge ? 'skip-cert-verify=true' : 'tls-verification=false')
      }
      if (node.udp) params.push('udp-relay=true')
      if (qx) params.push('tag=' + node.name)
      return params.join(', ')
    }
    // Drop producer metadata and client control options, retaining only connection fields.
    const scalarKeys = ('server port password cipher uuid alterId username tls udp sni servername network flow ' +
      'skip-cert-verify client-fingerprint fingerprint tfo packet-encoding encryption plugin obfs obfs-password up down ports ' +
      'congestion-controller udp-relay-mode reduce-rtt heartbeat heartbeat-interval request-timeout max-open-streams ' +
      'ip-version hop-interval disable-sni fast-open mptcp udp-over-tcp udp-over-tcp-version').split(' ')
    const scalar = new Set([...scalarKeys, 'protocol', 'protocol-param', 'obfs-param', 'auth-str', 'psk', 'version'])
    const booleans = new Set(('tls udp skip-cert-verify tfo reduce-rtt disable-sni fast-open mptcp mux ' +
      'v2ray-http-upgrade v2ray-http-upgrade-fast-open enabled padding enable udp-over-tcp').split(' '))
    const protocols = new Set(['ss','ssr','vmess','vless','trojan','hysteria','hysteria2','tuic','socks5','http','snell','anytls'])
    const nestedKeys = {
      'ws-opts': ['path', 'host', 'tls', 'mux', 'max-early-data', 'early-data-header-name',
        'v2ray-http-upgrade', 'v2ray-http-upgrade-fast-open', 'method'],
      'grpc-opts': ['grpc-service-name'],
      'reality-opts': ['public-key', 'short-id', 'servername'],
      'plugin-opts': ['host', 'password', 'version', 'tls', 'mode', 'mux', 'path'],
      'obfs-opts': ['mode', 'host', 'password', 'version', 'username'],
      'smux': ['enabled', 'protocol', 'max-connections', 'min-streams', 'padding'],
      'ech-opts': ['enable', 'servername', 'config', 'tolerance']
    }
    const metadata = new Set(['name', 'type', '_subName', '_collectionName', '_id', 'id',
      'subName', 'subDisplayName', 'collectionName', 'collectionDisplayName'])
    const forbidden = new Set(['dialer-proxy', 'underlying-proxy', 'client-key', 'client-cert',
      'auth-key', 'ca-p12', 'ca-passphrase'])
    const skipReasons = new Set()
    function unsupported() {
      skipReasons.add('unsupported field')
      check(false)
    }
    function cleanNode(raw, name) {
      check(object(raw))
      check(protocols.has(raw.type))
      if (raw['skip-cert-verify'] === true && user.security?.allow_insecure_tls !== true) {
        skipReasons.add('TLS verification required')
        check(false)
      }
      check(/^[a-z0-9._:-]+$/i.test(line(raw.server)) && Number.isInteger(raw.port) && raw.port > 0 && raw.port <= 65535)
      if (raw.network) check(['tcp', 'ws', 'grpc'].includes(raw.network))
      const node = {name, type: raw.type}
      for (const [key, v] of Object.entries(raw)) {
        if (key.startsWith('_') || metadata.has(key)) continue
        check(!forbidden.has(key))
        if (scalar.has(key)) {
          if (booleans.has(key)) check(typeof v === 'boolean')
          check(typeof v === 'string' || typeof v === 'boolean' || Number.isFinite(v))
          if (typeof v === 'string' && v) line(v)
          node[key] = v
        } else if (key === 'alpn') {
          check(Array.isArray(v) && v.length)
          node.alpn = v.map(line)
        } else if (Object.prototype.hasOwnProperty.call(nestedKeys, key)) {
          check(object(v))
          const options = {}
          const allowed = nestedKeys[key]
          for (const [k, value] of Object.entries(v)) {
            if (allowed.includes(k)) {
              if (booleans.has(k)) check(typeof value === 'boolean')
              check(typeof value === 'string' || typeof value === 'boolean' || Number.isFinite(value))
              if (key === 'reality-opts' && k === 'short-id') check(typeof value === 'string')
              options[k] = typeof value === 'string' && !(key === 'reality-opts' && k === 'short-id' && value === '')
                ? line(value) : value
            } else if (k === 'alpn' && key === 'obfs-opts') {
              check(Array.isArray(value) && value.length)
              options.alpn = value.map(line)
            } else if (k === 'headers' && key === 'ws-opts') {
              check(object(value) && Object.keys(value).every(h => /^[\w-]+$/.test(h)))
              options.headers = {}
              for (const [h, hv] of Object.entries(value)) options.headers[h] = line(hv)
            } else {
              unsupported()
            }
          }
          if (key === 'reality-opts') line(options['public-key'])
          node[key] = options
        } else {
          unsupported()
        }
      }
      if (['ss','ssr','trojan','hysteria2','anytls'].includes(node.type)) line(node.password)
      if (['ss','ssr'].includes(node.type)) line(node.cipher)
      if (['vmess','vless','tuic'].includes(node.type)) line(node.uuid)
      return node
    }
    async function loadPlan(plan, index) {
      let skipped = 0
      skipReasons.clear()
      const pending = [], notices = []
      const group = reserve(plan.group), prefix = label(plan.prefix)
      const raw = await plan.nodes
      check(Array.isArray(raw))
      const pool = []
      for (const proxy of raw) {
        let original, name, node
        try {
          check(object(proxy))
          original = label(proxy.name)
          const base = original.startsWith(prefix) ? original : `${prefix} ${original}`
          name = base
          for (let n = 2; names.has(name); n++) name = `${base} (${n})`
          node = cleanNode(proxy, name)
          if (!yaml) node.rendered = await produce(node)
        } catch (_) {
          skipped++
          skipReasons.add(protocols.has(proxy?.type) ? proxy.type : 'unknown')
          continue
        }
        node.name = reserve(name)
        pending.push(node)
        const notice = infoPattern ? infoPattern.test(original) : false
        if (notice) notices.push(name)
        else pool.push(name)
      }
      if (skipped) warn(`Plan ${index ? 'B' : 'A'}: Skipped ${skipped} incompatible node(s): ${[...skipReasons].join(', ')}.`)
      if (!pool.length) {
        warn('An enabled subscription has no usable nodes.')
        check(false)
      }
      return {pending, notices, group, pool}
    }
    function commitPlan({pending, notices, group, pool}) {
      for (const node of pending) nodes.push(node)
      for (const name of notices) info.push(name)
      addGroup(group, pool)
      pools.push(pool)
    }
    commitPlan(await loadPlan(plans[0], 0))
    if (plans[1]?.enabled === true) {
      let timer
      try {
        check(typeof setTimeout === 'function' && typeof clearTimeout === 'function')
        const deadline = new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error('backup timeout')), 5000)
        })
        commitPlan(await Promise.race([loadPlan(plans[1], 1), deadline]))
      }
      catch (_) { warn('Plan B unavailable; using Plan A only.') }
      finally { if (timer !== undefined) clearTimeout(timer) }
    }
    if (info.length) addGroup(infoName, info)
    for (const [id, template] of entries) {
      const members = []
      const filter = template.filter ? new RegExp(template.filter) : null
      for (const ref of template.members) {
        if (ref === 'plan_b') {
          if (pools[1]) members.push(plans[1].group)
        } else if (ref === 'plan_a') {
          if (id === 'proxy') members.push(plans[0].group)
          else members.push(...pools[0].filter(name => !filter || filter.test(name)))
        } else members.push(builtins.includes(ref) ? ref : p.groups[ref].name)
      }
      addGroup(template.name, members)
    }

    stage = 'client rendering'
    const rules = [...privateRules, ...p.rules.map(pin)]
    if (yaml) {
      const output = codec.dump({...general, proxies: nodes, 'proxy-groups': groups, 'rule-providers': providers, rules})
      check(typeof output === 'string' && output.trim())
      for (const note of notes) warn(note)
      return output
    }
    const sections = []
    function section(name, lines) { sections.push(`[${name}]\n${lines.join('\n')}`) }
    if (surge) {
      // Do not inherit remote DNS, listener, bypass or sharing preferences.
      section('General', ['dns-server = system', 'ipv6 = ' + general.ipv6,
        'http-listen = 127.0.0.1:8888', 'socks5-listen = 127.0.0.1:8889',
        'allow-wifi-access = false', 'allow-hotspot-access = false',
        'skip-proxy = localhost', 'exclude-simple-hostnames = false',
        'udp-policy-not-supported-behaviour = REJECT'])
    }
    section(surge ? 'Proxy' : 'server_local', nodes.map(node => node.rendered))
    section(surge ? 'Proxy Group' : 'policy', groups.map(({name, proxies}) => {
      const options = proxies.map(s => builtins.includes(s) ? qx ? s.toLowerCase() : s : surge ? `"${s}"` : s)
      return (surge ? `${name} = select, ` : `static=${name}, `) + options.join(', ')
    }))
    section(surge ? 'Rule' : 'filter_local', rules)
    if (qx) section('filter_remote', p.filter_remote.map(pin))
    if (flags.modules) notes.push('Modules require local review and manual installation.')
    const excluded = new Set([...settings.mitm.exclude, ...(user.mitm?.exclude ?? [])].map(domain))
    const approved = new Set((user.mitm?.hostnames ?? []).map(domain))
    const allowed = settings.mitm.hostnames.map(domain).filter(host => approved.has(host) && !excluded.has(host))
    if (flags.mitm && allowed.length) {
      const hosts = surge ? [...Array.from(excluded, h => '-' + h), ...allowed] : allowed
      section(surge ? 'MITM' : 'mitm', ['hostname = ' + hosts.join(', ')])
    }
    const rewrites = []
    if (flags.rewrite) for (const r of settings.rewrite) {
      if (r.enabled !== true) continue
      // IDs alone cannot authorize a changed pattern or redirect destination.
      if (!(user.rewrite ?? []).some(local => ['id', 'pattern', 'action', 'target', 'requires_mitm']
        .every(key => local[key] === r[key]))) continue
      if (r.requires_mitm && (!flags.mitm || !allowed.length)) {
        notes.push('Skipped HTTPS rewrite: MITM disabled or no allowed hosts.')
        continue
      }
      check(!/\s/.test(line(r.pattern)) && r.pattern.startsWith('^'))
      const reject = r.action === 'reject'
      if (!reject) check(['302','307'].includes(r.action) && /^https?:\/\/\S+$/.test(line(r.target)))
      rewrites.push(surge ? `${r.pattern} ${reject ? '- reject' : r.target + ' ' + r.action}` :
        `${r.pattern} url ${reject ? 'reject' : r.action + ' ' + r.target}`)
    }
    if (rewrites.length) section(surge ? 'URL Rewrite' : 'rewrite_local', rewrites)
    for (const note of notes) warn(note)
    return sections.join('\n\n') + '\n'
  } catch (_) {
    // Upstream exceptions may contain tokens, raw subscriptions or request paths.
    throw new Error('Subscription generation failed: ' + stage)
  }
}

if (typeof module !== 'undefined' && module.exports) module.exports = {RENDER_API, identifyClient, render}
