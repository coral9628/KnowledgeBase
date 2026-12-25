# 个人知识库 Demo

本地单用户应用，Vue 3 + TypeScript + Ant Design Vue，Python + FastAPI。默认资料保存在项目下的 data 目录。线上模型默认使用阿里云百炼的 qwen-plus。

## Windows 本机启动

在项目根目录的 PowerShell 运行 .\start.ps1，然后打开 http://127.0.0.1:8000。若已启动，直接访问即可。前台运行时用 Ctrl+C 停止。

首次安装或在新电脑运行时需要 Python 3.13 和 Node.js 24。在根目录依次执行以下命令。

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
    npm ci --prefix frontend
    npm run build --prefix frontend
    .\start.ps1

## 使用

在“添加知识”中选择新建笔记或本地上传。支持 TXT、MD、PDF、DOCX、MP3、WAV 和 MP4。为音视频添加时间标记后可搜索标记文字。扫描版 PDF 可用备注补充内容。删除资料只删除本地库中的副本。

在资料详情选择“基于此资料提问”，或在知识问答中选择全库、指定标签或指定资料。引用编号可打开证据预览。无可用模型时返回相关资料并保留重试入口。

## 线上 AI 问答

在项目根目录的 .env 文件中填写 KB_API_KEY。若文件不存在，可复制 .env.example 为 .env。后端每次提问时读取配置，保存后重新提问即可。系统环境变量优先于文件同名配置。

默认配置适用于阿里云百炼北京地域。使用其他服务时，同时修改 KB_API_BASE_URL 和 KB_MODEL。地址填 OpenAI 兼容接口的基础地址，后端会追加 /chat/completions。模型需支持 JSON Object 输出。密钥只在后端读取，文件已加入 .gitignore。

API Key 留空时只检索本地资料。填写后，问题、命中片段及来源标题会发给所选模型服务，原件和索引仍保存在本机。/api/v1/health 的 modelAvailable 表示配置是否齐全，实际授权在提问时验证。配置 KB_DATA 可指定其他资料目录。

## 开发与验证

后端在项目根目录执行 .\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload。前端另开终端执行 npm run dev --prefix frontend。开发地址由 Vite 显示。

    .\.venv\Scripts\python.exe -m pytest backend -q
    npm run build --prefix frontend
    node frontend/smoke.mjs

浏览器检查需要本机 Chrome，使用临时数据目录和独立端口。编号引用的测试数据为固定样例，真实模型生成单独检查。前端构建后应重启服务。

## 项目交接与学习

- [项目交接与迁移](docs/项目交接与迁移.md)
- [RAG 评测标准](docs/RAG评测标准.md)
- [学习进度](docs/学习进度.md)
- [AI 产品经理实战学习路线](AI产品经理实战学习路线.md)
