# ThinkRAG 整改方案演示

对应文档：[整改方案.md](file:///E:/course_lab/docs/整改方案.md)

## 文件

| 文件 | 作用 |
|---|---|
| `plan_demo.py` | Streamlit 演示台：①混合存储 ②多用户与权限 ③切片对比 ④多语言插件 ⑤LLM 路由 ⑥前后端分离说明 |
| `api_server.py` | FastAPI 后端：注册/登录、文件、切片、语言包、配置接口 |
| `web/index.html` | Vue 3 前端页面（调用上面的 API） |
| `web/vendor/vue.global.prod.js` | 本地 Vue 库，不依赖外网 CDN |
| `i18n/zh.json`, `en.json`, `ja.json` | 语言包 |
| `object_store.py` | 对象存储访问：优先 RustFS（S3），未启动时回退本地目录 |
| `sample.txt` | 小测试文本（1.8 KB），用于切片/多语言等演示 |
| `sample_big.txt` | 大测试文本（约 30.4 MB，由基础文档重复 16485 节生成），用于 ① 上传 → SQLite/RustFS 演示 |

运行后会在本目录生成 `plan_data/`（演示数据）：`app.db`（SQLite：users / files / settings）和 `objects/`（模拟对象存储，正式对接 RustFS）。

## 运行

```powershell
# 1) 演示台（Streamlit）
cd E:\course_lab\src\ThinkRAG\demos\plan
..\..\.venv\Scripts\python.exe -m streamlit run plan_demo.py --server.port 8503
# 打开 http://localhost:8503

# 2) 前后端分离演示（FastAPI + Vue）
cd E:\course_lab\src\ThinkRAG\demos\plan
..\..\.venv\Scripts\python.exe -m uvicorn api_server:app --port 8600
# 打开 http://localhost:8600/   （Vue 页面）
#      http://localhost:8600/docs （API 文档）
```

## 快速体验顺序

1. 左侧注册一个账号并登录
2. ① 混合存储：上传 `demos/plan/sample.txt` → 看对象目录 + SQLite files 表
3. ② 多用户与权限：退出，注册第二个账号登录 → 文件列表为空（隔离生效）
4. ③ 切片对比：改 chunk_size/overlap → 看原文 vs 切片并排
5. ④ 多语言插件：切换 zh / en / ja
6. ⑤ LLM 路由：看/编辑路由配置并保存
7. 打开 8600 端口，用 Vue 页面再走一遍登录 → 上传 → 查看切片
