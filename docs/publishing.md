# 发布配置

## 1. 正式 JSON 放哪里

```text
BiliManager/
├─ published/library.json   # 正式配置（源文件）
├─ assets/                  # 封面资源
├─ build/library.bilicfg    # 导出的发布包
└─ samples/demo.json        # 仅演示，不发布
```

- 编辑器「打开」默认进入 `published/`。
- 「另存为」默认也是 `published/library.json`。
- 正式配置引用 `asset://assets/xxx.jpg` 时，图片仍在 `BiliManager/assets/`。

## 2. 发布流程

1. 打开 `published/library.json`，编辑树。
2. `Ctrl+S` 保存正式配置。
3. `Ctrl+Alt+S` 保存一份快照到 `cache/`（可选，但建议大改前做）。
4. 工具栏「校验配置」通过。
5. 「导出配置包…」生成 `build/library.bilicfg`。
6. 复制到 `BiliPlayer/assets/default.bilicfg`，再构建 APK。

## 3. 快照

- 目录：`BiliManager/cache/`，可用 `BILIMGR_CACHE_DIR` 覆盖。
- 命名：`<原文件名>-YYYYMMDD-NNN.json`，序号从 `001` 递增。
- 同一文件名永不覆盖；快照不改变当前文档路径，也不清脏标记。
- `cache/` 已加入 `.gitignore`，不提交。

## 4. 为什么不用 samples

`samples/demo.json` 是启动演示，测试和手动实验都可能修改它；正式树放
`published/` 可以避免被覆盖，也便于备份和版本管理。


## 5. 启动恢复上次文件

- 打开/保存/另存成功后，把绝对路径写入 `QSettings`（`BiliPlayer/BiliManager` 的 `lastFile`）。
- 下次启动优先加载该文件；不存在或解析失败时清空记录并回退 `samples/demo.json`。
- 新建未保存的配置不会覆盖记录；下次仍打开上一个已保存文件。
- 测试通过 `BILIMGR_DISABLE_LAST_FILE=1` 禁用恢复，避免读到开发机上的真实文件。
