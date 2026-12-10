# Conf

面向 Surge、Clash 和 Quantumult X 的网络分流配置仓库，按服务、地区和使用场景组织规则集引用与自定义规则。目前以 Surge 为主，Clash 提供自定义规则片段，Quantumult X 暂未提供配置。

## Surge

完整版使用具名内联规则集，每类引用一个预先合并的普通 `.list`。需 Surge Mac 6.9.0+ 或 iOS 5.22.0+。

- [head.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/head.conf>)：`[General]` 通用设置，包括 DNS、兼容性、监听与连接测试。
- [group.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/group.conf>)：策略组、代理入口、国家节点筛选与服务选择。
- [rule.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule.conf>)：完整版的 `[Rule]` 入口，统一指定规则集、策略和匹配顺序。
- [rule](<https://github.com/HeavyLuna/Conf/tree/refs/heads/master/surge/rule/>)：合并后的普通 `.list`，供 Surge 直接下载。

### 规则分类

| 分类 | 说明 |
| --- | --- |
| [Global](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Global.list>) | 海外网站、通用代理集合与自定义规则 |
| [Mainland](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Mainland.list>) | 大陆网站、IP 集合与自定义直连规则 |
| [Global Media](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/GlobalMedia.list>) | 国际与亚洲电视、视频、音乐与媒体集合 |
| [Mainland Media](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/MainlandMedia.list>) | 大陆视频、直播、音乐与 IPTV |
| [Game](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Game.list>) | 游戏与下载服务 |
| [Apple](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Apple.list>) · [Microsoft](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Microsoft.list>) · [Google](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Google.list>) | 对应生态服务 |
| [Telegram](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Telegram.list>) | Telegram 及地区规则集 |
| AI Suite | AI 服务集合 |
| [Reject](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Reject.list>) | 广告、隐私保护与反劫持 |
| [Other](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/Other.list>) | 开发、学术、网络与云计算等服务 |
| [US](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/US.list>) · [HK](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/HK.list>) · [SG](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule/SG.list>) | 地区自定义规则 |

仓库文件名不含空格，具名规则集和策略名可包含空格，如 `Mainland Media`、`AI Suite`。

### 配置方式

远程配置组件首行各自带有 `#!MANAGED-CONFIG 自身URL interval=86400`，用于刷新 `#!include` 的缓存，约每天检查更新；主配置仍可保留在本地。Mac 可通过配置子菜单的 **Update Linked Profiles Now** 手动更新。普通 `.list` 和模块不使用这个配置更新声明。

这是一套配置组件，包含规则与策略组，**不包含真实节点或订阅地址，不是开箱即用的完整配置**。在自己的主配置中定义 `🛰️ Plan A`、`🛰️ Plan B` 两个订阅源组，再通过本仓库 master 分支的完整 URL 导入组件，无需保留本地目录结构：

```ini
[General]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/head.conf

# 可选：Host 例外模板默认全部注释，按实际需要启用条目；不需要时可省略整段。
[Host]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/host.conf

# 此处配置自己的 [Proxy] 节点（如有）

[Proxy Group]
# 在此定义带真实订阅的 🛰️ Plan A 与 🛰️ Plan B 两个源组
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/group.conf

[Ruleset *]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule.conf

[Rule]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule.conf
```

完整版需要同时导入 `[Ruleset *]` 和 `[Rule]`，两段使用同一个固定 URL。使用 Lite 时不要导入 `[Ruleset *]`。

[group.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/group.conf>) 与主规则的策略名已对应，仅 `🚀 Proxy`、`🌏 Global`、`🇨🇳 Mainland`、`🌐 Nodes`、订阅源组和国家组保留 emoji。`🌐 Nodes` 汇集 `🛰️ Plan A`、`🛰️ Plan B` 的节点；`🇭🇰 HK`、`🇺🇸 US`、`🇸🇬 SG`、`🇯🇵 JP` 保留原有国家筛选，其中 SG 匹配“新加坡”或“狮城”。订阅节点名称需要包含对应中文地区关键词；没有匹配节点时应先检查订阅和筛选条件。

策略组与 15 个分类对应，加上总选择器、日本地区组和代理总入口，共 18 组。`🚀 Proxy` 的成员依次为 `🛰️ Plan A`、`🛰️ Plan B`、`🌐 Nodes`，初始默认选择 🛰️ Plan A；它是手动选择组，不是自动故障切换组。业务组已有选项统一按 `DIRECT`、`🚀 Proxy`、`🌐 Nodes`、国家组、`REJECT` 排序，不额外添加选项。

业务组首项现为 `DIRECT`，包括 `Reject`；新建配置时请手动将 `Reject` 选为 `REJECT`，将需要代理的业务组切到代理选项。地区组不经 Proxy 总入口。内置策略使用规范的 `DIRECT`、`REJECT`。已有配置可能保留界面中的历史选择，更新后需确认当前选项。

媒体只分两组，分别直接引用 blackmatrix7 的聚合规则集，不再手工汇总各服务：`Mainland Media` 只引用 `ChinaMedia/ChinaMedia.list`，收录大陆影音（如哔哩哔哩、央视、网易云音乐、IPTV），保持直连并在 `Global Media` 之前匹配；`Global Media` 只引用 `GlobalMedia/GlobalMedia.list`，收录国际与亚洲媒体集合（如 Netflix、BBC、Disney+、Abema、巴哈姆特、YouTube、Spotify），在大陆通用集合之前匹配。

`Global Media` 和 `AI Suite` 提供 HK、US、SG、JP 地区组选项；`Mainland Media` 与其他业务组不堆叠国家组选项。业务组和 Proxy 可切到 `🌐 Nodes`，它汇集两路订阅，不代表自动选最快节点。HK、US、SG、JP 地区组只提供按地区筛选的订阅节点，不加入 `🌐 Nodes` 或其他跨地区选项。

`DIRECT`、`REJECT` 是无需声明的内置策略。主配置中的 `Direct = direct`、`Reject = reject` 别名可删除，但原来引用这些别名的位置应改为大写内置名称；`direct`、`reject` 是别名声明右侧的类型关键字，不建议混作策略引用。`Reject` 现在是可切换的拦截策略组，`REJECT` 才是立即拒绝的内置策略，两者用途不同；请移除同名的旧 `Reject = reject` 别名，避免与策略组重名。参见官方[内置策略](https://manual.nssurge.com/policies/built-in.html)。

US 与 SG 当前匹配目标相同。默认启用 US；改用 SG 时，在 [来源清单](<tools/surge/sources.conf>) 的 `[Rule]` 中停用 US 行、启用 SG 行，再重新生成。`🇸🇬 SG` 策略组始终保留，不受此开关影响。

### 精简版

[rule_lite.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/rule_lite.conf>) 同时提供策略组和规则，只引用 11 个上游规则集，不使用内联嵌套。保留本地的 `🛰️ Plan A`、`🛰️ Plan B`，把原来的分组及规则导入替换为：

```ini
[Proxy Group]
# 此处保留本地 🛰️ Plan A、🛰️ Plan B 的定义
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule_lite.conf

[Rule]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule_lite.conf
```

不要同时导入完整版的策略组或规则。精简版不单独按 US、HK、SG 分类匹配；国家组仍可手动选择。

### 初始化与维护

```sh
./init.sh --init    # 缺少副本时完整克隆；已有副本时离线生成
./init.sh --update --platform surge  # 只更新 Surge
./init.sh --check --platform surge   # 只检查，不拉取、不生成
```

[初始化和更新脚本](<init.sh>) 需要 Git 和 Python 3.9+。上游副本分别存放在 `.ios_rule_script/` 和 `.dler_rules/`，不提交到 Conf。不带参数等同于 `--init`。脚本不修改个人配置，也不推送。`--platform` 默认 `all`，只执行已实现的平台；当前只有 Surge，Clash 与 Quantumult X 尚未接入。

[来源清单](<tools/surge/sources.conf>) 是人工维护入口，记录分类来源、自定义规则和策略顺序；不是给客户端导入的配置。[Surge 生成器](<tools/surge/sync.py>) 从两个本地副本提取规则，将分类生成到 `surge/rule/`，并更新 [rule.conf](<surge/rule.conf>)。包括 [AISuite.list](<surge/rule/AISuite.list>) 在内，目录内都只保留普通规则正文，没有内联配置段或下一级引用。默认启用 17 个合并后的规则集。

blackmatrix7 附有 [GPL-2.0 许可](<LICENSE.blackmatrix7>) 与[转载声明](https://github.com/blackmatrix7/ios_rule_script#特别声明)；dler-io/Rules 的本地副本未见许可证。确认两个来源的公开再分发条件后，再推送规则正文。

### 优先级与去重

主规则按以下顺序匹配：LAN 与自定义直连 → 拦截 → AI Suite → 地区与自定义代理 → 专用服务 → 媒体集合 → 国内/海外通用集合 → GeoIP 国内分组 → Other 兜底。

```ini
RULE-SET,LAN,DIRECT
# 中间为各分类匹配规则
GEOIP,CN,"🇨🇳 Mainland"
FINAL,"Other",dns-failed
```

LAN 在前，GEOIP 与 FINAL 在最后，各保留一条。LAN 不加 `no-resolve`，匹配时可能触发 DNS 查询。`Other` 首项为 `DIRECT`；如果希望未匹配流量走代理，需要在界面将它选为 `🚀 Proxy`。

`dns-failed` 是 FINAL 的选项，不是与 DIRECT、Proxy 并列的出口。它允许在求值 IP 规则遇到 DNS 失败时使用 FINAL 策略，由代理尝试远端解析；不保证所有解析失败都能恢复。这里采用 **Other → Proxy + dns-failed**：比直连更适合海外兜底，比直接绑定 Proxy 多一层独立控制。若将 Other 切成 DIRECT，DNS 失败时直连通常仍不能工作。参见官方 [FINAL 文档](https://manual.nssurge.com/rules/final.html)。

以下辅助集合分别生成独立规则集，以保留不同策略和匹配位置：

- `Mainland Custom`：自定义直连规则，先于拦截与通用集合匹配。
- `Global Custom`：自定义代理规则，先于通用服务集合匹配。
- `Other Direct`：基础设施直连规则，与 Other 的代理规则分开绑定策略。

同一远程 URL 只在一个集合中维护。生成时会从 Other 中移除与更早匹配分类完全相同的规则行；与后续分类重复的规则仍保留，避免改变 Other 的优先级。不同规则类型、不同选项及域名后缀覆盖不作为完全重复处理。宽泛媒体集合位于专用服务之后，避免抢先匹配。

### 去广告模块

基础域名拦截仍由 Reject 负责；额外的 URL 去广告放在 [AdBlock.sgmodule](<surge/modules/AdBlock.sgmodule>)。它同步自本地 blackmatrix7 的 Advertising，保留作者声明、740 条 URL 拦截、MITM 主机范围及必要的 HTTP 引擎设置。没有合并 AllInOne、AdvertisingLite 或 dler 的重复域名拦截模块。

初始化、更新与检查命令同时处理规则和模块，不会自动安装或启用模块。推送后，在 Surge **模块管理**中通过以下固定 URL 安装（不要使用 `#!include`）：

```text
https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/modules/AdBlock.sgmodule
```

HTTPS 路径拦截需要本地安装并信任 MITM 证书、开启相应功能；证书和私钥不可上传。模块的 `%APPEND%` 会追加解密域名，范围较广，不代表无风险或适配所有应用。先单独开启这一个模块，检查登录、支付、视频播放；异常时关闭模块即可回退，Reject 仍保留。浏览器可配合浏览器内容拦截器，不能保证 Surge 清除所有 YouTube 广告。

[模块清单](<tools/surge/modules.json>) 的 `enabled` 只控制是否生成仓库文件，不控制 Surge 中的启停。[同步器](<tools/surge/modules.py>) 从两个本地上游读取模块，不下载任意脚本。当前只允许无脚本的拦截模块；应用专用的 Script/Map Local 模块必须先审查依赖、适用平台与误拦截，再扩展支持，不能直接加入就绕过检查。未指定应用前不预装 iOS 专用模块。禁用已有清单项后，需要明确移除对应旧产物，否则检查会报告残留。

### 通用设置

[head.conf](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/surge/head.conf>) 采用兼容性与安全性兼顾的默认值：

- 公共 DNS 与系统 DNS 引导，启用腾讯、阿里 DoH。普通 DNS 仍可用于连通性测试与 DoH 域名引导，并非全程无明文 DNS。
- 监听端口、共享开关与控制接口可在配置头中调整。`0.0.0.0` 会监听所有 IPv4 接口；不需要局域网访问时建议使用 `127.0.0.1`，并为控制接口配置强密钥。iOS 的共享开关不能代替 macOS 监听地址限制。
- 不支持 UDP 的策略选择拒绝，不静默回落直连；游戏和语音等应用应使用支持 UDP 的节点。
- 默认关闭 IPv6 域名解析支持，不代表阻断所有 IPv6 流量。`skip-proxy`、`always-real-ip` 是接管与兼容性设置，不等于强制直连。

局域网共享与控制接口需显式开启并做好认证和访问限制。参数依据官方 [General 文档](https://manual.nssurge.com/profile/general.html)和[加密 DNS 文档](https://manual.nssurge.com/dns/encrypted-dns.html)。

## Clash 与 Quantumult X

Clash 的 [custom.list](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/clash/custom.list>) 是带策略名的 YAML 规则列表片段，放在 Clash 配置的 `rules:` 下使用，不是完整配置或 rule-provider 文件。

`quantumltX/` 为预留空目录；Git 不跟踪空目录。

## 检查工具

[离线检查工具](<https://github.com/HeavyLuna/Conf/blob/refs/heads/master/tools/surge/test_rules.py>) 只读检查本地配置段引用、规则集结构、重复地址、匹配顺序及 Header 基本语法，不生成配置、不下载规则，也不依赖代理节点：

```sh
./init.sh --check --platform surge
```

检查通过不等于 Surge 引擎验证通过；完整配置仍需在对应版本 Surge 中加载，确认节点、策略组与远程订阅可用。

## 规则来源

- [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)：主要规则来源，使用 master 分支的 GitHub Raw 直连地址。
- [dler-io/Rules](https://github.com/dler-io/Rules)：分类结构参考及 AI Suite 来源。

完整版发布按分类合并后的规则；精简版直接引用少量上游规则集。
