# FastAPI

启动：

```bash
uvicorn src.ai_sql_copilot.api:app --reload --port 8000
```

## GET /health

返回服务版本和数据库可用状态。

## GET /v1/schema

返回配置数据库的表、列、外键和样例数据。

## POST /v1/query

```json
{
  "question": "各地区的总销售额是多少？"
}
```

响应包含：

- `generated_sql`
- `executed_sql`
- `rows`
- `model_metadata`: provider、model、prompt version、prompt hash、cache
- `timings`: 分阶段耗时、attempt、token 和 cache hits

服务只使用 `API_DATABASE_PATH`，请求体不能传入数据库路径。
