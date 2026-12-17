# 多语言界面演示（独立于 ThinkRAG）

对应方案：[多语言方案.md](file:///E:/多语言方案.md)（`E:\多语言方案.md`）

## 文件

```
demos/i18n/
├── app.py            # 演示页面：导航 / 问答 / 文件 / 设置 四个区域
├── i18n.py           # t() / set_language() / get_language() / available_languages()
├── locales/
│   ├── zh-CN.json    # 简体中文
│   └── en.json       # English
├── requirements.txt  # 仅 streamlit
└── README.md
```

## 运行

在仓库根目录（用主项目 venv 即可，不需要另装）：

```powershell
.\.venv\Scripts\python.exe -m streamlit run demos/i18n/app.py --server.port 8504
```

打开 `http://localhost:8504`，在左侧切换 **简体中文 / English**，标题、页签、按钮、提示都会跟着换。

## 设计要点

- 界面文案全部用 `t("模块.词条")` 引用，词条只在 `locales/*.json` 里
- 语言状态存 `st.session_state.ui_language`（正式接入改存 `CONFIG_STORE`，key 不变）
- 新增语言：复制 `locales/en.json` 为 `locales/xxx.json` 并翻译，即可在左侧出现
- 业务逻辑（后面的 RAG 流程）不因语言切换改变；回答语种仍跟随用户问题（由系统提示词控制）

## 与主项目的关系

一期只改界面文案；正式接入时把 `i18n.py` 移到 `frontend/i18n.py`，
`LOCALE_DIR` 指向仓库根 `locales/`，并在 `app.py` 侧边栏加语言选择。
