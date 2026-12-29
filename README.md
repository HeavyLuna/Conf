# Conf

面向 Surge、Mihomo、FlClash 和 Quantumult X 的分流规则与配置片段。按服务、地区和用途分类，包含域名、IP、媒体、广告拦截等规则。片段不是完整的客户端配置。

## 使用规则

| 目标 | 文件 | 用法 |
| --- | --- | --- |
| Surge | [分类列表](<surge/rule/>)、[规则](<surge/rule.conf>)、[策略组](<surge/group.conf>) | 引用单个规则集，或同时导入具名规则集和匹配顺序 |
| Mihomo | [规则](<generated/mihomo/rules/>)、[配置片段](<generated/mihomo/profile.json>) | Classical 文本格式；部分规则需要 ASN 数据库或进程识别权限 |
| FlClash | [规则](<generated/flclash/rules/>)、[配置片段](<generated/flclash/profile.json>) | 使用通用域名、IP 和 GEOIP 条件 |
| Quantumult X | [规则](<generated/quanx/rules/>)、[配置片段](<generated/quanx/profile.json>) | 按片段顺序引用，使用 `force-policy` 指定目标，勿将占位策略直接当作最终策略 |

### Surge 示例

具名规则集需要 Surge Mac 6.9.0+ 或 iOS 5.22.0+。请先核对策略名称，确保目标策略均已定义。以下示例引用默认分支，可将两个 URL 的 `refs/heads/master` 同时替换为审核过的完整提交 SHA。片段内另有远程引用，固定入口版本不等于固定所有依赖。

```ini
[Ruleset *]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule.conf

[Rule]
#!include https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/surge/rule.conf
```

[通用设置](<surge/head.conf>)、[Host 示例](<surge/host.conf>)、[精简规则](<surge/rule_lite.conf>)和[模块](<surge/modules/README.md>)可单独查看。精简规则与完整版二选一。启用模块或重写前应检查匹配范围，尤其是 HTTPS 处理条件。

## 维护

| 内容 | 编辑入口 |
| --- | --- |
| 分类来源及自定义条件 | [sources.conf](<tools/surge/sources.conf>) |
| 匹配顺序、策略和启停 | [rules.yaml](<config/rules.yaml>) |
| 策略组和地区过滤 | [groups.yaml](<config/groups.yaml>) |
| 通用选项 | [general.yaml](<config/general.yaml>) |
| 可选功能 | [作用域](<config/mitm.yaml>)、[重写](<config/rewrite.yaml>)、[模块](<config/modules.yaml>) |

配置目录中的 YAML 文件使用严格 JSON 子集：双引号、无注释、无尾逗号、键不重复。按顺序匹配，兜底规则只能有一条且必须放在末尾。修改输入后重新构建，不直接编辑生成文件。

需要 Git、Python 3.9+ 和 Node.js 14.18+，建议使用受支持的 LTS 版本。

```sh
./init.sh --check          # 离线校验并运行测试
./init.sh --init           # 缺少上游副本时克隆，然后构建全部目标
./init.sh --update         # 快进更新上游并重建
./init.sh --check-release  # 检查许可记录与暂存快照，不发布
```

缺少上游时，离线校验以仓库内的 Surge 列表为基准，不验证上游是否最新。[转换报告](<generated/report.json>)记录各类规则的输入、去重、输出和跳过原因。不支持的逻辑条件会整条跳过；不同客户端的 DNS 行为和匹配语义并不完全相同。发布前应在目标客户端验证。

## 来源与许可

- [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)：参见[许可证](<LICENSE.blackmatrix7>)和上游转载说明。
- [dler-io/Rules](https://github.com/dler-io/Rules)：需单独确认再分发权限。

保留上游署名和许可声明。确认权限后，在[审核记录](<config/redistribution.yaml>)填写可公开的许可依据和产物集合指纹，再重新构建并检查。检查仅验证记录与产物是否对应，不能代替授权。未经许可不得公开分发相关内容。
