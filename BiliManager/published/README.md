# 正式配置目录

这里放**正式发布**的播放库 JSON，不要放演示或临时文件。

```text
BiliManager/
├─ published/
│  ├─ README.md          # 本说明
│  └─ library.json       # 正式配置（首次“另存为”到这里）
├─ assets/               # 封面等资源（内容寻址）
├─ cache/                # 快照，本地生成，不提交
└─ samples/demo.json     # 仅演示
```

## 约定

- 正式配置文件名建议 `library.json`，路径 `BiliManager/published/library.json`。
- `asset://assets/...` 的封面仍放 `BiliManager/assets/`，导出时只打包被引用的文件。
- `samples/` 只用于启动演示；编辑器「打开」默认进入 `published/`。
- 发布包导出到 `BiliManager/build/library.bilicfg`，再复制到
  `BiliPlayer/assets/default.bilicfg` 随 APK 发布。

## 快照

`Ctrl+Alt+S` 保存当前配置副本到 `BiliManager/cache/`：

```text
library-20261111-001.json
library-20261111-002.json
```

- 同一天同一原文件名只递增序号，**永不覆盖**；
- 未保存的新配置使用 `library` 作为原名；
- 快照不改变当前文档路径、不触发“已保存”清脏标记；
- 可用环境变量 `BILIMGR_CACHE_DIR` 改快照目录。
