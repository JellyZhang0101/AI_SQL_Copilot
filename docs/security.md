# Security Model

## Defenses

- 单条 `SELECT` / `WITH`
- SQLGlot AST 解析
- 写入、DDL 和管理命令黑名单
- 数据表白名单和 CTE 识别
- 危险 SQLite 函数拦截
- SQLite read-only URI
- `PRAGMA query_only=ON`
- `PRAGMA trusted_schema=OFF`
- 查询超时
- 最外层硬性 `LIMIT`
- 一次有界修复
- API 数据库路径由服务端配置
- 查询历史不保存结果与 API Key
- Generation Cache 不保存原始 Prompt 内容

## Non-goals

当前版本不是生产数据库网关，不提供：

- 用户认证和 RBAC
- 多租户隔离
- 行列级权限
- 数据脱敏
- 查询成本估算
- 集中审计和告警
