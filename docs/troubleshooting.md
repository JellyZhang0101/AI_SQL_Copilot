# Troubleshooting

## Streamlit 页面显示 `Connection failed with status 500`

### 典型日志

```text
TypeError: GZipResponder.__init__() missing 1 required keyword-only argument: 'thread_minimum_size'
```

### 原因

Starlette 1.4.0 修改了内部 `GZipResponder` 的构造参数，而受影响版本的 Streamlit 自定义压缩中间件仍按旧签名实例化该类。异常发生在 HTTP 中间件层，早于 `app.py` 业务代码执行。

### 立即修复（Windows PowerShell）

先停止当前 Streamlit 进程（`Ctrl+C`），然后执行：

```powershell
python -m pip install --upgrade --force-reinstall "starlette<1.4.0"
python -m pip check
python -c "import streamlit, starlette, uvicorn; print('streamlit=', streamlit.__version__); print('starlette=', starlette.__version__); print('uvicorn=', uvicorn.__version__)"
streamlit run app.py
```

### 推荐的干净环境修复

```powershell
conda create -n ai-sql-copilot python=3.11 -y
conda activate ai-sql-copilot
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
streamlit run app.py
```

### 验证

`starlette` 应小于 `1.4.0`。浏览器打开 `http://localhost:8501` 后，不应再出现 ASGI `GZipResponder` 异常。

### 不推荐

不要直接修改 `site-packages/streamlit/.../starlette_gzip_middleware.py`。这会让环境不可复现，并会在下次安装或升级时被覆盖。
