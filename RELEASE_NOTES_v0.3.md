# AI SQL Copilot v0.3 Release Notes

v0.3 将项目从“安全可运行的 Text-to-SQL Demo”升级为“可复现实验与错误分析平台”。

## Highlights

- 两个版本化 Prompt 模板
- 隐私友好的内容寻址生成缓存
- 20 题结果级 Benchmark
- 四阶段错误定位
- P50 / P95 延迟与 token 统计
- 多模型 × 多 Prompt × repeat 实验矩阵
- JSON / CSV / Markdown 报告
- Streamlit Prompt Lab
- 查询历史旧库自动迁移
- FastAPI 模型元数据
- 30 项自动化测试

## Verification

- `pytest`: 30 passed
- deterministic benchmark: 20/20
- FastAPI `/health`: 200
- FastAPI `/v1/query`: 200
- database recreation: deterministic SHA-256

Streamlit 源码已通过编译检查；当前构建环境的软件镜像不提供 Streamlit 包，因此未能在该环境中启动浏览器前端。项目的依赖文件、Docker 启动命令与健康检查均已保留。
