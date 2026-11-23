# 发布配置

## 1. 正式配置放哪里

```text
libraries/<flavor>/          # 每个 flavor 一个自包含目录
├─ config.json               # 播放库配置
├─ covers/                   # 封面资源（asset://assets/<flavor>/...）
└─ build.ps1                 # 打包脚本（目录名即 flavor）
```

- 编辑器「文件 → 打开 flavor…」从 `libraries/` 扫描出所有 flavor 供选择。
- 封面按内容寻址放 `libraries/<flavor>/covers/`，引用形如 `asset://assets/<flavor>/cover-<hash>.jpg`。
- 「另存为」默认 `BiliManager/published/library.json`（临时导出，不参与 flavor 结构）。

## 2. 发布流程

1. 「文件 → 打开 flavor…」选择 flavor，编辑树。
2. `Ctrl+S` 保存配置。
3. `Ctrl+Alt+S` 存快照到 `cache/<flavor>/`（可选，大改前建议）。
4. 「导出配置包…」生成 `BiliManager/build/library.bilicfg`。
5. 复制到 `BiliPlayer/assets/default.bilicfg` 再构建，或直接用 `libraries/<flavor>/build.ps1` 打包。

## 3. 快照

- 目录：`BiliManager/cache/<flavor>/`（非 flavor 文档在 `cache/` 根），`BILIMGR_CACHE_DIR` 可覆盖根目录。
- 命名：`config-YYYYMMDD-NNN.json`，序号从 `001` 递增。
- 同一文件名永不覆盖；快照不改变当前文档路径，也不清脏标记。
- `cache/` 已加入 `.gitignore`，不提交。

## 4. flavor 维护

编辑器是 flavor 的统一维护入口：`文件` 菜单可新建 / 打开 / 重命名 / 删除 flavor，
并自动同步 `android/app/build.gradle` 的 productFlavors 与 `pubspec.yaml` 的 assets 条目。

## 5. 启动恢复上次文件

- 打开/保存/另存成功后，把绝对路径写入 `QSettings`。
- 下次启动优先加载该文件；不存在或解析失败时清空记录并回退 `samples/demo.json`。
- 测试通过 `BILIMGR_DISABLE_LAST_FILE=1` 禁用恢复。
