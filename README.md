# Conf

面向 Surge、Clash 和 Quantumult X 的网络分流配置仓库，按服务、地区和使用场景组织规则集引用与自定义规则。目前以 Surge 为主，Clash 提供自定义规则片段，Quantumult X 暂未提供配置。

## Surge

采用 **Inline Rule Sets（内联规则集）** 与分离配置段组织规则，无需生成步骤。

- [head.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/head.conf>)：`[General]` 通用设置，包括 DNS、兼容性、监听与连接测试。
- [group.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/group.conf>)：带 emoji 的策略组、国家节点筛选与服务选择。
- [rule.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule.conf>)：加载具名规则集，在 `[Rule]` 中统一管理策略和匹配顺序。
- [rule](<https://github.com/HeavyLuna/Conf/tree/master/surge/rule/>)：18 个分类文件，维护不带策略的规则与远程订阅引用。

**版本要求：Surge iOS 5.22.0+ / Mac 6.9.0+**，使用内联规则集嵌套与具名配置段导入功能。

### 规则分类

| 分类 | 说明 |
| --- | --- |
| [Global](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Global.list>) | 海外网站、通用代理集合与自定义规则 |
| [Mainland](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Mainland.list>) | 大陆网站、IP 集合与自定义直连规则 |
| [GlobalMedia](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/GlobalMedia.list>) | 国际视频、音乐与媒体集合 |
| [MainlandMedia](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/MainlandMedia.list>) | 大陆视频、直播、音乐与 IPTV |
| [Media](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Media.list>) | 其他媒体服务 |
| [Global TV](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/GlobalTV.list>) | 全球电视与流媒体 |
| [Asian TV](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/AsianTV.list>) | 亚洲地区电视与流媒体 |
| [Game](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Game.list>) | 游戏与下载服务 |
| [Apple](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Apple.list>) · [Microsoft](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Microsoft.list>) · [Google](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Google.list>) | 对应生态服务 |
| [Telegram](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Telegram.list>) | Telegram 及地区规则集 |
| [AI Suite](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/AISuite.list>) | AI 服务集合 |
| [Reject](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Reject.list>) | 广告、隐私保护与反劫持 |
| [Other](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/Other.list>) | 开发、学术、网络与云计算等服务 |
| [US](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/US.list>) · [HK](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/HK.list>) · [SG](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/SG.list>) | 地区自定义规则 |

仓库文件名不含空格，具名规则集和策略名仍使用 `Global TV`、`Asian TV`、`AI Suite`。

### 配置方式

这是一套配置组件，包含规则与策略组，**不包含真实节点或订阅地址，不是开箱即用的完整配置**。在自己的主配置中定义 `Plan A`、`Plan B` 两个订阅源组，再通过本仓库 master 分支的完整 URL 导入组件，无需保留本地目录结构：

```ini
[General]
#!include https://ghproxy.com/https://raw.githubusercontent.com/HeavyLuna/Conf/master/surge/head.conf

# 此处配置自己的 [Proxy] 节点（如有）

[Proxy Group]
# 在此定义带真实订阅的 Plan A 与 Plan B 两个源组
#!include https://ghproxy.com/https://raw.githubusercontent.com/HeavyLuna/Conf/master/surge/group.conf

[Ruleset *]
#!include https://ghproxy.com/https://raw.githubusercontent.com/HeavyLuna/Conf/master/surge/rule.conf

[Rule]
#!include https://ghproxy.com/https://raw.githubusercontent.com/HeavyLuna/Conf/master/surge/rule.conf
```

两个导入各有用途：`[Ruleset *]` 导入具名规则集定义，`[Rule]` 导入带策略的匹配规则。**不能只导入 `[Rule]`**，也不要再重复声明已导入的同名规则集。

[group.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/group.conf>) 与主规则的策略名已对应，全部自定义策略组带 emoji。`🌐 All select` 汇集 `Plan A`、`Plan B` 的节点；`🇭🇰 HK`、`🇺🇸 US`、`🇸🇬 SG`、`🇯🇵 Jp` 保留原有国家筛选，其中 SG 匹配“新加坡”或“狮城”。订阅节点名称需要包含对应中文地区关键词；没有匹配节点时应先检查订阅和筛选条件。

策略组与 18 个既有分类对应，加上总选择器、日本地区组和代理总入口，共 21 组。`🚀 Proxy` 的成员依次为 `Plan A`、`Plan B`、`🌐 All select`，初始默认选择 Plan A；它是手动选择组，不是自动故障切换组。代理类分组（包括 `🧩 Other`、`🌏 Global`、`🤖 AI Suite`）默认选择 `🚀 Proxy`，统一切换代理源。

`🇨🇳 Mainland`、`🇨🇳 MainlandMedia` 和 `🍎 Apple` 保持默认直连，`🛡️ Reject` 保持默认拒绝。国家组仍直接筛选订阅节点，不经 Proxy 总入口。内置策略使用规范的 `DIRECT`、`REJECT`。已有配置可能保留界面中的历史选择，更新后需确认当前选项。

规则分类决定策略组的边界：YouTube 保留在 Media，YouTubeMusic 与 Google FCM 保留在 Google，Steam 保留在 Game，HTTPDNS 拦截保留在 Reject，不另拆服务组。国家组既可用于地区规则，也可在 TV、AI Suite 等服务组中选择。日本组作为节点选择保留，不额外增加日本域名分类。

US 与 SG 当前匹配目标相同。默认启用 US；改用 SG 时，在 [rule.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule.conf>) 中停用 US 行、启用 SG 行。`🇸🇬 SG` 策略组始终保留，不受此开关影响。

### 规则结构与维护

分类文件定义无策略的内联规则集，例如 [AI Suite](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule/AISuite.list>)：

```ini
[Ruleset AI Suite]
RULE-SET,https://testingcf.jsdelivr.net/gh/dler-io/Rules@main/Surge/Surge%203/Provider/AI%20Suite.list
```

[rule.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/rule.conf>) 通过同名配置段引用分类文件，并在主规则段绑定策略：

```ini
[Ruleset AI Suite]
#!include https://ghproxy.com/https://raw.githubusercontent.com/HeavyLuna/Conf/master/surge/rule/AISuite.list

[Rule]
RULE-SET,AI Suite,"🤖 AI Suite",extended-matching
```

这是**具名内联规则集嵌套远程规则集**，不是普通外部 `.list` 文件互相嵌套。分类文件虽然使用 `.list` 扩展名，实际包含配置段，应通过 `#!include` 加载。参数 `extended-matching` 统一放在外层带策略的规则上。

维护时直接修改分类文件，调整策略或优先级则修改主规则段；提交并推送到 master 后，在 Surge 中更新远程配置。远程导入的配置段通常为只读，尚未推送的本地修改不会通过这些 URL 生效。参考官方[规则集](https://manual.nssurge.com/rules/ruleset.html)与[分离配置段](https://manual.nssurge.com/profile/format.html)文档。

### 优先级与去重

主规则按以下顺序匹配：LAN 与自定义直连 → 拦截 → AI Suite → 地区与自定义代理 → 专用服务 → 媒体集合 → 国内/海外通用集合 → GeoIP 国内分组 → Other 兜底。

```ini
RULE-SET,LAN,DIRECT
# 中间为各分类匹配规则
GEOIP,CN,"🇨🇳 Mainland"
FINAL,"🧩 Other",dns-failed
```

LAN 在前，GEOIP 与 FINAL 在最后，各保留一条。LAN 不加 `no-resolve`，匹配时可能触发 DNS 查询。`🧩 Other` 默认选择 `🚀 Proxy`，因此未匹配流量默认代理，并可独立调整兜底策略。

`dns-failed` 是 FINAL 的选项，不是与 DIRECT、Proxy 并列的出口。它允许在求值 IP 规则遇到 DNS 失败时使用 FINAL 策略，由代理尝试远端解析；不保证所有解析失败都能恢复。这里采用 **Other → Proxy + dns-failed**：比直连更适合海外兜底，比直接绑定 Proxy 多一层独立控制。若将 Other 切成 DIRECT，DNS 失败时直连通常仍不能工作。参见官方 [FINAL 文档](https://manual.nssurge.com/rules/final.html)。

为保留不同策略和匹配位置，以下辅助集合与对应分类存放在同一个文件中，不新增分类文件：

- `Mainland Custom`：自定义直连规则，先于拦截与通用集合匹配。
- `Global Custom`：自定义代理规则，先于通用服务集合匹配。
- `Other Direct`：基础设施直连规则，与 Other 的代理规则分开绑定策略。

同一远程 URL 只在一个集合中维护，归属沿用有效匹配优先级；不同远程规则集内部仍可能有域名或 IP 重叠。宽泛媒体集合位于专用服务之后，避免抢先匹配。

### 通用设置

[head.conf](<https://github.com/HeavyLuna/Conf/blob/master/surge/head.conf>) 采用兼容性与安全性兼顾的默认值：

- 公共 DNS 与系统 DNS 引导，启用腾讯、阿里 DoH。普通 DNS 仍可用于连通性测试与 DoH 域名引导，并非全程无明文 DNS。
- macOS 代理仅监听本机 `127.0.0.1:6152/6153`；iOS 关闭 Wi-Fi 和热点共享；远程控制默认关闭。
- 不支持 UDP 的策略选择拒绝，不静默回落直连；游戏和语音等应用应使用支持 UDP 的节点。
- 默认关闭 IPv6 域名解析支持，不代表阻断所有 IPv6 流量。`skip-proxy`、`always-real-ip` 是接管与兼容性设置，不等于强制直连。

局域网共享与控制接口需显式开启并做好认证和访问限制。参数依据官方 [General 文档](https://manual.nssurge.com/profile/general.html)和[加密 DNS 文档](https://manual.nssurge.com/dns/encrypted-dns.html)。

## Clash 与 Quantumult X

Clash 的 [custom.list](<https://github.com/HeavyLuna/Conf/blob/master/clash/custom.list>) 是带策略名的 YAML 规则列表片段，放在 Clash 配置的 `rules:` 下使用，不是完整配置或 rule-provider 文件。

`quantumltX/` 为预留空目录；Git 不跟踪空目录。

## 检查工具

[离线检查工具](<https://github.com/HeavyLuna/Conf/blob/master/tools/test_rules.py>) 只读检查本地配置段引用、规则集结构、重复地址、匹配顺序及 Header 默认值，不生成配置、不下载规则，也不依赖代理节点：

```sh
python3 -B tools/test_rules.py
```

检查通过不等于 Surge 引擎验证通过；完整配置仍需在对应版本 Surge 中加载，确认节点、策略组与远程订阅可用。

## 规则来源

- [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)：主要规则来源，使用 master 分支和 GHProxy 地址。
- [dler-io/Rules](https://github.com/dler-io/Rules)：分类结构参考及 AI Suite 来源；AI Suite 使用 jsDelivr 地址。

本仓库不托管远程规则正文。远程内容随上游更新，代理与 CDN 的可用性取决于第三方服务。
