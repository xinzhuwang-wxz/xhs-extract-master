"""
atoms - XHS 原子能力包

xhs-extract-master v6.0.0 重构后的原子能力集合。
按 Anthropic skill 最佳实践：每个能力只做一件事，agent 自由组合。

Tier 1 - 底层原子:
  - resolve: URL 解析 + 短链展开 + 分类
  - fetch:   HTML 抓取
  - parse:   INITIAL_STATE 解析
  - media:   媒体下载

Tier 2 - 领域原子:
  - note:    笔记提取（默认不下媒体）
  - user:    用户提取
  - feed:    首页 feed
  - search:  搜索
  - topic:   话题

工具:
  - fields:  jq 风格字段选择器
"""
__version__ = "6.1.0"
