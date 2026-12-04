"""BiliManager 主窗口：目录树编辑 + 属性面板 + 手机预览 + 扫码登录 + 导出。"""

from __future__ import annotations

import os
import copy
import json
import locale
import re
import shutil

from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QItemSelectionModel, QMimeData, QObject, QRunnable, QSize, QThread, QThreadPool, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QCursor, QDesktopServices, QDrag, QIcon, QKeySequence, QPixmap, QUndoStack
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QTextEdit,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from ..assets import AssetError, asset_path, import_image, unused_assets
from .._paths import app_dir, home
from ..bili.api import BiliClient, BiliError
from ..bili.urls import BiliUrlError, parse_bilibili_url
from ..bili.session import SessionStore
from ..bundle import BundleError, export_bundle
from ..commands import (
    AddAlbumCommand,
    AddAlbumsCommand,
    AddAlbumWithContentCommand,
    AddItemsCommand,
    BulkEditNodesCommand,
    DeleteNodesCommand,
    EditNodeCommand,
    FeatureFlagsCommand,
    PlaybackSettingsCommand,
    MoveNodeCommand,
    MoveNodesCommand,
    SortChildrenCommand,
)
from ..document import DocumentError, LibraryDocument, new_config, utc_now
from ..settings import (
    app_settings,
    forget_recent_file,
    most_recent_file,
    recent_files,
    remember_recent_file,
    save_tree_expanded,
    tree_expanded,
)
from ..snapshot import cache_root, save_snapshot
from .add_content_dialog import AddContentDialog
from .user_videos_dialog import UserVideosDialog
from .drop_urls import debug_drop_mime, extract_drop_url, has_drop_payload
from .login_dialog import LoginDialog
from .preview_pane import PreviewPane, format_duration
from .settings_dialog import SettingsDialog

# 中文名称按拼音排序（与 Windows 资源管理器一致）
try:
    locale.setlocale(locale.LC_COLLATE, "")
except locale.Error:
    pass

_NUMBER_SPLIT_RE = re.compile(r"(\d+)")


def _natural_sort_key(name: str) -> tuple:
    """Windows 风格自然排序键：数字按数值、其余按拼音/不区分大小写。"""
    key: list[tuple[int, Any]] = []
    for part in _NUMBER_SPLIT_RE.split(name):
        if part == "":
            continue
        if part.isdigit():
            key.append((1, int(part)))
        else:
            key.append((0, locale.strxfrm(part.lower())))
    return tuple(key)


def _node_sort_name(node: dict[str, Any]) -> str:
    return str(node.get("displayName") or node.get("title") or "")


PROJECT_ROOT = app_dir()
PUBLISHED_DIR = PROJECT_ROOT / "published"
REPO_ROOT = home()  # 仓库根（libraries/ 所在）
LIBRARIES_DIR = REPO_ROOT / "libraries"

# 新建 flavor 时写入的通用打包脚本（flavor 由目录名自动推断；纯 ASCII 避免 PowerShell GBK 乱码）。
_BUILD_PS1 = r"""# Build and install the current flavor's APK (build + install).
# The flavor is inferred from this script's directory name (libraries/<flavor>/build.ps1).
# Usage: run from the flavor directory:  .\build.ps1
# Output: BiliPlayer/build/app/outputs/flutter-apk/app-<flavor>-release.apk

$ErrorActionPreference = "Stop"

$flavorDir = $PSScriptRoot
$flavor = Split-Path $flavorDir -Leaf
$repoRoot = (Resolve-Path "$flavorDir\..\..").Path
$flutterDir = "$repoRoot\BiliPlayer"
$configsDir = "$flutterDir\assets\configs"
$json = "$flavorDir\config.json"
$dest = "$configsDir\$flavor.json"
$apk = "$flutterDir\build\app\outputs\flutter-apk\app-$flavor-release.apk"

Write-Host "==> build flavor [$flavor] <- $json"

# 1. Copy config
if (-not (Test-Path $json)) { Write-Error "config not found: $json"; exit 1 }
New-Item -ItemType Directory -Force $configsDir | Out-Null
Copy-Item $json $dest -Force
Write-Host "==> copied config: $json -> $dest"

# 2. Copy only the covers referenced by this flavor's JSON
py -3.12 "$repoRoot\BiliManager\tools\copy_covers.py" --config $json --dest "$flutterDir\assets"
if ($LASTEXITCODE -ne 0) { Write-Error "cover copy failed: $flavor"; exit 1 }

# 2b. Copy only the local videos referenced by this flavor's JSON
py -3.12 "$repoRoot\BiliManager\tools\copy_local_videos.py" --config $json --dest "$flutterDir\android\app\src\main\assets\videos"
if ($LASTEXITCODE -ne 0) { Write-Error "video copy failed: $flavor"; exit 1 }

# 3. Build (run from the Flutter project directory)
Write-Host "==> flutter build apk --release --flavor $flavor"
Push-Location $flutterDir
try {
    flutter build apk --release --flavor $flavor --dart-define="CONFIG_ASSET=assets/configs/$flavor.json"
    if ($LASTEXITCODE -ne 0) { Write-Error "build failed: $flavor"; exit 1 }
} finally {
    Pop-Location
}

# 4. Install (skip with a warning if adb is not found)
$adb = $null
$cmd = Get-Command adb -ErrorAction SilentlyContinue
if ($cmd) { $adb = $cmd.Source }
else {
    $candidates = @(
        "$env:LOCALAPPDATA\Android\my-android-sdk\platform-tools\adb.exe",
        "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
    )
    $adb = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $adb) {
    Write-Warning "adb not found, skip install. APK: $apk"
    exit 0
}
Write-Host "==> install: $adb install -r $apk"
& $adb install -r $apk

Write-Host "==> done. APK: $apk"
"""


class _TaskSignals(QObject):
    ok = pyqtSignal(object)
    error = pyqtSignal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _TaskSignals()

    def run(self) -> None:  # noqa: D401
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - 统一回传错误
            self.signals.error.emit(str(exc))
        else:
            self.signals.ok.emit(result)


class _SlowCrawlThread(QThread):
    """慢速爬取基类：可中断 sleep + 批间冷却 + 撞风控长停。"""

    pausing = pyqtSignal(str)

    def __init__(
        self,
        *,
        delay: float = 0.3,
        batch_size: int = 150,
        batch_cooldown: float = 90,
        long_pause: float = 600,
    ) -> None:
        super().__init__()
        self.delay = delay
        self.batch_size = max(1, int(batch_size))
        self.batch_cooldown = batch_cooldown
        self.long_pause = long_pause

    def _sleep(self, seconds: float) -> None:
        import time

        end = time.time() + max(0.0, seconds)
        while time.time() < end:
            if self.isInterruptionRequested():
                return
            time.sleep(0.1)

    def _pause(self, seconds: float, reason: str) -> None:
        if seconds <= 0:
            return
        self.pausing.emit(f"{reason} {int(seconds)}s")
        self._sleep(seconds)

    def _pace(self, index: int, restricted: bool) -> None:
        """一次请求后的节奏：撞风控长停 > 批间冷却 > 基线间隔。"""
        if restricted:
            self._pause(self.long_pause, "风控长停")
        elif (index + 1) % self.batch_size == 0:
            self._pause(self.batch_cooldown, "批间冷却")
        else:
            self._sleep(self.delay)


class AvailabilityWorker(_SlowCrawlThread):
    progress = pyqtSignal(str, str, str)
    finished_all = pyqtSignal(int, int, int)

    def __init__(
        self,
        targets: list[tuple[str, str, dict[str, Any]]],
        cookies: dict[str, str],
        **pacing: Any,
    ) -> None:
        super().__init__(**pacing)
        self.targets = targets
        self.cookies = cookies

    def run(self) -> None:  # noqa: D401
        ok = bad = error = 0
        client = BiliClient(cookies=self.cookies)
        try:
            for index, (node_id, kind, payload) in enumerate(self.targets):
                if self.isInterruptionRequested():
                    break
                restricted = False
                try:
                    if kind == "video":
                        ident = str(payload.get("bvid") or f"av{payload.get('aid') or ''}")
                        if ident in ("", "av"):
                            raise BiliError("缺少 bvid/aid")
                        client.video_info(ident)
                    elif kind == "videoGroup":
                        source = payload.get("source") or {}
                        bvid = str(source.get("bvid") or "")
                        if not bvid:
                            raise BiliError("缺少 bvid")
                        client.video_info(bvid)
                    elif kind == "user":
                        source = payload.get("source") or {}
                        mid = int(source.get("mid") or 0)
                        if not mid:
                            raise BiliError("缺少 mid")
                        client.user_video_info(mid)
                    else:
                        source = payload.get("source") or {}
                        mid = int(source.get("mid") or 0)
                        series_id = int(source.get("seriesId") or 0)
                        if series_id:
                            client.series_info(mid, series_id)
                        else:
                            client.collection_info(mid, int(source.get("seasonId") or 0))
                    self.progress.emit(node_id, "ok", "")
                    ok += 1
                except BiliError as exc:
                    code = getattr(exc, "code", None)
                    if code in (-404, 62002, 62004, 62012):
                        state = "bad"
                    elif code in (-403, -101, 87007, 87008, -352, -412, -799):
                        # -352 风控 / -412 拦截 / -799 请求过于频繁：限流导致，属「受限」
                        state = "restricted"
                        restricted = True
                    else:
                        state = "error"
                    self.progress.emit(node_id, state, str(exc))
                    if state == "error":
                        error += 1
                    else:
                        bad += 1
                except Exception as exc:  # noqa: BLE001
                    self.progress.emit(node_id, "error", str(exc))
                    error += 1
                self._pace(index, restricted)
        finally:
            client.close()
            self.finished_all.emit(ok, bad, error)


class CollectionRefreshWorker(_SlowCrawlThread):
    """低速刷新所有合集/视频组：逐个拿元数据，主线程负责应用。"""

    result = pyqtSignal(str, str, dict)  # album_id, kind(collection/videoGroup), info
    progress = pyqtSignal(str, str)      # album_id, message
    finished_all = pyqtSignal(int, int)  # refreshed, failed

    def __init__(
        self,
        targets: list[tuple[str, str, dict[str, Any]]],
        cookies: dict[str, str],
        **pacing: Any,
    ) -> None:
        super().__init__(**pacing)
        self.targets = targets
        self.cookies = cookies

    def run(self) -> None:  # noqa: D401
        refreshed = failed = 0
        client = BiliClient(cookies=self.cookies)
        try:
            for index, (album_id, kind, source) in enumerate(self.targets):
                if self.isInterruptionRequested():
                    break
                restricted = False
                try:
                    if kind == "collection":
                        mid = int(source.get("mid") or 0)
                        series_id = int(source.get("seriesId") or 0)
                        if series_id:
                            info = client.series_info(mid, series_id)
                        else:
                            info = client.collection_info(mid, int(source.get("seasonId") or 0))
                    elif kind == "user":
                        info = client.user_video_info(int(source.get("mid") or 0))
                    else:  # videoGroup
                        info = client.video_info(str(source.get("bvid") or ""))
                    self.result.emit(album_id, kind, info)
                    self.progress.emit(album_id, "ok")
                    refreshed += 1
                except BiliError as exc:
                    code = getattr(exc, "code", None)
                    restricted = code in (-352, -412, -799)
                    failed += 1
                    self.progress.emit(album_id, str(exc))
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    self.progress.emit(album_id, str(exc))
                self._pace(index, restricted)
        finally:
            client.close()
            self.finished_all.emit(refreshed, failed)


class LibraryTree(QTreeWidget):
    """支持把 B 站链接拖到目录行：只接受目录作为目标。"""

    NODE_MIME = "application/x-bilimgr-nodes"

    urlDropped = pyqtSignal(str, str)
    nodesDropped = pyqtSignal(list, str)
    dropRejected = pyqtSignal(str)
    dropEntered = pyqtSignal(str)
    dropDebug = pyqtSignal(str)

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)
        self.setAutoScroll(True)  # 拖拽到边缘时自动滚动

    def _album_at(self, pos) -> str | None:  # noqa: ANN001
        item = self.itemAt(pos)
        if item is None:
            return None
        if item.data(0, Qt.ItemDataRole.UserRole + 1) == "album":
            node_id = item.data(0, Qt.ItemDataRole.UserRole)
            return str(node_id) if node_id else None
        # 落在视频行：归入其父目录；空白区域仍然不接受。
        parent = item.parent()
        if parent is not None and parent.data(0, Qt.ItemDataRole.UserRole + 1) == "album":
            node_id = parent.data(0, Qt.ItemDataRole.UserRole)
            return str(node_id) if node_id else None
        return None

    def _selected_node_ids(self) -> list[str]:
        result: list[str] = []
        iterator = QTreeWidgetItemIterator(self)
        while iterator.value() is not None:
            item = iterator.value()
            if item.isSelected():
                node_id = item.data(0, Qt.ItemDataRole.UserRole)
                if node_id and node_id != "root":
                    result.append(str(node_id))
            iterator += 1
        return result

    def startDrag(self, supported_actions) -> None:  # noqa: N802
        node_ids = self._selected_node_ids()
        if not node_ids:
            return
        mime = QMimeData()
        mime.setData(self.NODE_MIME, json.dumps(node_ids).encode("utf-8"))
        mime.setText("BiliManager nodes")
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(self.NODE_MIME):
            target = self._album_at(event.position().toPoint())
            if target:
                self.dropDebug.emit(f"internal drop target={target}")
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                self.dropDebug.emit("internal drop rejected: no directory target")
                event.ignore()
            return
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        target = self._album_at(pos)
        kind = item.data(0, Qt.ItemDataRole.UserRole + 1) if item is not None else None
        formats = ", ".join(event.mimeData().formats())
        self.dropDebug.emit(
            f"pos=({pos.x()},{pos.y()}) item={item.text(0) if item else '-'} "
            f"kind={kind} target={target} formats={formats}"
        )
        if target and has_drop_payload(event.mimeData()):
            self.dropEntered.emit(formats)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        # 先交给基类，保证拖到视口边缘时触发自动滚动（autoScroll）
        super().dragMoveEvent(event)
        if event.mimeData().hasFormat(self.NODE_MIME):
            if self._album_at(event.position().toPoint()):
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                event.ignore()
            return
        if self._album_at(event.position().toPoint()) and has_drop_payload(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        target_id = self._album_at(event.position().toPoint())
        if event.mimeData().hasFormat(self.NODE_MIME):
            try:
                node_ids = json.loads(bytes(event.mimeData().data(self.NODE_MIME)).decode("utf-8"))
            except Exception:  # noqa: BLE001
                node_ids = []
            if target_id and node_ids:
                self.nodesDropped.emit([str(v) for v in node_ids], target_id)
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                self.dropRejected.emit("内部节点拖放缺少目标目录")
                event.ignore()
            return
        url = extract_drop_url(event.mimeData())
        if target_id and url:
            self.urlDropped.emit(url, target_id)
            event.acceptProposedAction()
        else:
            formats = ", ".join(event.mimeData().formats())
            self.dropRejected.emit(formats)
            self.dropDebug.emit("drop 内容:\n" + debug_drop_mime(event.mimeData()))
            event.ignore()


class MainWindow(QMainWindow):
    def __init__(
        self,
        load_sample: bool = True,
        restore_session: bool = True,
        restore_last_file: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("BiliManager")
        self.resize(1320, 840)

        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(4)
        self._tasks: set[_Task] = set()

        self.undo_stack = QUndoStack(self)
        self.undo_stack.setUndoLimit(100)
        self.undo_stack.cleanChanged.connect(self._on_clean_changed)

        self.client = BiliClient()
        self.store = SessionStore()
        self.doc: LibraryDocument | None = None
        self._current_id: str | None = None
        self._current_link: str | None = None
        self._page_cache: dict[tuple[str, int], int | None] = {}
        self._collection_cache: dict[str, list[dict[str, Any]]] = {}
        self._collection_album: dict[str, Any] | None = None
        self._collection_items: list[dict[str, Any]] = []
        self._profile: dict[str, Any] | None = None
        self._relogin_prompted = False
        self._availability: dict[str, dict[str, str]] = {}
        self._availability_worker: AvailabilityWorker | None = None
        self._availability_total = 0
        self._availability_done = 0
        self._collection_refresh_worker: CollectionRefreshWorker | None = None
        self._refresh_total = 0
        self._refresh_done = 0
        self._pending_refresh_edits: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_central()
        self._build_status()

        restored = False
        if (
            load_sample
            and restore_last_file
            and os.environ.get("BILIMGR_DISABLE_LAST_FILE") != "1"
        ):
            restored = self._restore_last_file()
        if load_sample and not restored:
            configured = os.environ.get("BILIMGR_SAMPLE_PATH")
            sample = Path(configured) if configured else PROJECT_ROOT / "samples" / "demo.json"
            if not sample.exists():
                sample = PROJECT_ROOT / "samples" / "demo.json"
            if sample.is_file():
                try:
                    self._set_document(LibraryDocument.load(sample))
                except DocumentError as exc:
                    self._log(f"示例配置加载失败：{exc}")
                    self._set_document(LibraryDocument.new())
            else:
                self._set_document(LibraryDocument.new())
        self._update_actions()
        if restore_session:
            self._restore_session()

    def _restore_last_file(self) -> bool:
        path = most_recent_file()
        if path is None:
            return False
        try:
            doc = LibraryDocument.load(path)
        except (DocumentError, OSError) as exc:
            forget_recent_file(path)
            self._refresh_recent_menu()
            self._log(f"上次文件无法打开，已回退示例：{path}（{exc}）")
            return False
        self._set_document(doc)
        if doc.truncated_titles:
            self._log(f"已自动截断 {doc.truncated_titles} 个超长标题")
        self._log(f"已恢复上次文件：{path}")
        return True

    # ------------------------------------------------------------------ 构建 UI
    def _build_actions(self) -> None:
        style = self.style()
        self.act_new = QAction(style.standardIcon(QStyle.StandardPixmap.SP_FileIcon), "新建", self)
        self.act_new.setShortcut(QKeySequence.StandardKey.New)
        self.act_new.triggered.connect(self._new_document)

        self.act_new_flavor = QAction(style.standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder), "新建 flavor…", self)
        self.act_new_flavor.triggered.connect(self._create_flavor)

        self.act_open = QAction(style.standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton), "打开 JSON…", self)
        self.act_open.setShortcut(QKeySequence.StandardKey.Open)
        self.act_open.triggered.connect(self._open_document)

        self.act_open_flavor = QAction(style.standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon), "打开 flavor…", self)
        self.act_open_flavor.triggered.connect(self._open_flavor)

        self.act_delete_flavor = QAction(style.standardIcon(QStyle.StandardPixmap.SP_TrashIcon), "删除 flavor…", self)
        self.act_delete_flavor.triggered.connect(self._delete_flavor)

        self.act_rename_flavor = QAction(style.standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView), "重命名 flavor…", self)
        self.act_rename_flavor.triggered.connect(self._rename_flavor)

        self.act_save = QAction(style.standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton), "保存", self)
        self.act_save.setShortcut(QKeySequence.StandardKey.Save)
        self.act_save.triggered.connect(self._save_document)

        self.act_save_as = QAction("另存为…", self)
        self.act_save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.act_save_as.triggered.connect(self._save_document_as)

        self.act_snapshot = QAction("保存快照到 cache", self)
        self.act_snapshot.setShortcut(QKeySequence("Ctrl+Alt+S"))
        self.act_snapshot.triggered.connect(self._save_snapshot)

        self.act_undo = self.undo_stack.createUndoAction(self, "撤销")
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_redo = self.undo_stack.createRedoAction(self, "重做")
        self.act_redo.setShortcut(QKeySequence.StandardKey.Redo)

        self.act_add_album = QAction("添加目录", self)
        self.act_add_album.triggered.connect(self._add_album)

        self.act_add_single_video = QAction("增加单个视频…", self)
        self.act_add_single_video.setToolTip("只添加这一个视频，不展开它所在的合集")
        self.act_add_single_video.triggered.connect(self._add_single_video)

        self.act_add_single_collection = QAction("增加单个合集…", self)
        self.act_add_single_collection.setToolTip("只创建一个合集节点，可右键刷新跟随更新")
        self.act_add_single_collection.triggered.connect(self._add_single_collection)

        self.act_add_collection_items = QAction("从合集中添加多个子项…", self)
        self.act_add_collection_items.setToolTip("把合集里的子项（视频 / 分P视频组）平铺追加到当前目录（快照）")
        self.act_add_collection_items.triggered.connect(self._add_collection_items)

        self.act_add_videos_batch = QAction("批量添加视频…", self)
        self.act_add_videos_batch.triggered.connect(self._add_videos_batch)

        self.act_delete = QAction("删除节点", self)
        self.act_delete.setShortcut(QKeySequence.StandardKey.Delete)
        self.act_delete.triggered.connect(self._delete_node)

        self.act_move_up = QAction("上移", self)
        self.act_move_up.triggered.connect(lambda: self._move_node(-1))

        self.act_move_down = QAction("下移", self)
        self.act_move_down.triggered.connect(lambda: self._move_node(1))

        self.act_validate = QAction("校验配置", self)
        self.act_validate.triggered.connect(self._validate_document)

        self.act_login = QAction("扫码登录", self)
        self.act_login.triggered.connect(self._login)

        self.act_logout = QAction("退出登录", self)
        self.act_logout.triggered.connect(self._logout)

        self.act_check_availability = QAction(
            self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload),
            "检查视频/合集可用性",
            self,
        )
        self.act_check_availability.setShortcut(QKeySequence("F5"))
        self.act_check_availability.setToolTip("扫描所有视频和合集链接；普通目录忽略")
        self.act_check_availability.triggered.connect(self._check_availability)

        self.act_refresh_all = QAction("刷新所有合集/分P（低速）", self)
        self.act_refresh_all.setToolTip("低速刷新全部合集与视频组元数据（数量/标题/封面），避免触发限流")
        self.act_refresh_all.triggered.connect(self._refresh_all_collections)

        self.act_clear_availability = QAction("清除可用性结果", self)
        self.act_clear_availability.triggered.connect(self._clear_availability)

        self.act_settings = QAction("设置…", self)
        self.act_settings.triggered.connect(self._open_settings)

        self.act_export = QAction("导出配置包…", self)
        self.act_export.triggered.connect(self._export_bundle)

        self.act_clean_assets = QAction("清理未使用封面…", self)
        self.act_clean_assets.triggered.connect(self._clean_assets)

        self.act_about = QAction("关于", self)
        self.act_about.triggered.connect(self._about)

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("文件(&F)")
        file_menu.addAction(self.act_new_flavor)
        file_menu.addAction(self.act_open_flavor)
        file_menu.addAction(self.act_rename_flavor)
        file_menu.addAction(self.act_delete_flavor)
        file_menu.addSeparator()
        file_menu.addAction(self.act_open)
        self.recent_menu = file_menu.addMenu("最近打开")
        self._refresh_recent_menu()
        file_menu.addSeparator()
        file_menu.addAction(self.act_save)
        file_menu.addAction(self.act_save_as)
        file_menu.addAction(self.act_snapshot)
        file_menu.addSeparator()
        file_menu.addAction(self.act_clean_assets)
        file_menu.addAction(self.act_export)

        edit_menu = self.menuBar().addMenu("编辑(&E)")
        edit_menu.addAction(self.act_undo)
        edit_menu.addAction(self.act_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_add_album)
        edit_menu.addAction(self.act_add_single_video)
        edit_menu.addAction(self.act_add_single_collection)
        edit_menu.addAction(self.act_add_collection_items)
        edit_menu.addAction(self.act_add_videos_batch)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_move_up)
        edit_menu.addAction(self.act_move_down)
        edit_menu.addAction(self.act_delete)

        tool_menu = self.menuBar().addMenu("工具(&T)")
        tool_menu.addAction(self.act_check_availability)
        tool_menu.addAction(self.act_refresh_all)
        tool_menu.addAction(self.act_clear_availability)
        tool_menu.addSeparator()
        tool_menu.addAction(self.act_settings)

        bili_menu = self.menuBar().addMenu("哔哩哔哩(&B)")
        bili_menu.addAction(self.act_login)
        bili_menu.addAction(self.act_logout)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        help_menu.addAction(self.act_validate)
        help_menu.addAction(self.act_about)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("主工具栏", self)
        toolbar.setMovable(False)
        toolbar.addAction(self.act_new)
        toolbar.addAction(self.act_open)
        toolbar.addAction(self.act_save)
        toolbar.addAction(self.act_undo)
        toolbar.addAction(self.act_redo)
        toolbar.addSeparator()
        toolbar.addAction(self.act_move_up)
        toolbar.addAction(self.act_move_down)
        toolbar.addSeparator()
        toolbar.addAction(self.act_validate)
        toolbar.addAction(self.act_check_availability)
        toolbar.addAction(self.act_export)
        self.addToolBar(toolbar)

    def _build_central(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 4, 8)
        caption = QLabel("播放库结构")
        caption.setStyleSheet("color: #666; font-weight: 600;")
        self.tree = LibraryTree()
        self.tree.setHeaderLabels(["标题", "信息", "封面", "可用性"])
        self.tree.headerItem().setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
        self.tree.headerItem().setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)
        self.tree.setColumnWidth(0, 220)
        self.tree.setColumnWidth(1, 100)
        self.tree.setColumnWidth(2, 50)
        self.tree.setColumnWidth(3, 72)
        self.tree.setIconSize(QSize(48, 27))
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemDoubleClicked.connect(self._on_tree_item_double_clicked)
        self.tree.urlDropped.connect(self._on_tree_url_dropped)
        self.tree.nodesDropped.connect(self._on_tree_nodes_dropped)
        self.tree.dropRejected.connect(self._on_tree_drop_rejected)
        self.tree.dropEntered.connect(self._on_tree_drag_entered)
        self.tree.dropDebug.connect(self._on_tree_drag_debug)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_tree_context_menu)
        left_layout.addWidget(caption)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索标题 / 名称…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._on_search_text_changed)
        left_layout.addWidget(self.search_edit)
        left_layout.addWidget(self.tree, 1)

        self.preview = PreviewPane()
        self.preview.albumActivated.connect(self._on_preview_album_activated)
        self.preview.playbackRequested.connect(self._on_preview_playback_requested)
        self.preview.collectionItemActivated.connect(self._on_collection_item_activated)
        self.preview.collectionBackRequested.connect(self._on_collection_back_requested)

        splitter.addWidget(left)
        splitter.addWidget(self.preview)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([460, 780])

        self.property_panel = self._build_inspector()
        self.property_panel.setFixedWidth(400)

        central = QWidget()
        central_layout = QHBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(splitter, 1)
        central_layout.addWidget(self.property_panel)
        self.setCentralWidget(central)

    def _build_inspector(self) -> QWidget:
        box = QGroupBox("属性")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 12, 12, 12)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.id_value = QLabel("-")
        self.id_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("目录或视频标题")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("本地名称（可选，非空时覆盖原标题）")
        self.desc_edit = QTextEdit()
        self.desc_edit.setFixedHeight(64)
        self.desc_edit.setPlaceholderText("目录简介（可选）")
        self.cover_edit = QLineEdit()
        self.cover_edit.setPlaceholderText("https://… 或点“选择…”导入")
        self.cover_browse = QPushButton("选择…")
        self.cover_browse.clicked.connect(self._browse_cover)
        self.cover_clear = QPushButton("清除")
        self.cover_clear.clicked.connect(self._clear_cover)
        cover_row = QWidget()
        cover_layout = QHBoxLayout(cover_row)
        cover_layout.setContentsMargins(0, 0, 0, 0)
        cover_layout.addWidget(self.cover_edit, 1)
        cover_layout.addWidget(self.cover_browse)
        cover_layout.addWidget(self.cover_clear)

        form.addRow("ID", self.id_value)
        form.addRow("标题", self.title_edit)
        form.addRow("名称", self.name_edit)
        form.addRow("简介", self.desc_edit)
        self.background_audio = QCheckBox("允许熄屏/后台播放音频")
        form.addRow("后台音频", self.background_audio)
        self.history_check = QCheckBox("支持播放历史（记录看/听到第几集）")
        form.addRow("播放历史", self.history_check)
        form.addRow("封面", cover_row)
        self.circular_cover = QCheckBox("封面显示为圆形（歌手头像等）")
        form.addRow("圆形封面", self.circular_cover)

        self.bili_link_value = QLabel("-")
        self.bili_link_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bili_link_value.setWordWrap(True)
        self.bili_link_value.setStyleSheet("color: #4A9EFF;")
        self.bili_link_row = QWidget()
        link_layout = QHBoxLayout(self.bili_link_row)
        link_layout.setContentsMargins(0, 0, 0, 0)
        link_layout.setSpacing(6)
        link_layout.addWidget(self.bili_link_value, 1)
        self.bili_open_button = QPushButton("浏览器打开")
        self.bili_open_button.clicked.connect(self._open_node_link)
        link_layout.addWidget(self.bili_open_button)
        form.addRow("B 站链接", self.bili_link_row)
        self.bili_link_row.setVisible(False)

        self.node_link_value = QLabel("-")
        self.node_link_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.node_link_value.setWordWrap(True)
        self.node_link_value.setStyleSheet("color: #4A9EFF;")
        self.node_link_jump = QPushButton("跳转")
        self.node_link_jump.clicked.connect(self._jump_to_link_target)
        self.node_link_row = QWidget()
        node_link_layout = QHBoxLayout(self.node_link_row)
        node_link_layout.setContentsMargins(0, 0, 0, 0)
        node_link_layout.setSpacing(6)
        node_link_layout.addWidget(self.node_link_value, 1)
        node_link_layout.addWidget(self.node_link_jump)
        form.addRow("连接目标", self.node_link_row)
        self.node_link_row.setVisible(False)

        layout.addLayout(form)

        self.item_box = QGroupBox("视频信息（B 站自动获取）")
        item_form = QFormLayout(self.item_box)
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["video", "bangumi", "live"])
        self.kind_combo.setEnabled(False)
        self.bvid_edit = QLineEdit()
        self.bvid_edit.setPlaceholderText("BV 号")
        self.bvid_edit.setReadOnly(True)
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(0, 86400)
        self.duration_spin.setSuffix(" 秒")
        self.duration_spin.setReadOnly(True)
        self.up_edit = QLineEdit()
        self.up_edit.setReadOnly(True)
        item_form.addRow("类型", self.kind_combo)
        item_form.addRow("BV 号", self.bvid_edit)
        item_form.addRow("时长", self.duration_spin)
        item_form.addRow("UP 主", self.up_edit)
        layout.addWidget(self.item_box)

        self.collection_box = QGroupBox("合集内容")
        collection_layout = QVBoxLayout(self.collection_box)
        self.collection_list = QListWidget()
        self.collection_list.setMaximumHeight(180)
        collection_layout.addWidget(self.collection_list)
        self.collection_load_button = QPushButton("加载合集内容")
        self.collection_load_button.clicked.connect(self._on_collection_load_clicked)
        collection_layout.addWidget(self.collection_load_button)
        self.collection_box.setVisible(False)
        layout.addWidget(self.collection_box)

        buttons = QHBoxLayout()
        self.apply_button = QPushButton("应用修改")
        self.apply_button.clicked.connect(self._apply_changes)
        buttons.addStretch(1)
        buttons.addWidget(self.apply_button)
        layout.addLayout(buttons)
        layout.addStretch(1)
        return box

    def _build_status(self) -> None:
        self.path_label = QLabel("未打开文件")
        self.login_label = QLabel("未登录")
        self.statusBar().addWidget(self.path_label, 1)
        self.statusBar().addPermanentWidget(self.login_label)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        dock = QDockWidget("日志", self)
        dock.setWidget(self.log_view)
        dock.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        dock.setMinimumHeight(100)
        dock.setMaximumHeight(190)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.resizeDocks([dock], [150], Qt.Orientation.Vertical)
        self.log_dock = dock

    # ------------------------------------------------------------------ 文档
    def _set_document(self, doc: LibraryDocument) -> None:
        self.undo_stack.clear()
        self.undo_stack.setClean()
        self._stop_availability()
        self._availability.clear()
        self.doc = doc
        self._sync_preview_asset_root()
        self._current_id = None
        self._rebuild_tree(select_id=doc.root.get("id"))
        self._refresh_title()
        self.path_label.setText(str(doc.path) if doc.path else "未保存的新配置")
        issues = doc.validate()
        if issues:
            self._log(f"配置存在 {len(issues)} 个问题，导出前请先修复。")
            for issue in issues[:10]:
                self._log(f"  {issue.render()}")
        else:
            self._log("配置校验通过")
        self._update_actions()

    def _current_flavor(self) -> str | None:
        """当前配置所属的 flavor（libraries/<flavor>/config.json -> flavor）。"""
        if self.doc is None or self.doc.path is None:
            return None
        parent = Path(self.doc.path).parent
        if parent.parent is not None and parent.parent.name == "libraries":
            return parent.name
        return None

    def _sync_preview_asset_root(self) -> None:
        # asset_path 现在按 `asset://assets/<flavor>/...` 全局解析到
        # libraries/<flavor>/covers/，预览不再需要单独的资产根目录。
        self.preview.set_asset_root(REPO_ROOT if self.doc is not None else None)

    def _on_clean_changed(self, clean: bool) -> None:
        self._refresh_title()

    def _after_command(self, select_id: str | None = None) -> None:
        self._sync_tree(select_id=select_id)
        self._refresh_title()
        self._update_actions()

    def _selected_ids(self) -> list[str]:
        result: list[str] = []
        for item in self.tree.selectedItems():
            value = item.data(0, Qt.ItemDataRole.UserRole)
            if value is not None:
                result.append(str(value))
        return result

    def _refresh_title(self) -> None:
        suffix = ""
        if self.doc is not None:
            self.doc.dirty = not self.undo_stack.isClean()
            if self.doc.dirty:
                suffix = " *"
        name = "BiliManager"
        if self.doc is not None and self.doc.path:
            name = f"BiliManager - {self.doc.path.name}"
        self.setWindowTitle(f"{name}{suffix}")

    def _rebuild_tree(self, select_id: str | None = None) -> None:
        self.tree.clear()
        if self.doc is None:
            return
        root_item = self._make_tree_item(self.doc.root, "album")
        self.tree.addTopLevelItem(root_item)
        self._populate_children(root_item, self.doc.root)
        self._restore_expanded_state()
        if select_id:
            self._select_node(select_id)
            self._expand_ancestors(self.tree.currentItem())

    def _expanded_node_ids(self) -> list[str]:
        result: list[str] = []
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            item = iterator.value()
            if item.isExpanded():
                node_id = item.data(0, Qt.ItemDataRole.UserRole)
                if node_id:
                    result.append(str(node_id))
            iterator += 1
        return result

    def _persist_tree_expanded(self) -> None:
        if self.doc is None or self.doc.path is None:
            return
        save_tree_expanded(self.doc.path, self._expanded_node_ids())

    def _restore_expanded_state(self) -> None:
        root_item = self.tree.topLevelItem(0)
        if root_item is not None:
            root_item.setExpanded(True)
        saved: set[str] = set()
        if self.doc is not None and self.doc.path is not None:
            saved = set(tree_expanded(self.doc.path))
        if not saved:
            self.tree.expandToDepth(2)
            return
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            item = iterator.value()
            node_id = item.data(0, Qt.ItemDataRole.UserRole)
            if node_id and str(node_id) in saved:
                item.setExpanded(True)
            iterator += 1

    def _populate_children(self, parent_item: QTreeWidgetItem, album: dict[str, Any]) -> None:
        for child in album.get("albums") or []:
            item = self._make_tree_item(child, "album")
            parent_item.addChild(item)
            self._populate_children(item, child)
        if (album.get("source") or {}).get("kind") in ("collection", "videoGroup"):
            # 合集 / 视频组只显示一行，内容在属性栏/预览里看。
            return
        for entry in album.get("items") or []:
            parent_item.addChild(self._make_tree_item(entry, "item"))

    def _make_tree_item(self, node: dict[str, Any], kind: str) -> QTreeWidgetItem:
        tree_item = QTreeWidgetItem(["", "", "", ""])
        self._apply_tree_item(tree_item, node, kind)
        return tree_item

    def _apply_tree_item(self, tree_item: QTreeWidgetItem, node: dict[str, Any], kind: str) -> None:
        cover = str(node.get("cover") or "")
        source_kind = (node.get("source") or {}).get("kind")
        is_collection = kind == "album" and source_kind == "collection"
        is_video_group = kind == "album" and source_kind == "videoGroup"
        link = node.get("link")
        is_link = kind == "album" and isinstance(link, dict) and bool(link.get("target"))
        if kind == "album":
            if is_link:
                icon = self._cover_icon(cover) or self.style().standardIcon(
                    QStyle.StandardPixmap.SP_DirLinkIcon
                )
            elif is_collection:
                icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DirLinkIcon)
            elif is_video_group:
                icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogListView)
            else:
                icon = self._cover_icon(cover) or self.style().standardIcon(
                    QStyle.StandardPixmap.SP_DirIcon
                )
            if node.get("id") == "root":
                status = "—"
            else:
                status = "有" if cover else "无"
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
            status = "自动" if cover else "无"

        raw_title = str(node.get("title", "未命名"))
        title = str(node.get("displayName") or raw_title)
        is_local_video = kind == "item" and bool(node.get("localVideo"))
        display_title = f"[本地] {title}" if is_local_video else title
        avail, avail_tip, avail_color = self._availability_view(str(node.get("id") or ""), kind, node)
        tree_item.setText(0, display_title)
        tree_item.setText(1, self._link_summary(node) if is_link else self._node_summary(node, kind))
        tree_item.setText(2, status)
        tree_item.setText(3, avail)
        tree_item.setToolTip(0, raw_title if display_title != raw_title else "")
        tree_item.setIcon(0, icon)
        if is_local_video:
            tree_item.setForeground(0, QBrush(QColor("#0a7d32")))
        tree_item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
        tree_item.setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)
        tree_item.setToolTip(3, avail_tip or "")
        tree_item.setForeground(3, QBrush(QColor(avail_color)) if avail_color else QBrush())
        tree_item.setToolTip(
            2,
            cover
            or ("视频封面由 B 站自动获取" if kind == "item" else "未设置封面"),
        )
        tree_item.setData(0, Qt.ItemDataRole.UserRole, node.get("id"))
        tree_item.setData(0, Qt.ItemDataRole.UserRole + 1, kind)
        tree_item.setData(
            0,
            Qt.ItemDataRole.UserRole + 2,
            "collection" if is_collection else ("videoGroup" if is_video_group else kind),
        )
        if is_link:
            tree_item.setForeground(0, QBrush(QColor("#2E7D32")))  # 连接：绿色
        elif kind == "album" and not (node.get("albums") or node.get("items")):
            tree_item.setForeground(0, QBrush(QColor(Qt.GlobalColor.gray)))
        else:
            tree_item.setForeground(0, QBrush())

    def _link_target(self, node: dict[str, Any]) -> dict[str, Any] | None:
        link = node.get("link")
        if not isinstance(link, dict) or self.doc is None:
            return None
        target_id = link.get("target")
        if not target_id:
            return None
        found = self.doc.find(str(target_id))
        if found is None or found[2] != "album":
            return None
        return found[0]

    def _link_summary(self, node: dict[str, Any]) -> str:
        link = node.get("link") or {}
        target = self._link_target(node)
        target_title = (
            str(target.get("displayName") or target.get("title") or "")
            if target
            else str(link.get("target") or "")
        )
        has_children = bool(target and (target.get("albums") or target.get("items")))
        return f"→ {target_title}" + (" ▸" if has_children else "")

    def _jump_to_link_target(self, node_id: str | None = None) -> None:
        """跳转到当前（或指定）节点的连接目标：展开祖先、滚动进视窗并选中。"""
        if self.doc is None:
            return
        nid = node_id or self._current_id
        if not nid:
            return
        found = self.doc.find(nid)
        if found is None:
            return
        target = self._link_target(found[0])
        if target is None:
            QMessageBox.information(self, "无法跳转", "连接目标不存在。")
            return
        target_id = str(target.get("id"))
        tree_item = self._find_tree_item(target_id)
        if tree_item is None:
            QMessageBox.information(self, "无法跳转", "目标节点不在当前树中。")
            return
        self._expand_ancestors(tree_item)
        self.tree.scrollToItem(tree_item)
        self.tree.setCurrentItem(tree_item)
        self._select_node(target_id)

    def _sync_tree(self, select_id: str | None = None) -> None:
        """按 id 复用树节点，只更新内容；保留展开状态和滚动位置。"""
        if self.doc is None:
            return
        root_item = self.tree.topLevelItem(0)
        if root_item is None:
            self._rebuild_tree(select_id=select_id)
            return
        target = select_id or self._current_id or "root"
        expanded: dict[str, bool] = {}
        pool: dict[str, QTreeWidgetItem] = {}
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            item = iterator.value()
            node_id = item.data(0, Qt.ItemDataRole.UserRole)
            if node_id:
                expanded[str(node_id)] = item.isExpanded()
                if item is not root_item:
                    pool[str(node_id)] = item
            iterator += 1

        scroll = self.tree.verticalScrollBar().value()
        self.tree.blockSignals(True)
        self.tree.setUpdatesEnabled(False)
        try:
            for item in list(pool.values()):
                parent = item.parent()
                if parent is not None:
                    index = parent.indexOfChild(item)
                    if index >= 0:
                        parent.takeChild(index)
            while root_item.childCount():
                root_item.takeChild(0)
            self._apply_tree_item(root_item, self.doc.root, "album")
            root_item.setExpanded(expanded.get("root", root_item.isExpanded()))

            def attach(album: dict[str, Any], parent_item: QTreeWidgetItem) -> None:
                for child in album.get("albums") or []:
                    node_id = str(child.get("id") or "")
                    item = pool.pop(node_id, None) or self._make_tree_item(child, "album")
                    self._apply_tree_item(item, child, "album")
                    parent_item.addChild(item)
                    item.setExpanded(expanded.get(node_id, False))
                    if (child.get("source") or {}).get("kind") in ("collection", "videoGroup"):
                        continue
                    attach(child, item)
                if (album.get("source") or {}).get("kind") in ("collection", "videoGroup"):
                    return
                for entry in album.get("items") or []:
                    node_id = str(entry.get("id") or "")
                    item = pool.pop(node_id, None) or self._make_tree_item(entry, "item")
                    self._apply_tree_item(item, entry, "item")
                    parent_item.addChild(item)

            attach(self.doc.root, root_item)
        finally:
            self.tree.setUpdatesEnabled(True)
            self.tree.blockSignals(False)
        if target:
            self._select_node(target)
        else:
            self.tree.verticalScrollBar().setValue(scroll)
        self._update_actions()

    def _availability_view(
        self, node_id: str, kind: str, node: dict[str, Any]
    ) -> tuple[str, str, str]:
        entry = self._availability.get(node_id)
        if entry:
            state = entry.get("state", "error")
            labels = {
                "checking": "检查中…",
                "ok": "正常",
                "bad": "失效",
                "restricted": "受限",
                "error": "错误",
            }
            colors = {
                "checking": "#1565C0",
                "ok": "#2E7D32",
                "bad": "#C62828",
                "restricted": "#EF6C00",
                "error": "#6A1B9A",
            }
            return (
                labels.get(state, "错误"),
                entry.get("message", ""),
                colors.get(state, "#6A1B9A"),
            )
        source_kind = (node.get("source") or {}).get("kind")
        is_remote = kind == "item" or source_kind in ("collection", "videoGroup", "user")
        if is_remote:
            return "未检查", "尚未检查可用性", "#9E9E9E"
        return "—", "", ""

    def _availability_targets(self, node_id: str | None = None) -> list[tuple[str, str, dict[str, Any]]]:
        if self.doc is None:
            return []
        targets: list[tuple[str, str, dict[str, Any]]] = []

        def collect(album: dict[str, Any]) -> None:
            source = album.get("source") or {}
            if source.get("kind") == "collection":
                targets.append((str(album.get("id")), "collection", album))
                return
            if source.get("kind") == "user":
                targets.append((str(album.get("id")), "user", album))
                return
            if source.get("kind") == "videoGroup":
                targets.append((str(album.get("id")), "videoGroup", album))
                return
            for item in album.get("items") or []:
                if str(item.get("kind") or "video") == "video":
                    targets.append((str(item.get("id")), "video", item))
            for child in album.get("albums") or []:
                collect(child)

        if node_id is None or node_id == "root":
            collect(self.doc.root)
        else:
            found = self.doc.find(node_id)
            if found is not None and found[2] == "album":
                collect(found[0])
        return targets

    def _availability_cache_path(self) -> Path | None:
        if self.doc is None:
            return None
        flavor = self._current_flavor()
        base = cache_root() / flavor if flavor else cache_root()
        if flavor:
            return base / "availability.json"
        return base / f"availability-{self.doc.path.stem}.json" if self.doc.path else base / "availability.json"

    def _load_availability_cache(self) -> dict[str, dict[str, str]]:
        path = self._availability_cache_path()
        if path is None or not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (ValueError, OSError):
            return {}

    def _save_availability_cache(self, results: dict[str, dict[str, str]]) -> None:
        path = self._availability_cache_path()
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _check_availability(self, node_id: str | None = None) -> None:
        if self.doc is None:
            return
        worker = self._availability_worker
        if worker is not None and worker.isRunning():
            return
        cached = self._load_availability_cache()
        targets = self._availability_targets(node_id)
        if not targets:
            QMessageBox.information(self, "没有可检查项", "这个范围内没有视频或合集。")
            return
        # 断点续跑：跳过已有缓存结果的节点，只查没查过的
        pending = [(n, k, p) for n, k, p in targets if n not in cached]
        if not pending:
            QMessageBox.information(
                self, "已全部检查", "范围内所有项都有缓存结果，无需重复检查。"
            )
            return
        skipped = len(targets) - len(pending)
        self._availability = {
            node_id: dict(cached[node_id])
            for node_id, _k, _p in targets
            if node_id in cached
        }
        for node_id, _k, _p in pending:
            self._availability[node_id] = {"state": "checking", "message": ""}
        self._availability_total = len(targets)
        self._availability_done = skipped
        self._sync_tree(select_id=self._current_id or "root")
        self.statusBar().showMessage(
            f"正在检查可用性 {self._availability_done}/{self._availability_total}…"
        )
        self._log(
            f"开始检查可用性：共 {self._availability_total} 项，"
            f"跳过缓存 {skipped}，待查 {len(pending)}"
        )

        settings = app_settings()
        delay = float(settings.get("availabilityDelay", 0.3))
        batch_size = int(settings.get("availabilityBatchSize", 150))
        batch_cooldown = float(settings.get("availabilityBatchCooldown", 90))
        long_pause = float(settings.get("availabilityLongPause", 600))
        worker = AvailabilityWorker(
            pending,
            dict(self.client.cookies),
            delay=delay,
            batch_size=batch_size,
            batch_cooldown=batch_cooldown,
            long_pause=long_pause,
        )
        worker.progress.connect(
            lambda node_id, state, message, w=worker: self._on_availability_progress(
                w, node_id, state, message
            )
        )
        worker.pausing.connect(self._on_availability_pausing)
        worker.finished_all.connect(
            lambda ok, bad, error, w=worker: self._on_availability_finished(w, ok, bad, error)
        )
        worker.finished.connect(worker.deleteLater)
        self._availability_worker = worker
        self.act_check_availability.setEnabled(False)
        worker.start()

    def _on_availability_pausing(self, reason: str) -> None:
        self.statusBar().showMessage(f"可用性检查：{reason}…")

    def _on_availability_progress(
        self,
        worker: AvailabilityWorker,
        node_id: str,
        state: str,
        message: str,
    ) -> None:
        if worker is not self._availability_worker:
            return
        self._availability[node_id] = {"state": state, "message": message}
        self._update_availability_item(node_id)
        self._availability_done += 1
        if self._availability_total:
            self.statusBar().showMessage(
                f"正在检查可用性 {self._availability_done}/{self._availability_total}…"
            )
        # 定期保存断点（每 50 项），中途退出/崩溃后可续跑
        if self._availability_done % 50 == 0:
            self._save_availability_cache(self._availability)

    def _on_availability_finished(
        self,
        worker: AvailabilityWorker,
        ok: int,
        bad: int,
        error: int,
    ) -> None:
        if worker is not self._availability_worker:
            return
        self._availability_worker = None
        self.act_check_availability.setEnabled(self.doc is not None)
        self._compute_directory_availability()
        self._sync_tree(select_id=self._current_id or "root")
        self._save_availability_cache(self._availability)
        self.statusBar().clearMessage()
        self._log(f"可用性检查完成：正常 {ok}，失效/受限 {bad}，错误 {error}")

    def _dir_availability_message(self, states: list[str]) -> str:
        counts = {"bad": 0, "restricted": 0, "error": 0}
        for state in states:
            if state in counts:
                counts[state] += 1
        parts = []
        for key, label in (("bad", "失效"), ("restricted", "受限"), ("error", "错误")):
            if counts[key]:
                parts.append(f"{counts[key]} {label}")
        return "子项：" + " / ".join(parts) if parts else "全部正常"

    def _compute_directory_availability(self) -> None:
        """由下而上汇总目录可用性：普通目录取其子树最差状态，错误向上传导。"""
        if self.doc is None:
            return
        priority = {"error": 3, "bad": 2, "restricted": 1, "ok": 0}

        def worst_of(states: list[str]) -> str | None:
            return max(states, key=lambda s: priority.get(s, -1)) if states else None

        def compute(album: dict[str, Any]) -> str | None:
            states: list[str] = []
            for child in album.get("albums") or []:
                child_state = compute(child)
                if child_state:
                    states.append(child_state)
            for item in album.get("items") or []:
                state = self._availability.get(str(item.get("id")), {}).get("state")
                if state and state != "checking":
                    states.append(state)
            source_kind = (album.get("source") or {}).get("kind")
            album_id = str(album.get("id"))
            if source_kind in ("collection", "videoGroup"):
                self_state = self._availability.get(album_id, {}).get("state")
                if self_state and self_state != "checking":
                    states.append(self_state)
                return worst_of(states) or "ok"
            worst = worst_of(states)
            if worst:
                self._availability[album_id] = {
                    "state": worst,
                    "message": self._dir_availability_message(states),
                }
                return worst
            return None

        compute(self.doc.root)

    def _update_availability_item(self, node_id: str) -> None:
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            item = iterator.value()
            if item.data(0, Qt.ItemDataRole.UserRole) == node_id:
                node = self._find_node_dict(node_id)
                if node is None:
                    return
                kind = "item" if item.data(0, Qt.ItemDataRole.UserRole + 1) == "item" else "album"
                label, tip, color = self._availability_view(node_id, kind, node)
                item.setText(3, label)
                item.setToolTip(3, tip)
                if color:
                    item.setForeground(3, QBrush(QColor(color)))
                return
            iterator += 1

    def _find_node_dict(self, node_id: str) -> dict[str, Any] | None:
        if self.doc is None:
            return None
        found = self.doc.find(node_id)
        return found[0] if found else None

    def _clear_availability(self) -> None:
        self._stop_availability()
        self._availability.clear()
        # 同时清除断点缓存
        path = self._availability_cache_path()
        if path is not None:
            path.unlink(missing_ok=True)
        self._sync_tree(select_id=self._current_id)
        self.act_check_availability.setEnabled(self.doc is not None)
        self._log("已清除可用性结果")

    def _stop_availability(self) -> None:
        worker = self._availability_worker
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            worker.wait(1500)
        self._availability_worker = None

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            dialog.apply()
            self._log("设置已保存")

    def _cover_icon(self, cover: str) -> QIcon | None:
        path = asset_path(cover) if cover else None
        if path is None or not path.is_file():
            return None
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return None
        return QIcon(
            pixmap.scaled(
                48,
                27,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _count_videos(self, node: dict[str, Any]) -> int:
        """由下而上累计视频数量：合集取 x-total，视频组取 source.pages，目录取直接视频 + 子目录累计。"""
        source = node.get("source") or {}
        kind = source.get("kind")
        if kind == "collection":
            total = node.get("x-total")
            return total if isinstance(total, int) else 0
        if kind == "videoGroup":
            pages = source.get("pages")
            return pages if isinstance(pages, int) else 0
        total = len(node.get("items") or [])
        for child in node.get("albums") or []:
            total += self._count_videos(child)
        return total

    def _node_summary(self, node: dict[str, Any], kind: str) -> str:
        if kind == "album":
            source_kind = (node.get("source") or {}).get("kind")
            if source_kind == "collection":
                total = node.get("x-total")
                return f"{total} 个视频" if isinstance(total, int) else "合集"
            if source_kind == "videoGroup":
                pages = (node.get("source") or {}).get("pages")
                return f"{pages} 个分P" if isinstance(pages, int) else "视频组"
            subdirs = 0
            colls = 0
            groups = 0
            for child in node.get("albums") or []:
                ck = (child.get("source") or {}).get("kind")
                if ck == "collection":
                    colls += 1
                elif ck == "videoGroup":
                    groups += 1
                else:
                    subdirs += 1
            total = self._count_videos(node)
            parts = []
            if subdirs:
                parts.append(f"{subdirs} 目录")
            if colls:
                parts.append(f"{colls} 合集")
            if groups:
                parts.append(f"{groups} 视频组")
            if total:
                parts.append(f"{total} 视频")
            return " · ".join(parts) if parts else ""
        if node.get("localVideo"):
            duration = node.get("durationSeconds")
            return f"本地 · {node['localVideo']}" + (f" · {duration}s" if duration else "")
        target = node.get("bvid") or node.get("epId") or node.get("roomId") or ""
        duration = node.get("durationSeconds")
        return f"{target}" + (f" · {duration}s" if duration else "")

    def _select_node(self, node_id: str) -> None:
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            tree_item = iterator.value()
            if tree_item.data(0, Qt.ItemDataRole.UserRole) == node_id:
                self.tree.setCurrentItem(tree_item)
                self.tree.scrollToItem(tree_item)
                return
            iterator += 1
        root = self.tree.topLevelItem(0)
        if root is not None:
            self.tree.setCurrentItem(root)

    def _expand_ancestors(self, item: QTreeWidgetItem | None) -> None:
        if item is None:
            return
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()

    def _find_tree_item(self, node_id: str) -> QTreeWidgetItem | None:
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            tree_item = iterator.value()
            if tree_item.data(0, Qt.ItemDataRole.UserRole) == node_id:
                return tree_item
            iterator += 1
        return None

    def _set_expanded_recursive(self, item: QTreeWidgetItem, expand: bool) -> None:
        item.setExpanded(expand)
        for i in range(item.childCount()):
            self._set_expanded_recursive(item.child(i), expand)

    def _expand_all(self, node_id: str) -> None:
        item = self._find_tree_item(node_id)
        if item is not None:
            self._set_expanded_recursive(item, True)

    def _collapse_all(self, node_id: str) -> None:
        item = self._find_tree_item(node_id)
        if item is not None:
            self._set_expanded_recursive(item, False)

    def _expand_path(self, item: QTreeWidgetItem) -> None:
        """展开 item 到根的整条路径（含 item 自身，若有子节点）。"""
        current: QTreeWidgetItem | None = item
        while current is not None:
            if current.childCount() > 0:
                current.setExpanded(True)
            current = current.parent()

    def _on_search_text_changed(self, text: str) -> None:
        """按标题/名称搜索：选中匹配项、收起无关分支、展开匹配路径。"""
        query = text.strip().lower()
        if not query:
            self.tree.clearSelection()
            self._restore_expanded_state()
            return
        matches: list[QTreeWidgetItem] = []
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value() is not None:
            item = iterator.value()
            if query in (item.text(0) or "").lower():
                matches.append(item)
            iterator += 1
        # 先收起所有，再展开匹配项的路径
        root_item = self.tree.topLevelItem(0)
        if root_item is not None:
            self._set_expanded_recursive(root_item, False)
        for item in matches:
            self._expand_path(item)
        self.tree.clearSelection()
        for item in matches:
            item.setSelected(True)
        if matches:
            self.tree.setCurrentItem(
                matches[0], 0, QItemSelectionModel.SelectionFlag.NoUpdate
            )
            self.tree.scrollToItem(matches[0])

    def _prompt_set_link(self, node_id: str) -> None:
        """设为连接：弹窗选择目标目录，写入 link.target。"""
        if self.doc is None:
            return
        found = self.doc.find(node_id)
        if found is None or found[2] != "album":
            return
        node = found[0]
        choices: list[tuple[str, str]] = []

        def walk(album: dict[str, Any], path: str = "") -> None:
            for child in album.get("albums") or []:
                title = str(child.get("displayName") or child.get("title") or "未命名")
                p = f"{path}/{title}" if path else title
                if child.get("id") == node_id:
                    continue  # 跳过自己（含子孙）
                link = child.get("link")
                if not (isinstance(link, dict) and (link or {}).get("target")):
                    choices.append((p, str(child.get("id"))))
                walk(child, p)

        walk(self.doc.root)
        if not choices:
            QMessageBox.information(self, "无法设置连接", "没有可选的目标目录。")
            return
        labels = [c[0] for c in choices]
        selected, ok = QInputDialog.getItem(self, "设为连接", "选择目标目录：", labels, 0, False)
        if not ok or not selected:
            return
        target_id = choices[labels.index(selected)][1]
        node["link"] = {"target": target_id}
        node["albums"] = []
        node["items"] = []
        self.doc.touch()
        self._after_command(select_id=node_id)

    def _clear_link(self, node_id: str) -> None:
        if self.doc is None:
            return
        found = self.doc.find(node_id)
        if found is None:
            return
        node = found[0]
        node.pop("link", None)
        self.doc.touch()
        self._after_command(select_id=node_id)

    def _load_collection_content(
        self, album: dict[str, Any], items: list[dict[str, Any]] | None = None
    ) -> None:
        items = items if items is not None else (album.get("items") or [])
        self.collection_list.clear()
        if items:
            self.collection_box.setTitle(f"合集内容（{len(items)}）")
            for index, item in enumerate(items, start=1):
                duration = format_duration(item.get("durationSeconds"))
                suffix = f"    · {duration}" if duration else ""
                item_title = str(item.get("displayName") or item.get("title") or "")
                entry = QListWidgetItem(f"{index}. {item_title}{suffix}")
                entry.setToolTip(str(item.get("bvid") or ""))
                self.collection_list.addItem(entry)
        else:
            self.collection_box.setTitle("合集内容（未加载）")
            entry = QListWidgetItem("点击下方「加载合集内容」按钮从 B 站拉取")
            entry.setFlags(Qt.ItemFlag.NoItemFlags)
            self.collection_list.addItem(entry)

    def _show_collection_content(self, node_id: str, album: dict[str, Any]) -> None:
        items = self._collection_cache.get(node_id)
        if items is None:
            self._collection_album = album
            self._collection_items = []
            self._load_collection_content(album, None)
            self.preview.show_collection(album, None)
            return
        self._collection_album = album
        self._collection_items = items
        self._load_collection_content(album, items)
        self.preview.show_collection(album, items)

    def _fetch_collection_content(self, node_id: str, album: dict[str, Any]) -> None:
        source = album.get("source") or {}
        kind = source.get("kind")
        mid = int(source.get("mid") or 0)
        if kind == "user":
            if not mid:
                return
            fetch = lambda: self.client.fetch_user_videos_all(mid)  # noqa: E731
        else:
            season_id = int(source.get("seasonId") or 0)
            series_id = int(source.get("seriesId") or 0)
            if not mid or (not season_id and not series_id):
                return
            if series_id:
                fetch = lambda: self.client.fetch_series(mid, series_id)  # noqa: E731
            else:
                fetch = lambda: self.client.fetch_collection(mid, season_id)  # noqa: E731
        self._run_task(
            fetch,
            lambda result: self._on_collection_content_loaded(node_id, album, result),
            self._on_collection_content_error,
        )

    def _load_collection_now(self, node_id: str) -> None:
        if self.doc is None:
            return
        found = self.doc.find(node_id)
        if found is None or found[2] != "album":
            return
        album = found[0]
        source_kind = (album.get("source") or {}).get("kind")
        if source_kind == "videoGroup":
            self._load_video_group_now(node_id, album)
            return
        if source_kind not in ("collection", "user"):
            return
        self._collection_cache.pop(node_id, None)
        self._load_collection_content(album, None)
        self.preview.show_collection(album, None)
        self.statusBar().showMessage("正在加载内容…")
        self._fetch_collection_content(node_id, album)

    def _load_video_group_now(self, node_id: str, album: dict[str, Any]) -> None:
        bvid = (album.get("source") or {}).get("bvid")
        if not bvid:
            return
        self.statusBar().showMessage("正在加载视频组分P…")
        self._run_task(
            lambda: self.client.video_info(str(bvid)),
            lambda info: self._on_video_group_loaded(node_id, album, info),
            self._on_collection_content_error,
        )

    def _on_video_group_loaded(
        self, node_id: str, album: dict[str, Any], info: dict[str, Any]
    ) -> None:
        if node_id != self._current_id:
            return
        self.statusBar().clearMessage()
        pages = info.get("pages") or []
        group_title = str(
            info.get("baseTitle") or info.get("title") or album.get("title") or "视频组"
        )
        parts = [self._page_payload(info, page) for page in pages]
        self.preview.show_collection_parts(group_title, parts)

    def _on_collection_load_clicked(self) -> None:
        if self._current_id:
            self._load_collection_now(self._current_id)

    def _on_tree_item_double_clicked(self, item, _column: int) -> None:
        node_id = item.data(0, Qt.ItemDataRole.UserRole)
        if node_id:
            self._load_collection_now(str(node_id))

    def _on_collection_content_loaded(self, node_id: str, album: dict[str, Any], result: dict[str, Any]) -> None:
        if node_id != self._current_id:
            return
        items = result.get("items") or []
        self._collection_cache[node_id] = items
        self._collection_album = album
        self._collection_items = items
        self._load_collection_content(album, items)
        self.preview.show_collection(album, items)

    def _on_collection_item_activated(self, item: dict[str, Any]) -> None:
        bvid = item.get("bvid")
        if not bvid:
            return
        self.statusBar().showMessage("正在加载视频组…")
        self._run_task(
            lambda: self.client.video_info(str(bvid)),
            lambda info: self._on_collection_item_view(item, info),
            self._on_collection_content_error,
        )

    def _on_collection_item_view(self, item: dict[str, Any], info: dict[str, Any]) -> None:
        self.statusBar().clearMessage()
        pages = info.get("pages") or []
        if len(pages) > 1:
            group_title = str(info.get("baseTitle") or info.get("title") or item.get("title") or "视频组")
            parts = [self._page_payload(info, page) for page in pages]
            self.preview.show_collection_parts(group_title, parts)
        else:
            self.preview.show_item(self._item_payload(info))

    def _on_collection_back_requested(self) -> None:
        if self._collection_album is not None:
            self.preview.show_collection(self._collection_album, self._collection_items)

    def _on_collection_content_error(self, message: str) -> None:
        self.statusBar().showMessage(f"合集加载失败：{message}", 8000)
        self.collection_box.setTitle("合集内容（加载失败）")
        self.collection_list.clear()
        entry = QListWidgetItem(f"加载失败：{message}")
        entry.setFlags(Qt.ItemFlag.NoItemFlags)
        self.collection_list.addItem(entry)

    def _selected_id(self) -> str | None:
        item = self.tree.currentItem()
        if item is None:
            return None
        value = item.data(0, Qt.ItemDataRole.UserRole)
        return str(value) if value is not None else None

    def _context_menu_labels(self, node_id: str) -> list[str]:
        if self.doc is None:
            return []
        found = self.doc.find(node_id)
        if found is None:
            return []
        node, _parent, kind = found
        if kind == "item":
            return ["删除"]
        labels = [
            "添加目录…",
            "增加单个视频…",
            "添加本地视频…",
            "选择用户视频…",
            "增加单个合集…",
            "增加用户视频…",
            "从合集中添加多个子项…",
        ]
        source_kind = (node.get("source") or {}).get("kind")
        if source_kind == "collection":
            labels.append("刷新合集")
        elif source_kind == "user":
            labels.append("刷新用户视频")
        elif source_kind == "videoGroup":
            labels.append("刷新视频组")
        labels.append("检查可用性")
        if node.get("id") == "root":
            labels.append("重新统计视频数")
            labels.append("展开所有子目录")
            labels.append("收起所有子目录")
            return labels
        labels.append("排序")
        labels.append("展开所有子目录")
        labels.append("收起所有子目录")
        is_link = isinstance(node.get("link"), dict) and bool((node.get("link") or {}).get("target"))
        if is_link:
            labels.append("跳转到连接目标")
            labels.append("删除连接")
        elif source_kind not in ("collection", "videoGroup"):
            labels.append("设为连接…")
        if source_kind not in ("collection", "videoGroup"):
            labels.append("取消圆形封面" if node.get("circularCover") else "设为圆形封面")
        labels.append("删除")
        return labels

    def _show_tree_context_menu(self, pos) -> None:  # noqa: ANN001 - QPoint
        if self.doc is None:
            return
        item = self.tree.itemAt(pos)
        if item is None:
            return
        value = item.data(0, Qt.ItemDataRole.UserRole)
        if value is None:
            return
        node_id = str(value)

        if not item.isSelected():
            self.tree.clearSelection()
            item.setSelected(True)
            self.tree.setCurrentItem(item)

        labels = self._context_menu_labels(node_id)
        if not labels:
            return

        menu = QMenu(self)
        actions: dict[QAction, str] = {}
        for label in labels:
            if label == "删除" and actions:
                menu.addSeparator()
            action = menu.addAction(label)
            actions[action] = label

        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        label = actions.get(chosen)
        if label == "添加目录…":
            self._add_album_to(node_id)
        elif label == "增加单个视频…":
            self._prompt_add_single_video(node_id)
        elif label == "添加本地视频…":
            self._add_local_video(node_id)
        elif label == "选择用户视频…":
            self._prompt_add_user_videos(node_id)
        elif label == "增加单个合集…":
            self._prompt_add_collection(node_id, live=True)
        elif label == "增加用户视频…":
            self._prompt_add_user_videos_node(node_id)
        elif label == "从合集中添加多个子项…":
            self._prompt_add_collection(node_id, live=False)
        elif label == "刷新合集":
            self._refresh_collection(node_id)
        elif label == "刷新用户视频":
            self._refresh_collection(node_id)
        elif label == "刷新视频组":
            self._refresh_video_group(node_id)
        elif label == "检查可用性":
            self._check_availability(node_id)
        elif label == "排序":
            self._sort_children(node_id)
        elif label == "展开所有子目录":
            self._expand_all(node_id)
        elif label == "收起所有子目录":
            self._collapse_all(node_id)
        elif label == "设为连接…":
            self._prompt_set_link(node_id)
        elif label == "跳转到连接目标":
            self._jump_to_link_target(node_id)
        elif label == "删除连接":
            self._clear_link(node_id)
        elif label in ("设为圆形封面", "取消圆形封面"):
            self._set_circular_cover(label == "设为圆形封面")
        elif label == "重新统计视频数":
            self._recount_videos(force=False)
        elif label == "删除":
            self._delete_node()

    def _selected_editable_album_ids(self) -> list[str]:
        result: list[str] = []
        if self.doc is None:
            return result
        for node_id in self._selected_ids():
            found = self.doc.find(node_id)
            if found is None or found[2] != "album":
                continue
            node = found[0]
            if node.get("id") == "root":
                continue
            if (node.get("source") or {}).get("kind") in ("collection", "videoGroup"):
                continue
            result.append(node_id)
        return result

    def _set_circular_cover(self, enabled: bool) -> None:
        if self.doc is None:
            return
        node_ids = self._selected_editable_album_ids()
        if not node_ids:
            return
        for node_id in node_ids:
            found = self.doc.find(node_id)
            if found is None or found[2] != "album":
                continue
            node = found[0]
            if enabled:
                node["circularCover"] = True
            else:
                node.pop("circularCover", None)
        self.doc.touch()
        self._after_command(select_id=self._current_id)

    def _nodes_needing_scan(self, force: bool) -> list[dict[str, Any]]:
        """收集需要统计数量的节点：合集（x-total）和视频组（pages）。"""
        result: list[dict[str, Any]] = []
        if self.doc is None:
            return result

        def walk(node: dict[str, Any]) -> None:
            for child in node.get("albums") or []:
                source = child.get("source") or {}
                kind = source.get("kind")
                if kind == "collection":
                    mid = int(source.get("mid") or 0)
                    season_id = int(source.get("seasonId") or 0)
                    series_id = int(source.get("seriesId") or 0)
                    if mid and (season_id or series_id) and (
                        force or not isinstance(child.get("x-total"), int)
                    ):
                        node: dict[str, Any] = {
                            "id": str(child.get("id")),
                            "kind": "collection",
                            "mid": mid,
                        }
                        if series_id:
                            node["series_id"] = series_id
                        else:
                            node["season_id"] = season_id
                        result.append(node)
                elif kind == "user":
                    mid = int(source.get("mid") or 0)
                    if mid and (force or not isinstance(child.get("x-total"), int)):
                        result.append(
                            {"id": str(child.get("id")), "kind": "user", "mid": mid}
                        )
                elif kind == "videoGroup":
                    bvid = str(source.get("bvid") or "")
                    pages = source.get("pages")
                    if bvid and (force or not (isinstance(pages, int) and pages > 0)):
                        result.append(
                            {"id": str(child.get("id")), "kind": "videoGroup", "bvid": bvid}
                        )
                walk(child)

        walk(self.doc.root)
        return result

    def _fetch_node_counts(self, nodes: list[dict[str, Any]]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for node in nodes:
            try:
                if node["kind"] == "collection":
                    mid = int(node["mid"])
                    series_id = int(node.get("series_id") or 0)
                    if series_id:
                        info = self.client.series_info(mid, series_id)
                    else:
                        info = self.client.collection_info(mid, int(node["season_id"]))
                    total = info.get("total")
                    if isinstance(total, int) and total > 0:
                        counts[str(node["id"])] = total
                elif node["kind"] == "user":
                    info = self.client.user_video_info(int(node["mid"]))
                    total = info.get("total")
                    if isinstance(total, int) and total > 0:
                        counts[str(node["id"])] = total
                else:  # videoGroup
                    info = self.client.video_info(node["bvid"])
                    pages = info.get("pages") or []
                    if isinstance(pages, list) and pages:
                        counts[str(node["id"])] = len(pages)
            except Exception:  # noqa: BLE001 - 单个节点失败不阻塞整体
                continue
        return counts

    def _on_counts_fetched(self, counts: dict[str, int]) -> None:
        if not counts:
            self.statusBar().showMessage("没有需要更新的数量", 5000)
            return
        if self.doc is None:
            return
        for node_id, count in counts.items():
            found = self.doc.find(node_id)
            if found is None or found[2] != "album":
                continue
            node = found[0]
            if (node.get("source") or {}).get("kind") == "videoGroup":
                node.setdefault("source", {})["pages"] = count
            else:
                node["x-total"] = count
        self.doc.touch()
        self._after_command(select_id=self._current_id)
        self._log(f"已重新统计：更新 {len(counts)} 个节点数量")

    def _recount_videos(self, force: bool = False) -> None:
        if self.doc is None:
            return
        nodes = self._nodes_needing_scan(force)
        if not nodes:
            self._log("所有合集/视频组都已有数量缓存，无需联网")
            return
        self.statusBar().showMessage(f"正在统计 {len(nodes)} 个合集/视频组的数量…")
        self._run_task(
            lambda: self._fetch_node_counts(nodes),
            self._on_counts_fetched,
            self._on_collection_content_error,
        )

    def _sort_children(self, node_id: str) -> None:
        if self.doc is None:
            return
        found = self.doc.find(node_id)
        if found is None or found[2] != "album":
            return
        node = found[0]
        before_albums = node.get("albums") or []
        before_items = node.get("items") or []
        after_albums = sorted(
            before_albums, key=lambda n: _natural_sort_key(_node_sort_name(n))
        )
        after_items = sorted(
            before_items, key=lambda n: _natural_sort_key(_node_sort_name(n))
        )
        self.undo_stack.push(
            SortChildrenCommand(
                self,
                node_id,
                before_albums,
                before_items,
                after_albums,
                after_items,
            )
        )

    def _on_selection_changed(self) -> None:
        node_id = self._selected_id()
        self._current_id = node_id
        if self.doc is None or node_id is None:
            self._clear_inspector()
            self._update_actions()
            return
        found = self.doc.find(node_id)
        if found is None:
            return
        node, parent, kind = found
        self.id_value.setText(str(node.get("id", "")))
        self.title_edit.setText(str(node.get("title", "")))
        self.desc_edit.setPlainText(str(node.get("description", "")))
        self.cover_edit.setText(str(node.get("cover", "")))

        is_item = kind == "item"
        is_root = kind == "album" and node.get("id") == "root"
        source_kind = (node.get("source") or {}).get("kind")
        is_collection = kind == "album" and source_kind == "collection"
        is_video_group = kind == "album" and source_kind == "videoGroup"
        is_remote = is_item or is_collection or is_video_group

        self.name_edit.setText(str(node.get("displayName") or ""))
        self.name_edit.setEnabled(is_remote)
        self.title_edit.setReadOnly(is_remote)
        self.desc_edit.setReadOnly(is_remote)
        self.cover_edit.setReadOnly(is_remote or is_root)
        self.cover_browse.setEnabled(
            kind == "album" and not is_root and not is_collection and not is_video_group
        )
        self.cover_clear.setEnabled(
            kind == "album"
            and not is_root
            and not is_collection
            and not is_video_group
            and bool(node.get("cover"))
        )
        self.cover_edit.setPlaceholderText(
            "由 B 站自动获取" if is_remote else "https://… 或点“选择…”导入"
        )
        self.circular_cover.setVisible(
            kind == "album" and not is_root and not is_collection and not is_video_group
        )
        self.circular_cover.setChecked(bool(node.get("circularCover", False)))
        self._current_link = self._node_link(node, kind)
        self.bili_link_row.setVisible(self._current_link is not None)
        self.bili_link_value.setText(self._current_link or "")
        self.bili_open_button.setEnabled(self._current_link is not None)
        is_link = (
            kind == "album"
            and isinstance(node.get("link"), dict)
            and bool((node.get("link") or {}).get("target"))
        )
        link_target = self._link_target(node)
        self.node_link_row.setVisible(is_link)
        if is_link:
            self.node_link_value.setText(
                str(link_target.get("displayName") or link_target.get("title") or "")
                if link_target
                else str((node.get("link") or {}).get("target") or "")
            )
            self.node_link_jump.setEnabled(link_target is not None)
        if (
            is_item
            and str(node.get("kind") or "video") == "video"
            and node.get("cid")
            and not node.get("x-page")
            and " - " in str(node.get("title") or "")
        ):
            self._resolve_page_number(node_id, node)
        self.item_box.setVisible(is_item)
        playback = (self.doc.config.get("playback") or {}) if self.doc is not None else {}
        self.background_audio.setVisible(is_root)
        self.background_audio.setChecked(bool(playback.get("backgroundAudio", False)))
        features = (self.doc.config.get("features") or {}) if self.doc is not None else {}
        self.history_check.setVisible(is_root)
        self.history_check.setChecked(bool(features.get("history", True)))

        self.collection_box.setVisible(is_collection or is_video_group)
        if is_collection or is_video_group:
            self._show_collection_content(node_id, node)
        if is_item:
            self.kind_combo.setCurrentText(str(node.get("kind", "video")))
            self.bvid_edit.setText(str(node.get("bvid", "")))
            self.duration_spin.setValue(int(node.get("durationSeconds") or 0))
            self.up_edit.setText(str(node.get("upName") or ""))
            album = parent
            highlight = node_id
        else:
            album = node
            highlight = None

        if is_item:
            self.preview.show_item(node)
        elif album is not None and not is_collection:
            path = self._album_path(album)
            self.preview.show_album(album, path[:-1])
        self._update_actions()

    def _on_preview_album_activated(self, album_id: str) -> None:
        self._select_node(album_id)
        self._expand_ancestors(self.tree.currentItem())

    def _on_preview_playback_requested(self, item: dict[str, Any]) -> None:
        self.statusBar().showMessage("正在解析预览播放地址…")
        self._run_task(
            lambda: self._resolve_preview_media(item),
            lambda source: self._on_preview_media_ready(item, source),
            self._on_preview_playback_error,
        )

    def _on_preview_media_ready(
        self, item: dict[str, Any], source: dict[str, Any]
    ) -> None:
        self.statusBar().clearMessage()
        self.preview.start_playback(item, source)

    def _on_preview_playback_error(self, message: str) -> None:
        self.statusBar().clearMessage()
        self.preview.show_playback_error(f"预览失败：{message}")

    def _resolve_preview_media(self, item: dict[str, Any]) -> dict[str, Any]:
        kind = str(item.get("kind") or "video")
        if kind != "video":
            raise BiliError("预览暂只支持普通视频")
        local = item.get("localVideo")
        if local:
            flavor = self._current_flavor()
            if not flavor:
                raise BiliError("本地视频需要 flavor 库")
            path = LIBRARIES_DIR / flavor / "assets" / str(local)
            if not path.is_file():
                raise BiliError(f"本地视频不存在：{local}")
            return {"localFile": str(path)}
        bvid = item.get("bvid")
        aid = item.get("aid")
        if not bvid and not aid:
            raise BiliError("缺少 bvid/aid")
        cid = item.get("cid")
        if not cid:
            info = self.client.video_info(str(bvid) if bvid else f"av{aid}")
            cid = int(info.get("cid") or 0)
        if not cid:
            raise BiliError("无法确定分 P（cid）")
        return self.client.fetch_mp4(bvid=bvid, aid=aid, cid=cid, qn=32)

    def _album_path(self, album: dict[str, Any]) -> list[dict[str, Any]]:
        if self.doc is None:
            return [album]
        path: list[dict[str, Any]] = [album]
        current = album
        while True:
            found = self.doc.find(str(current.get("id")))
            if found is None or found[1] is None:
                break
            current = found[1]
            path.append(current)
        path.reverse()
        return path

    def _node_link(self, node: dict[str, Any], kind: str) -> str | None:
        """构造视频/合集节点的 B 站链接；没有可打开的链接时返回 None。"""
        if kind == "item":
            item_kind = str(node.get("kind") or "video")
            if item_kind == "video":
                base = None
                if node.get("bvid"):
                    base = f"https://www.bilibili.com/video/{node['bvid']}"
                elif node.get("aid"):
                    base = f"https://www.bilibili.com/video/av{node['aid']}"
                if base is None:
                    return None
                page = node.get("x-page")
                if isinstance(page, int) and page > 1:
                    return f"{base}?p={page}"
                return base
            elif item_kind == "bangumi" and node.get("epId"):
                return f"https://www.bilibili.com/bangumi/play/ep{node['epId']}"
            elif item_kind == "live" and node.get("roomId"):
                return f"https://live.bilibili.com/{node['roomId']}"
            return None
        source = node.get("source") or {}
        kind = source.get("kind")
        if kind == "videoGroup":
            bvid = source.get("bvid")
            return f"https://www.bilibili.com/video/{bvid}" if bvid else None
        if kind == "user":
            mid = source.get("mid")
            return f"https://space.bilibili.com/{mid}" if mid else None
        if kind != "collection":
            return None
        if source.get("url"):
            return str(source["url"])
        mid = source.get("mid")
        season_id = source.get("seasonId")
        series_id = source.get("seriesId")
        if mid and series_id:
            return f"https://space.bilibili.com/{mid}/lists/{series_id}?type=series"
        if mid and season_id:
            return f"https://space.bilibili.com/{mid}/channel/collectiondetail?sid={season_id}"
        return None

    def _open_node_link(self) -> None:
        if self._current_link:
            QDesktopServices.openUrl(QUrl(self._current_link))

    def _resolve_page_number(self, node_id: str, node: dict[str, Any]) -> None:
        """旧数据缺 x-page：按 cid 从 view 接口反查分 P 序号，补齐 ?p=N。"""
        bvid = node.get("bvid")
        aid = node.get("aid")
        cid = node.get("cid")
        if not cid or (not bvid and not aid):
            return
        ident = str(bvid) if bvid else f"av{aid}"
        key = (ident, int(cid))
        if key in self._page_cache:
            self._apply_resolved_page(node_id, self._page_cache[key])
            return

        def resolve() -> int | None:
            info = self.client.video_info(ident)
            for page in info.get("pages") or []:
                if int(page.get("cid") or 0) == int(cid):
                    return page.get("page")
            return None

        def on_ok(page: int | None) -> None:
            self._page_cache[key] = page
            self._apply_resolved_page(node_id, page)

        self._run_task(resolve, on_ok, lambda _msg: None)

    def _apply_resolved_page(self, node_id: str, page: int | None) -> None:
        if node_id != self._current_id or not isinstance(page, int) or page <= 1:
            return
        base = self._current_link or ""
        if base and "?p=" not in base:
            self._current_link = f"{base}?p={page}"
            self.bili_link_value.setText(self._current_link)

    def _clear_inspector(self) -> None:
        self.id_value.setText("-")
        self.title_edit.clear()
        self.name_edit.clear()
        self.name_edit.setEnabled(False)
        self.desc_edit.clear()
        self.cover_edit.clear()
        self.cover_edit.setReadOnly(True)
        self.cover_browse.setEnabled(False)
        self.cover_clear.setEnabled(False)
        self.circular_cover.setVisible(False)
        self.circular_cover.setChecked(False)
        self.item_box.setVisible(False)
        self.collection_box.setVisible(False)
        self.background_audio.setVisible(False)
        self.history_check.setVisible(False)
        self.collection_list.clear()
        self._current_link = None
        self.bili_link_row.setVisible(False)
        self.bili_link_value.setText("")
        self.bili_open_button.setEnabled(False)
        self.node_link_row.setVisible(False)
        self.node_link_value.setText("")
        self.node_link_jump.setEnabled(False)

    def _browse_cover(self) -> None:
        if self.doc is None or self._current_id is None:
            return
        found = self.doc.find(self._current_id)
        if found is None:
            return
        node, _parent, kind = found
        if (
            kind != "album"
            or node.get("id") == "root"
            or (node.get("source") or {}).get("kind") in ("collection", "videoGroup")
        ):
            return
        flavor = self._current_flavor()
        if flavor:
            start_dir = LIBRARIES_DIR / flavor / "covers"
            start_dir.mkdir(parents=True, exist_ok=True)
        else:
            start_dir = PROJECT_ROOT
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "选择目录封面",
            str(start_dir),
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not filename:
            return
        try:
            ref, _path = import_image(filename, flavor=self._current_flavor() or "misc")
        except AssetError as exc:
            QMessageBox.warning(self, "封面导入失败", str(exc))
            return
        before = copy.deepcopy(node)
        after = copy.deepcopy(node)
        after["cover"] = ref
        self.undo_stack.push(
            EditNodeCommand(self, self._current_id, before, after, "设置封面")
        )
        self._log(f"已设置封面：{node.get('title')} -> {ref}")

    def _clear_cover(self) -> None:
        if self.doc is None or self._current_id is None:
            return
        found = self.doc.find(self._current_id)
        if found is None:
            return
        node, _parent, kind = found
        if (
            kind != "album"
            or node.get("id") == "root"
            or (node.get("source") or {}).get("kind") in ("collection", "videoGroup")
        ):
            return
        before = copy.deepcopy(node)
        after = copy.deepcopy(node)
        after.pop("cover", None)
        self.undo_stack.push(
            EditNodeCommand(self, self._current_id, before, after, "清除封面")
        )
        self._log(f"已清除封面：{node.get('title')}")

    def _clean_assets(self) -> None:
        if self.doc is None:
            return
        unused = unused_assets(self.doc.config, flavor=self._current_flavor() or "misc")
        if not unused:
            QMessageBox.information(self, "没有冗余封面", "covers/ 下没有被配置引用的封面文件。")
            return
        names = "\n".join(path.name for path in unused[:20])
        answer = QMessageBox.question(
            self,
            "清理未使用封面",
            f"以下 {len(unused)} 个文件没有被当前配置引用，是否删除？\n\n{names}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        for path in unused:
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
        self._log(f"已清理 {removed} 个未使用封面文件")

    def _apply_changes(self) -> None:
        if self.doc is None or self._current_id is None:
            return
        found = self.doc.find(self._current_id)
        if found is None:
            return
        node, _parent, kind = found
        before = copy.deepcopy(node)
        after = copy.deepcopy(node)

        is_item = kind == "item"
        source_kind = (node.get("source") or {}).get("kind")
        is_collection = kind == "album" and source_kind == "collection"
        is_video_group = kind == "album" and source_kind == "videoGroup"
        is_remote = is_item or is_collection or is_video_group

        if is_remote:
            name = self.name_edit.text().strip()
            if name:
                after["displayName"] = name
            else:
                after.pop("displayName", None)
        else:
            title = self.title_edit.text().strip()
            if title:
                after["title"] = title
            description = self.desc_edit.toPlainText().strip()
            if description:
                after["description"] = description
            else:
                after.pop("description", None)
            if kind == "album":
                cover = self.cover_edit.text().strip()
                if cover:
                    after["cover"] = cover
                else:
                    after.pop("cover", None)
                if not is_collection and node.get("id") != "root":
                    if self.circular_cover.isChecked():
                        after["circularCover"] = True
                    else:
                        after.pop("circularCover", None)
        is_root = kind == "album" and node.get("id") == "root"
        before_playback = copy.deepcopy(self.doc.config.get("playback") or {})
        after_playback = copy.deepcopy(before_playback)
        if is_root:
            if self.background_audio.isChecked():
                after_playback["backgroundAudio"] = True
            else:
                after_playback.pop("backgroundAudio", None)

        before_features = copy.deepcopy(self.doc.config.get("features") or {})
        after_features = copy.deepcopy(before_features)
        if is_root:
            after_features["history"] = self.history_check.isChecked()

        node_changed = after != before
        playback_changed = after_playback != before_playback
        features_changed = after_features != before_features
        if not (node_changed or playback_changed or features_changed):
            self._log("属性没有变化")
            return
        change_count = sum([node_changed, playback_changed, features_changed])
        if change_count > 1:
            self.undo_stack.beginMacro("修改属性")
            if node_changed:
                self.undo_stack.push(
                    EditNodeCommand(self, self._current_id, before, after, "修改属性")
                )
            if playback_changed:
                self.undo_stack.push(
                    PlaybackSettingsCommand(self, before_playback, after_playback)
                )
            if features_changed:
                self.undo_stack.push(
                    FeatureFlagsCommand(self, before_features, after_features)
                )
            self.undo_stack.endMacro()
        elif node_changed:
            self.undo_stack.push(
                EditNodeCommand(
                    self,
                    self._current_id,
                    before,
                    after,
                    "修改名称" if is_remote else "修改属性",
                )
            )
        elif playback_changed:
            self.undo_stack.push(
                PlaybackSettingsCommand(self, before_playback, after_playback)
            )
        else:
            self.undo_stack.push(
                FeatureFlagsCommand(self, before_features, after_features)
            )

    # ------------------------------------------------------------------ 文件操作
    def _maybe_save(self) -> bool:
        if self.doc is None or self.undo_stack.isClean():
            return True
        answer = QMessageBox.question(
            self,
            "未保存的修改",
            "当前配置有未保存的修改，是否先保存？",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self._save_document()
        return answer == QMessageBox.StandardButton.Discard

    def _new_document(self) -> None:
        if not self._maybe_save():
            return
        self._set_document(LibraryDocument.new())

    def _create_flavor(self) -> None:
        """输入 flavor 名，创建 libraries/<flavor>/（config.json + covers/ + build.ps1）并打开。"""
        if not self._maybe_save():
            return
        name, ok = QInputDialog.getText(
            self, "新建 flavor", "flavor 名称（小写字母/数字/短横线，如 lizi）："
        )
        if not ok:
            return
        name = (name or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            QMessageBox.warning(
                self, "名称无效", "flavor 名称只能由小写字母、数字、短横线组成，且不能以短横线开头。"
            )
            return
        flavor_dir = LIBRARIES_DIR / name
        if flavor_dir.exists():
            QMessageBox.warning(self, "已存在", f"flavor「{name}」已存在：\n{flavor_dir}")
            return
        try:
            flavor_dir.mkdir(parents=True)
            (flavor_dir / "covers").mkdir()
            config = new_config(name)
            config["meta"]["id"] = name
            config["branding"]["appName"] = name
            (flavor_dir / "config.json").write_text(
                json.dumps(config, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            (flavor_dir / "build.ps1").write_text(_BUILD_PS1, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "创建失败", str(exc))
            return
        try:
            self._register_flutter_flavor(name)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Flutter 注册失败",
                f"播放库已创建，但注册 Flutter flavor 失败：\n{exc}\n\n"
                f"可手动在 android/app/build.gradle 的 productFlavors 里加：\n"
                f'    {name} {{\n        dimension "app"\n        applicationIdSuffix ".{name}"\n    }}',
            )
        self._open_path(flavor_dir / "config.json")
        self._log(f"已创建新 flavor：{flavor_dir}")

    def _register_flutter_flavor(self, name: str) -> None:
        """在 Flutter android/app/build.gradle 的 productFlavors + pubspec assets 里注册新 flavor。"""
        self._set_flutter_asset(name, True)
        gradle = REPO_ROOT / "BiliPlayer" / "android" / "app" / "build.gradle"
        text = gradle.read_text(encoding="utf-8")
        lines = text.splitlines()

        start_idx = None
        indent = ""
        for i, line in enumerate(lines):
            if line.strip() == "productFlavors {":
                start_idx = i
                indent = line[: len(line) - len(line.lstrip())]
                break
        if start_idx is None:
            raise OSError("找不到 productFlavors 块")
        if f"{indent}    {name} {{" in text:
            return  # 已注册

        end_idx = None
        for i in range(start_idx + 1, len(lines)):
            if lines[i] == f"{indent}}}":
                end_idx = i
                break
        if end_idx is None:
            raise OSError("找不到 productFlavors 的结束括号")

        block = [
            f"{indent}    {name} {{",
            f'{indent}        dimension "app"',
            f'{indent}        applicationIdSuffix ".{name}"',
            f"{indent}    }}",
        ]
        gradle.write_text(
            "\n".join(lines[:end_idx] + block + lines[end_idx:]) + "\n",
            encoding="utf-8",
        )

    def _unregister_flutter_flavor(self, name: str) -> None:
        """从 Flutter productFlavors 里移除一个 flavor（若存在）。"""
        gradle = REPO_ROOT / "BiliPlayer" / "android" / "app" / "build.gradle"
        text = gradle.read_text(encoding="utf-8")
        lines = text.splitlines()
        out: list[str] = []
        skip = 0
        for line in lines:
            if line.strip() == f"{name} {{":
                skip = 3  # 跳过 name { + dimension + applicationIdSuffix + }
                continue
            if skip:
                skip -= 1
                continue
            out.append(line)
        gradle.write_text("\n".join(out) + "\n", encoding="utf-8")
        self._set_flutter_asset(name, False)

    def _set_flutter_asset(self, name: str, add: bool) -> None:
        """在 pubspec.yaml 的 assets 里添加/移除 `assets/<name>/`（幂等）。"""
        pubspec = REPO_ROOT / "BiliPlayer" / "pubspec.yaml"
        text = pubspec.read_text(encoding="utf-8")
        lines = text.splitlines()
        entry = f"    - assets/{name}/"
        if add:
            if entry in lines:
                return
            idx = None
            for i, line in enumerate(lines):
                if line.startswith("    - assets/"):
                    idx = i
            if idx is None:
                raise OSError("pubspec.yaml 找不到 assets 条目")
            lines.insert(idx + 1, entry)
        else:
            lines = [line for line in lines if line != entry]
        pubspec.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _scan_flavors(self) -> list[str]:
        """扫描 libraries/ 下的 flavor（含 config.json 的目录名）。"""
        if not LIBRARIES_DIR.is_dir():
            return []
        return sorted(
            p.name
            for p in LIBRARIES_DIR.iterdir()
            if p.is_dir() and (p / "config.json").is_file()
        )

    def _open_flavor(self) -> None:
        if not self._maybe_save():
            return
        flavors = self._scan_flavors()
        if not flavors:
            QMessageBox.information(
                self, "没有 flavor", "libraries/ 下还没有 flavor。请先用「新建 flavor…」创建一个。"
            )
            return
        current = self._current_flavor()
        current_idx = flavors.index(current) if current in flavors else 0
        name, ok = QInputDialog.getItem(self, "打开 flavor", "选择 flavor：", flavors, current_idx, False)
        if not ok or not name:
            return
        self._open_path(LIBRARIES_DIR / name / "config.json")

    def _delete_flavor(self) -> None:
        flavors = self._scan_flavors()
        if not flavors:
            QMessageBox.information(self, "没有 flavor", "libraries/ 下没有 flavor 可删除。")
            return
        name, ok = QInputDialog.getItem(self, "删除 flavor", "选择要删除的 flavor：", flavors, 0, False)
        if not ok or not name:
            return
        flavor_dir = LIBRARIES_DIR / name
        answer = QMessageBox.question(
            self,
            "确认删除",
            f"删除 flavor「{name}」？\n\n将删除整个目录：\n{flavor_dir}\n\n（同时从 Flutter productFlavors 里移除）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        is_current = self._current_flavor() == name
        if is_current and not self._maybe_save():
            return
        try:
            shutil.rmtree(flavor_dir)
            self._unregister_flutter_flavor(name)
        except OSError as exc:
            QMessageBox.critical(self, "删除失败", str(exc))
            return
        forget_recent_file(flavor_dir / "config.json")
        self._refresh_recent_menu()
        if is_current:
            self._set_document(LibraryDocument.new())
        self._log(f"已删除 flavor：{flavor_dir}")

    def _rename_flavor(self) -> None:
        flavors = self._scan_flavors()
        if not flavors:
            QMessageBox.information(self, "没有 flavor", "libraries/ 下没有 flavor 可重命名。")
            return
        old, ok = QInputDialog.getItem(self, "重命名 flavor", "选择要重命名的 flavor：", flavors, 0, False)
        if not ok or not old:
            return
        new, ok = QInputDialog.getText(
            self, "重命名 flavor", f"把「{old}」改成（小写字母/数字/短横线）："
        )
        if not ok:
            return
        new = (new or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", new):
            QMessageBox.warning(
                self, "名称无效", "flavor 名称只能由小写字母、数字、短横线组成，且不能以短横线开头。"
            )
            return
        if new == old:
            return
        if (LIBRARIES_DIR / new).exists():
            QMessageBox.warning(self, "已存在", f"flavor「{new}」已存在。")
            return

        old_dir = LIBRARIES_DIR / old
        new_dir = LIBRARIES_DIR / new
        is_current = self._current_flavor() == old
        if is_current and not self._maybe_save():
            return
        try:
            old_dir.rename(new_dir)
            # 更新 config.json 的 meta.id
            config_path = new_dir / "config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config.setdefault("meta", {})["id"] = new
            config_path.write_text(
                json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            self._unregister_flutter_flavor(old)
            self._register_flutter_flavor(new)
        except OSError as exc:
            QMessageBox.critical(self, "重命名失败", str(exc))
            return

        forget_recent_file(old_dir / "config.json")
        remember_recent_file(new_dir / "config.json")
        self._refresh_recent_menu()
        if is_current:
            self.doc.config.setdefault("meta", {})["id"] = new
            self.doc.path = new_dir / "config.json"
            self.path_label.setText(str(self.doc.path))
            self._refresh_title()
        self._log(f"已重命名 flavor：{old} -> {new}")

    def _refresh_recent_menu(self) -> None:
        self.recent_menu.clear()
        files = recent_files()
        if not files:
            placeholder = self.recent_menu.addAction("（暂无最近文件）")
            placeholder.setEnabled(False)
            return
        for path in files:
            action = self.recent_menu.addAction(str(path))
            action.triggered.connect(
                lambda _checked=False, p=path: self._open_recent_file(p)
            )

    def _open_recent_file(self, path: Path) -> None:
        if not self._maybe_save():
            return
        self._open_path(path)

    def _open_path(self, path: Path) -> bool:
        try:
            doc = LibraryDocument.load(path)
        except (DocumentError, OSError) as exc:
            forget_recent_file(path)
            self._refresh_recent_menu()
            QMessageBox.critical(self, "打开失败", f"{path}\n{exc}")
            return False
        self._set_document(doc)
        remember_recent_file(path)
        self._refresh_recent_menu()
        if doc.truncated_titles:
            self._log(f"已自动截断 {doc.truncated_titles} 个超长标题")
        self._log(f"已打开：{path}")
        return True

    def _open_document(self) -> None:
        if not self._maybe_save():
            return
        start_dir = LIBRARIES_DIR if LIBRARIES_DIR.is_dir() else PROJECT_ROOT
        filename, _ = QFileDialog.getOpenFileName(
            self, "打开播放库配置", str(start_dir), "播放库配置 (*.json);;所有文件 (*)"
        )
        if not filename:
            return
        self._open_path(Path(filename))

    def _save_document(self) -> bool:
        if self.doc is None:
            return False
        if self.doc.path is None:
            return self._save_document_as()
        try:
            self.doc.save()
        except (OSError, DocumentError) as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return False
        self.undo_stack.setClean()
        self._refresh_title()
        self.path_label.setText(str(self.doc.path))
        remember_recent_file(self.doc.path)
        self._refresh_recent_menu()
        self._persist_tree_expanded()
        self._log(f"已保存：{self.doc.path}")
        return True

    def _save_snapshot(self) -> None:
        if self.doc is None:
            return
        flavor = self._current_flavor()
        base = cache_root()
        cache = base / flavor if flavor else base
        try:
            path = save_snapshot(self.doc.config, self.doc.path, cache=cache)
        except OSError as exc:
            QMessageBox.critical(self, "快照失败", str(exc))
            return
        issues = self.doc.validate()
        self._log(f"已保存快照：{path}")
        if issues:
            self._log(f"快照包含 {len(issues)} 个校验问题")
        self.statusBar().showMessage(f"快照已保存：{path.name}", 5000)

    def _save_document_as(self) -> bool:
        if self.doc is None:
            return False
        PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
        filename, _ = QFileDialog.getSaveFileName(
            self, "保存播放库配置", str(PUBLISHED_DIR / "library.json"), "播放库配置 (*.json)"
        )
        if not filename:
            return False
        try:
            self.doc.save(filename)
        except (OSError, DocumentError) as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return False
        self.undo_stack.setClean()
        self._refresh_title()
        self.path_label.setText(str(self.doc.path))
        remember_recent_file(self.doc.path)
        self._refresh_recent_menu()
        self._persist_tree_expanded()
        self._log(f"已保存：{self.doc.path}")
        return True

    # ------------------------------------------------------------------ 编辑操作
    def _context_album(self) -> dict[str, Any] | None:
        if self.doc is None:
            return None
        node_id = self._selected_id()
        if node_id is None:
            return self.doc.root
        return self.doc.album_of(node_id) or self.doc.root

    def _add_album(self) -> None:
        if self.doc is None:
            return
        context = self._context_album() or self.doc.root
        self._add_album_to(str(context["id"]))

    def _add_album_to(self, parent_id: str) -> None:
        if self.doc is None:
            return
        if self.doc.album_of(parent_id) is None:
            return
        title, ok = QInputDialog.getText(self, "添加目录", "目录名称：")
        if not ok:
            return
        self.undo_stack.push(AddAlbumCommand(self, parent_id, title))
        self._log(f"已添加目录：{title.strip() or '未命名目录'}")

    def _add_single_video(self) -> None:
        if self.doc is None:
            return
        context = self._context_album() or self.doc.root
        self._prompt_add_single_video(str(context["id"]))

    def _add_local_video(self, parent_id: str) -> None:
        """添加本地视频（mp4）：复制到 libraries/<flavor>/assets/ 并建 localVideo 条目。"""
        if self.doc is None:
            return
        found = self.doc.find(parent_id)
        if found is None or found[2] != "album":
            return
        flavor = self._current_flavor()
        if not flavor:
            QMessageBox.warning(self, "无法添加本地视频", "只有 flavor 库支持本地视频。")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "选择本地视频", str(PROJECT_ROOT), "视频 (*.mp4)"
        )
        if not filename:
            return
        src = Path(filename)
        if src.suffix.lower() != ".mp4":
            QMessageBox.warning(self, "仅支持 mp4", "本地视频仅支持 mp4 格式。")
            return
        dest_dir = LIBRARIES_DIR / flavor / "assets"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        try:
            # 幂等：源与目标相同、或目标已存在且大小一致时跳过复制，避免覆盖被占用的文件
            if dest.resolve() != src.resolve():
                if not dest.exists() or dest.stat().st_size != src.stat().st_size:
                    shutil.copy2(src, dest)
        except OSError as exc:
            QMessageBox.critical(
                self,
                "复制失败",
                f"无法复制到：\n{dest}\n\n{exc}\n\n"
                "如果目标文件正被占用（例如正在预览播放），请先停止播放再重试。",
            )
            return
        payload = self.doc.make_item(
            {"kind": "video", "title": src.stem, "localVideo": src.name}
        )
        self.undo_stack.push(
            AddItemsCommand(self, parent_id, [payload], f"添加本地视频「{src.stem}」")
        )
        self._log(f"已添加本地视频：{src.name}")

    def _prompt_add_single_video(self, parent_id: str) -> None:
        dialog = AddContentDialog(self, mode="video")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        raw = dialog.value()
        if not raw:
            return
        try:
            target = parse_bilibili_url(raw)
        except BiliUrlError as exc:
            QMessageBox.warning(self, "无法识别链接", str(exc))
            return

        if target.kind != "video":
            QMessageBox.warning(
                self, "需要单个视频",
                "这里只接受单个视频；合集请用「增加单个合集」或「从合集中添加多个子项」。",
            )
            return
        self.statusBar().showMessage("正在获取视频信息…")
        self._run_task(
            lambda: self.client.video_info(target.video_id, page=target.page),
            lambda info: self._on_video_info(info, parent_id),
            self._on_video_error,
        )

    def _all_bvids(self) -> set[str]:
        result: set[str] = set()
        if self.doc is None:
            return result

        def walk(node: dict[str, Any]) -> None:
            for item in node.get("items") or []:
                bvid = item.get("bvid")
                if bvid:
                    result.add(str(bvid))
            for child in node.get("albums") or []:
                walk(child)

        walk(self.doc.root)
        return result

    def _prompt_add_user_videos(self, parent_id: str) -> None:
        if self.doc is None:
            return
        dialog = UserVideosDialog(self, self.client, self._all_bvids())
        dialog.itemsToImport.connect(
            lambda items: self._import_user_videos(parent_id, items)
        )
        dialog.exec()

    def _import_user_videos(self, parent_id: str, items: list[dict[str, Any]]) -> None:
        if self.doc is None or not items:
            return
        payloads = [self._item_payload(item) for item in items]
        self.undo_stack.push(
            AddItemsCommand(self, parent_id, payloads, f"导入 {len(payloads)} 个用户视频")
        )
        self._log(f"已导入 {len(payloads)} 个视频")

    def _prompt_add_collection(self, parent_id: str, *, live: bool = True) -> None:
        mode = "collection_live" if live else "collection_flat"
        dialog = AddContentDialog(self, mode=mode)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        raw = dialog.value()
        if not raw:
            return
        try:
            target = parse_bilibili_url(raw)
        except BiliUrlError as exc:
            QMessageBox.warning(self, "无法识别链接", str(exc))
            return
        if target.kind != "collection":
            QMessageBox.warning(
                self, "需要合集链接",
                "这里只接受合集链接；单个视频请用「增加单个视频」。",
            )
            return
        raw_url = raw if raw.lower().startswith("http") else ""
        mid = target.mid
        season_id = target.season_id
        series_id = target.series_id
        if live:
            self.statusBar().showMessage("正在获取合集信息…")
            if series_id:
                fetch = lambda: self.client.series_info(mid, series_id)  # noqa: E731
            else:
                fetch = lambda: self.client.collection_info(mid, season_id)  # noqa: E731
            self._run_task(
                fetch,
                lambda result: self._on_collection_info_loaded(
                    result, parent_id, mid, season_id, series_id, raw_url
                ),
                self._on_video_error,
            )
        else:
            self.statusBar().showMessage("正在下载合集视频列表…")
            if series_id:
                fetch = lambda: self.client.fetch_series(mid, series_id)  # noqa: E731
            else:
                fetch = lambda: self.client.fetch_collection(mid, season_id)  # noqa: E731
            self._run_task(
                fetch,
                lambda result: self._on_collection_loaded(result, parent_id),
                self._on_video_error,
            )

    def _prompt_add_user_videos_node(self, parent_id: str) -> None:
        dialog = AddContentDialog(self, mode="user")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        raw = dialog.value()
        if not raw:
            return
        try:
            target = parse_bilibili_url(raw)
        except BiliUrlError as exc:
            QMessageBox.warning(self, "无法识别链接", str(exc))
            return
        if target.kind != "user":
            QMessageBox.warning(
                self, "需要用户视频链接",
                "这里只接受用户视频链接（list/<mid> 或 space.bilibili.com/<mid>）。",
            )
            return
        raw_url = raw if raw.lower().startswith("http") else ""
        self.statusBar().showMessage("正在获取用户信息…")
        self._run_task(
            lambda: self.client.user_video_info(target.mid),
            lambda result: self._on_user_info_loaded(result, parent_id, target.mid, raw_url),
            self._on_video_error,
        )

    def _on_user_info_loaded(
        self, result: dict[str, Any], parent_id: str, mid: int, source_url: str
    ) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        raw_title = str(result.get("title") or f"用户 {mid}").strip() or f"用户 {mid}"
        title = raw_title[:40]
        existing = self._find_user_album(parent_id, mid)
        if existing is not None:
            self._apply_user_meta(str(existing["id"]), result, source_url)
            self._log(f"用户视频节点已存在，已刷新：{raw_title}")
            return
        album = self.doc.make_album(title)
        album["source"] = {
            "kind": "user",
            "mid": mid,
            "title": raw_title[:80],
            "url": source_url or None,
            "updatedAt": utc_now(),
        }
        album["source"] = {k: v for k, v in album["source"].items() if v is not None}
        album["items"] = []
        total = result.get("total")
        if isinstance(total, int) and total > 0:
            album["x-total"] = total
        self.undo_stack.push(
            AddAlbumWithContentCommand(self, parent_id, album, f"增加用户视频「{title}」")
        )
        self._log(f"已创建用户视频目录「{title}」（内容运行时动态加载）")

    def _find_user_album(self, parent_id: str, mid: int) -> dict[str, Any] | None:
        if self.doc is None:
            return None
        parent = self.doc.album_of(parent_id)
        if parent is None:
            return None
        for child in parent.get("albums", []):
            source = child.get("source") or {}
            if source.get("kind") == "user" and int(source.get("mid") or 0) == mid:
                return child
        return None

    def _user_meta_after(
        self, album: dict[str, Any], result: dict[str, Any], source_url: str | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """计算用户视频节点刷新后的（before, after），不写回、不 push。"""
        before = copy.deepcopy(album)
        after = copy.deepcopy(album)
        source = after.setdefault("source", {})
        source.update({"kind": "user", "updatedAt": utc_now()})
        if result.get("title"):
            source["title"] = str(result["title"])[:80]
            after["title"] = str(result["title"])[:40]
        if source_url:
            source["url"] = source_url
        after["items"] = []
        total = result.get("total")
        if isinstance(total, int) and total > 0:
            after["x-total"] = total
        return before, after

    def _apply_user_meta(
        self, album_id: str, result: dict[str, Any], source_url: str | None = None
    ) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        before, after = self._user_meta_after(found[0], result, source_url)
        if after == before:
            self._log("用户视频信息没有变化")
            return
        self.undo_stack.push(
            EditNodeCommand(self, album_id, before, after, f"刷新用户视频「{after.get('title', '')}」")
        )
        self._log(f"已刷新用户视频信息「{after.get('title', '')}」")

    def _on_collection_sections_loaded(
        self,
        result: dict[str, Any],
        mid: int,
        season_id: int,
        parent_id: str,
    ) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        tabs = result.get("sections") or []
        if len(tabs) <= 1:
            # 无 tab 或只有一个 tab：直接平铺第一层（多P→视频组，单P→单视频）
            self._import_collection_flat(result, parent_id)
            return
        self._import_collection_with_tabs(result, parent_id)

    def _import_collection_flat(
        self, result: dict[str, Any], parent_id: str
    ) -> None:
        if self.doc is None:
            return
        title = str(result.get("title") or "合集")[:40]
        episodes: list[dict[str, Any]] = []
        for tab in result.get("sections") or []:
            episodes.extend(tab.get("episodes") or [])
        if not episodes:
            QMessageBox.information(self, "合集为空", "没有获取到合集内的视频。")
            return
        self.undo_stack.beginMacro(f"从合集平铺子项「{title}」({len(episodes)} 个子项)")
        try:
            for ep in episodes:
                if isinstance(ep.get("x-pages"), int) and ep["x-pages"] > 1:
                    group_album = self._episode_video_group_album(ep)
                    self.undo_stack.push(
                        AddAlbumWithContentCommand(
                            self,
                            parent_id,
                            group_album,
                            f"视频组「{group_album.get('title')}」({ep['x-pages']} 个分P)",
                        )
                    )
                else:
                    payload = self._item_payload(ep)
                    self.undo_stack.push(
                        AddItemsCommand(
                            self,
                            parent_id,
                            [payload],
                            f"「{payload.get('title')}」",
                        )
                    )
        finally:
            self.undo_stack.endMacro()
        self._log(f"已从合集平铺子项「{title}」：{len(episodes)} 个子项")

    def _import_collection_with_tabs(
        self, result: dict[str, Any], parent_id: str
    ) -> None:
        if self.doc is None:
            return
        title = str(result.get("title") or "合集")[:40]
        tabs = result.get("sections") or []
        total = sum(len(tab.get("episodes") or []) for tab in tabs)

        self.undo_stack.beginMacro(f"从合集按 Tab 添加「{title}」({total} 个视频)")
        try:
            collection_cmd = AddAlbumCommand(self, parent_id, title)
            self.undo_stack.push(collection_cmd)
            collection_id = str(collection_cmd.album["id"])
            for tab in tabs:
                tab_title = str(tab.get("title") or "未分组")[:40]
                tab_cmd = AddAlbumCommand(self, collection_id, tab_title)
                self.undo_stack.push(tab_cmd)
                tab_id = str(tab_cmd.album["id"])
                episodes = tab.get("episodes") or []
                single_items: list[dict[str, Any]] = []
                for ep in episodes:
                    if isinstance(ep.get("x-pages"), int) and ep["x-pages"] > 1:
                        group_album = self._episode_video_group_album(ep)
                        self.undo_stack.push(
                            AddAlbumWithContentCommand(
                                self,
                                tab_id,
                                group_album,
                                f"视频组「{group_album.get('title')}」({ep['x-pages']} 个分P)",
                            )
                        )
                    else:
                        single_items.append(self._item_payload(ep))
                if single_items:
                    self.undo_stack.push(
                        AddItemsCommand(
                            self,
                            tab_id,
                            single_items,
                            f"「{tab_title}」{len(single_items)} 个视频",
                        )
                    )
        finally:
            self.undo_stack.endMacro()
        self._log(
            f"已从合集按 Tab 导入「{title}」：{len(tabs)} 个分组，共 {total} 个视频"
        )

    def _on_collection_loaded(self, result: dict[str, Any], parent_id: str) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        items = result.get("items") or []
        if not items:
            QMessageBox.information(self, "合集为空", "没有获取到合集内的视频。")
            return
        title = str(result.get("title") or "合集")
        group_albums = [self._episode_video_group_album(info) for info in items]
        self.undo_stack.push(
            AddAlbumsCommand(
                self,
                parent_id,
                group_albums,
                f"从合集添加多个子项「{title}」({len(group_albums)} 个视频组)",
            )
        )
        self._log(f"已从合集添加子项「{title}」：{len(group_albums)} 个视频组")
        if result.get("truncated"):
            QMessageBox.warning(
                self,
                "合集较大",
                f"仅添加了前 {len(items)} 个视频（当前上限 500）。",
            )

    def _add_single_collection(self) -> None:
        if self.doc is None:
            return
        context = self._context_album() or self.doc.root
        self._prompt_add_collection(str(context["id"]), live=True)

    def _add_collection_items(self) -> None:
        if self.doc is None:
            return
        context = self._context_album() or self.doc.root
        self._prompt_add_collection(str(context["id"]), live=False)

    def _add_videos_batch(self) -> None:
        if self.doc is None:
            return
        context = self._context_album() or self.doc.root
        text, ok = QInputDialog.getMultiLineText(
            self,
            "批量添加视频",
            "每行一个 BV 号 / av 号 / 视频链接：",
        )
        if not ok:
            return
        idents: list[str] = []
        for line in text.splitlines():
            value = line.strip()
            if value and value not in idents:
                idents.append(value)
        if not idents:
            return
        parent_id = str(context["id"])
        self.statusBar().showMessage(f"正在获取 {len(idents)} 个视频信息…")
        self._run_task(
            lambda: self._fetch_video_infos(idents),
            lambda result: self._on_batch_video_infos(result, parent_id),
            self._on_video_error,
        )

    def _fetch_video_infos(self, idents: list[str]) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        errors: list[str] = []
        for ident in idents:
            try:
                items.append(self.client.video_info(ident))
            except BiliError as exc:
                errors.append(f"{ident}: {exc.message}")
        return {"items": items, "errors": errors}

    def _on_tree_drag_debug(self, detail: str) -> None:
        self._log(f"拖放检测：{detail}")

    def _on_tree_drag_entered(self, formats: str) -> None:
        self._log(f"收到拖放数据：formats={formats or '（空）'}")

    def _on_tree_drop_rejected(self, formats: str) -> None:
        self.statusBar().showMessage("拖放数据里没有可识别的 B 站链接", 5000)
        self._log(f"拖放未识别：formats={formats or '（空）'}")

    def _on_tree_nodes_dropped(self, node_ids: list[str], target_id: str) -> None:
        if self.doc is None or not node_ids:
            return
        found_target = self.doc.find(target_id)
        if found_target is None or found_target[2] != "album":
            QMessageBox.warning(self, "不能移动", "目标不是目录。")
            return
        target = found_target[0]
        if (target.get("source") or {}).get("kind") in ("collection", "videoGroup"):
            QMessageBox.warning(
                self,
                "不能移动",
                "合集/视频组节点只显示一行；请拖到普通目录，或用「刷新」。",
            )
            return

        before = copy.deepcopy(self.doc.root)
        after = copy.deepcopy(before)
        nodes: dict[str, dict[str, Any]] = {}
        parents: dict[str, dict[str, Any]] = {}
        kinds: dict[str, str] = {}

        def walk(album: dict[str, Any]) -> None:
            for child in album.get("albums") or []:
                cid = str(child.get("id") or "")
                nodes[cid] = child
                parents[cid] = album
                kinds[cid] = "album"
                walk(child)
            for item in album.get("items") or []:
                iid = str(item.get("id") or "")
                nodes[iid] = item
                parents[iid] = album
                kinds[iid] = "item"

        walk(after)
        target_node = after if target_id == "root" else nodes.get(target_id)
        if target_node is None:
            return

        def ancestors(node_id: str):
            parent = parents.get(node_id)
            while parent is not None:
                yield str(parent.get("id") or "")
                parent = parents.get(str(parent.get("id") or ""))

        selected_set = {str(value) for value in node_ids if str(value) in nodes}
        selected = [
            str(value)
            for value in node_ids
            if str(value) in selected_set
            and not any(str(a) in selected_set for a in ancestors(str(value)))
        ]
        if not selected:
            return
        target_ancestors = set(ancestors(target_id))
        if target_id in selected_set or any(
            target_id == value or value in target_ancestors for value in selected
        ):
            QMessageBox.warning(self, "不能移动", "不能把目录移动到自身或自己的子目录。")
            return

        def remove_from(album: dict[str, Any]) -> None:
            album["albums"] = [
                child for child in album.get("albums") or []
                if str(child.get("id") or "") not in selected_set
            ]
            album["items"] = [
                child for child in album.get("items") or []
                if str(child.get("id") or "") not in selected_set
            ]
            for child in album.get("albums") or []:
                remove_from(child)

        remove_from(after)
        for node_id in selected:
            node = nodes[node_id]
            bucket = "albums" if kinds[node_id] == "album" else "items"
            target_node.setdefault(bucket, []).append(node)

        if after == before:
            self._log("移动没有变化")
            return
        self.undo_stack.push(
            MoveNodesCommand(
                self,
                before,
                after,
                selected[0],
                f"移动 {len(selected)} 个节点",
            )
        )
        self._log(f"已移动 {len(selected)} 个节点")

    def _on_tree_url_dropped(self, url: str, target_id: str) -> None:
        if self.doc is None:
            return
        target_album = self.doc.album_of(target_id)
        if target_album is None:
            return
        if (target_album.get("source") or {}).get("kind") in ("collection", "videoGroup"):
            QMessageBox.information(
                self,
                "不能放入合集/视频组节点",
                "合集/视频组节点只显示一行；请拖到普通目录，或用「刷新」。",
            )
            return
        try:
            target = parse_bilibili_url(url)
        except BiliUrlError as exc:
            QMessageBox.warning(self, "无法识别拖入链接", str(exc))
            return
        if target.kind == "collection":
            raw_url = url if url.lower().startswith("http") else ""
            self.statusBar().showMessage("正在获取拖入合集信息…")
            self._log(f"拖入合集到目录：{target.mid}/{target.series_id or target.season_id} → {target_id}")
            if target.series_id:
                fetch = lambda: self.client.series_info(target.mid, target.series_id)  # noqa: E731
            else:
                fetch = lambda: self.client.collection_info(target.mid, target.season_id)  # noqa: E731
            self._run_task(
                fetch,
                lambda result: self._on_collection_info_loaded(
                    result, target_id, target.mid, target.season_id, target.series_id, raw_url
                ),
                self._on_video_error,
            )
            return
        if target.kind != "video":
            QMessageBox.information(
                self,
                "不支持的拖放类型",
                "拖放支持单个视频或合集链接；番剧/直播请用右键菜单。",
            )
            return
        self.statusBar().showMessage("正在获取拖入视频信息…")
        self._log(f"拖入视频到目录：{target.video_id} → {target_id}")
        self._run_task(
            lambda: self.client.video_info(target.video_id, page=target.page),
            lambda info: self._on_video_info(info, target_id),
            self._on_video_error,
        )

    def _exec_near_cursor(self, box: QMessageBox) -> int:
        """把对话框移动到鼠标附近再 exec（拖放等鼠标操作时更顺手）。"""
        box.adjustSize()
        pos = QCursor.pos()
        x = max(0, pos.x() - box.width() // 2)
        y = max(0, pos.y() + 24)
        box.move(x, y)
        return box.exec()

    def _on_video_info(self, info: dict[str, Any], parent_id: str) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        pages = info.get("pages") or []
        text = "添加视频"
        payloads = [self._item_payload(info)]
        if len(pages) > 1:
            box = QMessageBox(self)
            box.setWindowTitle("视频选集")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(f"该视频包含 {len(pages)} 个分P。要添加哪些？")
            all_button = box.addButton("添加全部分P", QMessageBox.ButtonRole.AcceptRole)
            group_button = box.addButton(
                "作为视频组添加（1 条）", QMessageBox.ButtonRole.ActionRole
            )
            current = int(info.get("page") or 1)
            one_button = box.addButton(f"仅添加 P{current}", QMessageBox.ButtonRole.ActionRole)
            box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            self._exec_near_cursor(box)
            clicked = box.clickedButton()
            if clicked is all_button:
                payloads = [self._page_payload(info, page) for page in pages]
                title = str(info.get("baseTitle") or info.get("title") or "视频选集")
                text = f"添加视频选集「{title}」({len(pages)} 个分P)"
            elif clicked is group_button:
                # 视频组：作为目录（source.kind=videoGroup）添加，一条记录，双击展开分 P
                album = self._video_group_album(info)
                title = str(info.get("baseTitle") or info.get("title") or "视频组")
                try:
                    self.undo_stack.push(
                        AddAlbumWithContentCommand(
                            self,
                            parent_id,
                            album,
                            f"添加视频组「{title}」({len(pages)} 个分P)",
                        )
                    )
                except DocumentError as exc:
                    QMessageBox.warning(self, "添加失败", str(exc))
                    return
                self._log(f"已添加视频组：{title}（{len(pages)} 个分P）")
                return
            elif clicked is one_button:
                payloads = [self._item_payload(info)]
            else:
                return
        try:
            self.undo_stack.push(
                AddItemsCommand(self, parent_id, payloads, text)
            )
        except DocumentError as exc:
            QMessageBox.warning(self, "添加失败", str(exc))
            return
        if len(payloads) > 1:
            self._log(f"已添加视频选集：{len(payloads)} 个分P")
        else:
            self._log(f"已添加视频：{info.get('title') or info.get('bvid')}")

    def _page_payload(self, info: dict[str, Any], page: dict[str, Any]) -> dict[str, Any]:
        clone = dict(info)
        clone["title"] = page.get("title") or info.get("title")
        clone["cid"] = page.get("cid")
        clone["durationSeconds"] = page.get("durationSeconds")
        clone["page"] = page.get("page")
        return self._item_payload(clone)

    def _video_group_album(self, info: dict[str, Any]) -> dict[str, Any]:
        """把多 P 视频作为「视频组」目录：source.kind=videoGroup，分 P 懒加载。"""
        assert self.doc is not None
        pages = info.get("pages") or []
        full_title = str(info.get("baseTitle") or info.get("title") or "视频组")
        album = self.doc.make_album(full_title[:40])  # album.title ≤ 40
        if info.get("cover"):
            album["cover"] = info["cover"]
        album["source"] = {
            "kind": "videoGroup",
            "bvid": str(info.get("bvid") or ""),
            "title": full_title[:80],
            "pages": len(pages),
            "updatedAt": utc_now(),
        }
        album["items"] = []
        return album

    def _episode_video_group_album(self, ep: dict[str, Any]) -> dict[str, Any]:
        """合集里的分集 → 视频组目录（一条记录，不再向下探测分 P）。"""
        assert self.doc is not None
        full_title = str(ep.get("title") or "视频组")
        album = self.doc.make_album(full_title[:40])  # album.title ≤ 40
        if ep.get("cover"):
            album["cover"] = ep["cover"]
        source: dict[str, Any] = {
            "kind": "videoGroup",
            "bvid": str(ep.get("bvid") or ""),
            "title": full_title[:80],
            "updatedAt": utc_now(),
        }
        pages = int(ep.get("x-pages") or 0)
        if pages > 0:
            source["pages"] = pages
        album["source"] = source
        album["items"] = []
        return album

    def _on_batch_video_infos(self, result: dict[str, Any], parent_id: str) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        errors = result.get("errors") or []
        infos = result.get("items") or []
        if errors:
            QMessageBox.warning(
                self,
                "部分视频获取失败",
                "\n".join(errors[:10]),
            )
        if not infos:
            return
        payloads = [self._item_payload(info) for info in infos]
        try:
            self.undo_stack.push(
                AddItemsCommand(
                    self,
                    parent_id,
                    payloads,
                    f"批量添加 {len(payloads)} 个视频",
                )
            )
        except DocumentError as exc:
            QMessageBox.warning(self, "批量添加失败", str(exc))
            return
        self._log(f"已批量添加 {len(payloads)} 个视频")

    def _on_collection_info_loaded(
        self,
        result: dict[str, Any],
        parent_id: str,
        mid: int,
        season_id: int | None,
        series_id: int | None,
        source_url: str,
    ) -> None:
        self.statusBar().clearMessage()
        if self.doc is None:
            return
        raw_title = str(result.get("title") or "合集").strip() or "合集"
        title = raw_title[:40]
        existing = self._find_source_album(parent_id, mid, season_id, series_id)
        if existing is not None:
            self._apply_collection_meta(str(existing["id"]), result, source_url)
            self._log(f"合集已存在，已刷新信息：{raw_title}")
            return

        album = self.doc.make_album(title)
        album["source"] = {
            "kind": "collection",
            "mid": mid,
            "title": raw_title[:80],
            "url": source_url or None,
            "updatedAt": utc_now(),
        }
        if series_id:
            album["source"]["seriesId"] = series_id
        else:
            album["source"]["seasonId"] = season_id
        album["source"] = {key: value for key, value in album["source"].items() if value is not None}
        if result.get("cover"):
            album["cover"] = result["cover"]
        album["items"] = []
        total = result.get("total")
        if isinstance(total, int) and total > 0:
            album["x-total"] = total

        self.undo_stack.push(
            AddAlbumWithContentCommand(
                self,
                parent_id,
                album,
                f"增加单个合集「{title}」",
            )
        )
        self._log(f"已创建合集目录「{title}」（内容运行时动态加载）")

    def _find_source_album(
        self,
        parent_id: str,
        mid: int,
        season_id: int | None,
        series_id: int | None = None,
    ) -> dict[str, Any] | None:
        if self.doc is None:
            return None
        parent = self.doc.album_of(parent_id)
        if parent is None:
            return None
        for child in parent.get("albums", []):
            source = child.get("source") or {}
            if source.get("kind") != "collection":
                continue
            if int(source.get("mid") or 0) != mid:
                continue
            if series_id and int(source.get("seriesId") or 0) == series_id:
                return child
            if not series_id and int(source.get("seasonId") or 0) == season_id:
                return child
        return None

    def _collection_meta_after(
        self,
        album: dict[str, Any],
        result: dict[str, Any],
        source_url: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """计算合集刷新后的节点（before, after），不写回、不 push。"""
        before = copy.deepcopy(album)
        after = copy.deepcopy(album)
        source = after.setdefault("source", {})
        source.update({"kind": "collection", "updatedAt": utc_now()})
        if result.get("title"):
            source["title"] = str(result["title"])[:80]
            after["title"] = str(result["title"])[:40]
        if source_url:
            source["url"] = source_url
        if result.get("cover"):
            after["cover"] = result["cover"]
        after["items"] = []
        total = result.get("total")
        if isinstance(total, int) and total > 0:
            after["x-total"] = total
        return before, after

    def _apply_collection_meta(
        self,
        album_id: str,
        result: dict[str, Any],
        source_url: str | None = None,
    ) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        before, after = self._collection_meta_after(found[0], result, source_url)
        if after == before:
            self._log("合集信息没有变化")
            return
        self.undo_stack.push(
            EditNodeCommand(
                self,
                album_id,
                before,
                after,
                f"刷新合集「{after.get('title', '')}」",
            )
        )
        self._log(f"已刷新合集信息「{after.get('title', '')}」（内容运行时动态加载）")

    def _refresh_all_collections(self) -> None:
        """低速刷新全部合集 + 视频组元数据（数量/标题/封面）。"""
        if self.doc is None:
            return
        worker = self._collection_refresh_worker
        if worker is not None and worker.isRunning():
            return
        targets = self._collection_refresh_targets()
        if not targets:
            QMessageBox.information(self, "没有可刷新项", "这个范围内没有合集或视频组。")
            return
        self._refresh_total = len(targets)
        self._refresh_done = 0
        self.statusBar().showMessage(f"正在刷新合集/分P 0/{self._refresh_total}…")
        self._log(f"开始刷新全部合集/分P：{self._refresh_total} 项")

        settings = app_settings()
        worker = CollectionRefreshWorker(
            targets,
            dict(self.client.cookies),
            delay=float(settings.get("availabilityDelay", 0.3)),
            batch_size=int(settings.get("availabilityBatchSize", 150)),
            batch_cooldown=float(settings.get("availabilityBatchCooldown", 90)),
            long_pause=float(settings.get("availabilityLongPause", 600)),
        )
        worker.result.connect(self._on_collection_refresh_result)
        worker.progress.connect(self._on_collection_refresh_progress)
        worker.pausing.connect(
            lambda reason: self.statusBar().showMessage(f"刷新合集/分P：{reason}…")
        )
        worker.finished_all.connect(self._on_collection_refresh_finished)
        worker.finished.connect(worker.deleteLater)
        self._collection_refresh_worker = worker
        self.act_refresh_all.setEnabled(False)
        worker.start()

    def _collection_refresh_targets(self) -> list[tuple[str, str, dict[str, Any]]]:
        if self.doc is None:
            return []
        targets: list[tuple[str, str, dict[str, Any]]] = []

        def collect(album: dict[str, Any]) -> None:
            source = album.get("source") or {}
            kind = source.get("kind")
            if kind == "collection":
                targets.append((str(album.get("id")), "collection", source))
            elif kind == "user":
                targets.append((str(album.get("id")), "user", source))
            elif kind == "videoGroup":
                targets.append((str(album.get("id")), "videoGroup", source))
            for child in album.get("albums") or []:
                collect(child)

        collect(self.doc.root)
        return targets

    def _on_collection_refresh_result(
        self, album_id: str, kind: str, info: dict[str, Any]
    ) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        album = found[0]
        if kind == "collection":
            before, after = self._collection_meta_after(
                album, info, str((album.get("source") or {}).get("url") or "")
            )
        elif kind == "user":
            before, after = self._user_meta_after(
                album, info, str((album.get("source") or {}).get("url") or "")
            )
        else:
            before, after = self._video_group_meta_after(album, info)
        if after != before:
            # 累积改动，结束时一次性批量提交（避免逐项刷新树卡 UI）
            self._pending_refresh_edits.append((album_id, before, after))
            self._log(self._refresh_change_summary(album_id, kind, before, after))

    def _on_collection_refresh_progress(self, album_id: str, message: str) -> None:
        self._refresh_done += 1
        if self._refresh_total:
            self.statusBar().showMessage(
                f"正在刷新合集/分P {self._refresh_done}/{self._refresh_total}…"
            )
        if message and message != "ok":
            self._log(f"刷新失败：{self._album_title(album_id)} — {message}")

    def _album_title(self, node_id: str) -> str:
        if self.doc is None:
            return node_id
        found = self.doc.find(node_id)
        if found is None:
            return node_id
        return str(found[0].get("title") or found[0].get("displayName") or node_id)

    def _refresh_change_summary(
        self, album_id: str, kind: str, before: dict[str, Any], after: dict[str, Any]
    ) -> str:
        title = str(after.get("title") or before.get("title") or album_id)
        if kind == "collection":
            old = before.get("x-total")
            new = after.get("x-total")
            if old != new:
                return (
                    f"合集「{title}」数量："
                    f"{old if isinstance(old, int) else '?'} → {new if isinstance(new, int) else '?'}"
                )
            return f"合集「{title}」信息已更新"
        old = (before.get("source") or {}).get("pages")
        new = (after.get("source") or {}).get("pages")
        if old != new:
            return f"分P「{title}」分P数：{old if isinstance(old, int) else '?'} → {new if isinstance(new, int) else '?'}"
        return f"分P「{title}」信息已更新"

    def _on_collection_refresh_finished(self, refreshed: int, failed: int) -> None:
        self._collection_refresh_worker = None
        self.act_refresh_all.setEnabled(self.doc is not None)
        if self._pending_refresh_edits:
            self.undo_stack.push(
                BulkEditNodesCommand(
                    self, self._pending_refresh_edits, "刷新全部合集/分P"
                )
            )
            self._pending_refresh_edits = []
        self.statusBar().clearMessage()
        self._log(f"刷新全部合集/分P完成：成功 {refreshed}，失败 {failed}")

    def _refresh_collection(self, album_id: str) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        album = found[0]
        source = album.get("source") or {}
        kind = source.get("kind")
        if kind not in ("collection", "user"):
            return
        mid = int(source.get("mid") or 0)
        if kind == "user":
            if not mid:
                QMessageBox.warning(self, "用户视频信息缺失", "该目录没有有效的 mid。")
                return
            self.statusBar().showMessage("正在刷新用户视频…")
            self._run_task(
                lambda: self.client.user_video_info(mid),
                lambda result: self._apply_user_meta(
                    album_id, result, str(source.get("url") or "")
                ),
                self._on_video_error,
            )
            return
        season_id = int(source.get("seasonId") or 0)
        series_id = int(source.get("seriesId") or 0)
        if not mid or (not season_id and not series_id):
            QMessageBox.warning(self, "合集信息缺失", "该目录没有有效的 mid/seasonId/seriesId。")
            return
        self.statusBar().showMessage("正在刷新合集…")
        if series_id:
            fetch = lambda: self.client.series_info(mid, series_id)  # noqa: E731
        else:
            fetch = lambda: self.client.collection_info(mid, season_id)  # noqa: E731
        self._run_task(
            fetch,
            lambda result: self._apply_collection_meta(
                album_id, result, str(source.get("url") or "")
            ),
            self._on_video_error,
        )

    def _refresh_video_group(self, album_id: str) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        album = found[0]
        source = album.get("source") or {}
        bvid = str(source.get("bvid") or "")
        if not bvid:
            QMessageBox.warning(self, "视频组信息缺失", "该目录没有有效的 bvid。")
            return
        self.statusBar().showMessage("正在刷新视频组…")
        self._run_task(
            lambda: self.client.video_info(bvid),
            lambda info: self._apply_video_group_meta(album_id, info),
            self._on_video_error,
        )

    def _video_group_meta_after(
        self,
        album: dict[str, Any],
        info: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """计算视频组刷新后的节点（before, after），不写回、不 push。"""
        before = copy.deepcopy(album)
        after = copy.deepcopy(album)
        pages = info.get("pages") or []
        title = str(info.get("baseTitle") or info.get("title") or album.get("title") or "视频组")
        source = after.setdefault("source", {})
        source.update({"kind": "videoGroup", "updatedAt": utc_now()})
        source["bvid"] = str(info.get("bvid") or source.get("bvid") or "")
        source["title"] = title[:80]
        source["pages"] = len(pages)
        after["title"] = title[:40]
        if info.get("cover"):
            after["cover"] = info["cover"]
        after["items"] = []
        return before, after

    def _apply_video_group_meta(self, album_id: str, info: dict[str, Any]) -> None:
        if self.doc is None:
            return
        found = self.doc.find(album_id)
        if found is None or found[2] != "album":
            return
        before, after = self._video_group_meta_after(found[0], info)
        pages = info.get("pages") or []
        if after == before:
            self._log("视频组信息没有变化")
            return
        self.undo_stack.push(
            EditNodeCommand(
                self,
                album_id,
                before,
                after,
                f"刷新视频组「{after.get('title', '')}」",
            )
        )
        self._log(f"已刷新视频组信息「{after.get('title', '')}」（{len(pages)} 个分P）")

    def _item_payload(self, info: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "bvid",
            "aid",
            "cid",
            "title",
            "cover",
            "durationSeconds",
            "upName",
            "upMid",
            "publishedAt",
        }
        payload = {
            key: value
            for key, value in info.items()
            if key in allowed and value not in (None, "", 0)
        }
        page = info.get("page")
        if isinstance(page, int) and page > 1:
            payload["x-page"] = page
        payload["kind"] = "video"
        title = str(payload.get("title") or payload.get("bvid") or "未命名视频")
        payload["title"] = title[:120]
        if payload.get("upName"):
            payload["upName"] = str(payload["upName"])[:40]
        return payload

    def _on_video_error(self, message: str) -> None:
        self.statusBar().clearMessage()
        QMessageBox.warning(self, "获取视频信息失败", message)

    def _delete_node(self) -> None:
        if self.doc is None:
            return
        node_ids = [node_id for node_id in self._selected_ids() if node_id != "root"]
        if not node_ids:
            return
        found = self.doc.find(node_ids[0])
        if found is None:
            return
        node, _parent, kind = found
        if len(node_ids) == 1:
            label = "目录" if kind == "album" else "视频"
            message = f"确定删除{label}「{node.get('title')}」？子目录会一并删除。"
        else:
            message = f"确定删除选中的 {len(node_ids)} 个节点？目录内的内容会一并删除。"
        answer = QMessageBox.question(self, "删除确认", message)
        if answer != QMessageBox.StandardButton.Yes:
            return
        command = DeleteNodesCommand(self, node_ids)
        if not command.entries:
            return
        self.undo_stack.push(command)
        self._log(command.text())

    def _move_node(self, delta: int) -> None:
        if self.doc is None:
            return
        node_ids = self._selected_ids()
        if len(node_ids) != 1:
            return
        node_id = node_ids[0]
        found = self.doc.find(node_id)
        if found is None or found[1] is None:
            return
        _node, parent, kind = found
        siblings = parent.get("albums" if kind == "album" else "items", [])
        index = next(
            (i for i, child in enumerate(siblings) if child.get("id") == node_id),
            -1,
        )
        if index < 0 or index + delta < 0 or index + delta >= len(siblings):
            return
        self.undo_stack.push(MoveNodeCommand(self, node_id, delta))

    # ------------------------------------------------------------------ 校验 / 导出
    def _validate_document(self) -> bool:
        if self.doc is None:
            return False
        issues = self.doc.validate()
        if not issues:
            QMessageBox.information(self, "校验通过", "配置结构合法，可以导出。")
            self._log("校验通过")
            return True
        text = "\n".join(issue.render() for issue in issues[:20])
        QMessageBox.warning(self, "校验失败", f"发现 {len(issues)} 个问题：\n\n{text}")
        self._log(f"校验失败，共 {len(issues)} 个问题")
        return False

    def _export_bundle(self) -> None:
        if self.doc is None:
            return
        if not self._validate_document():
            return
        default = PROJECT_ROOT / "build" / "library.bilicfg"
        default.parent.mkdir(parents=True, exist_ok=True)
        filename, _ = QFileDialog.getSaveFileName(
            self, "导出配置包", str(default), "BiliPlayer 配置包 (*.bilicfg)"
        )
        if not filename:
            return
        unused = unused_assets(self.doc.config, flavor=self._current_flavor() or "misc")
        if unused:
            self._log(f"有 {len(unused)} 个未使用的封面文件，不会打包：{', '.join(p.name for p in unused[:5])}")
        try:
            result = export_bundle(self.doc.config, filename, root=REPO_ROOT)
        except BundleError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self._log(f"已导出：{result.path}（{result.size} 字节，{len(result.files)} 个文件）")
        QMessageBox.information(
            self,
            "导出完成",
            f"{result.path}\n\n{result.size} 字节，{len(result.files)} 个文件",
        )

    # ------------------------------------------------------------------ 会话恢复
    def _restore_session(self) -> None:
        cookies = self.store.load()
        if not cookies:
            return
        self.client.set_cookies(cookies)
        self.login_label.setText("正在恢复登录…")
        self._run_task(self._probe_session, self._on_session_probed, self._on_session_probe_error)

    def _probe_session(self) -> dict[str, Any]:
        try:
            return {"ok": True, "data": self.client.nav()}
        except BiliError as exc:
            return {"ok": False, "code": exc.code, "message": exc.message}

    def _on_session_probed(self, result: dict[str, Any]) -> None:
        if result.get("ok"):
            data = result.get("data") or {}
            self._profile = {
                "mid": data.get("mid"),
                "uname": data.get("uname"),
                "face": data.get("face"),
                "vipStatus": data.get("vipStatus", 0),
            }
            name = self._profile.get("uname") or "已登录"
            self.login_label.setText(f"已登录：{name}")
            self._log(f"已恢复登录：{name}（UID {self._profile.get('mid')}）")
            self._update_actions()
            return

        if result.get("code") == -101:
            self.store.clear()
            self.client.set_cookies({})
            self._profile = None
            self.login_label.setText("登录已过期，请重新登录")
            self._log("登录已过期，本地凭据已清除")
            self._update_actions()
            if not self._relogin_prompted:
                self._relogin_prompted = True
                QTimer.singleShot(0, self._prompt_relogin)
            return

        self.login_label.setText("登录态校验失败")
        self._log(f"登录态校验失败：{result.get('message')}")

    def _on_session_probe_error(self, message: str) -> None:
        self.login_label.setText("登录态校验失败")
        self._log(f"登录态校验失败：{message}")

    def _prompt_relogin(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("登录已过期")
        box.setText("哔哩哔哩登录已过期，需要重新扫码登录。")
        login_button = box.addButton("现在登录", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("稍后", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is login_button:
            self._login()

    # ------------------------------------------------------------------ 登录
    def _login(self) -> None:
        dialog = LoginDialog(self._run_task, self.client, self.store, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.profile:
            self._profile = dialog.profile
            name = dialog.profile.get("uname") or "已登录"
            self.login_label.setText(f"已登录：{name}")
            self._log(f"登录成功：{name}（UID {dialog.profile.get('mid')}）")
            self._update_actions()

    def _logout(self) -> None:
        self.store.clear()
        self.client.set_cookies({})
        self._profile = None
        self.login_label.setText("未登录")
        self._log("已退出登录，本地凭据已删除")
        self._update_actions()

    # ------------------------------------------------------------------ 异步
    def _run_task(
        self,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None],
        on_error: Callable[[str], None],
    ) -> None:
        task = _Task(fn)
        self._tasks.add(task)

        def handle_ok(value: Any) -> None:
            self._tasks.discard(task)
            on_ok(value)

        def handle_error(message: str) -> None:
            self._tasks.discard(task)
            on_error(message)

        task.signals.ok.connect(handle_ok)
        task.signals.error.connect(handle_error)
        self.pool.start(task)

    # ------------------------------------------------------------------ 杂项
    def _update_actions(self) -> None:
        has_doc = self.doc is not None
        selected = self._selected_ids()
        has_selection = bool(selected)
        single = len(selected) == 1
        self.act_save.setEnabled(has_doc)
        self.act_snapshot.setEnabled(has_doc)
        self.act_save_as.setEnabled(has_doc)
        self.act_add_album.setEnabled(has_doc)
        self.act_add_single_video.setEnabled(has_doc)
        self.act_add_single_collection.setEnabled(has_doc)
        self.act_add_collection_items.setEnabled(has_doc)
        self.act_add_videos_batch.setEnabled(has_doc)
        self.act_delete.setEnabled(has_selection and "root" not in selected)
        self.act_move_up.setEnabled(single and selected[0] != "root")
        self.act_move_down.setEnabled(single and selected[0] != "root")
        checking = (
            self._availability_worker is not None
            and self._availability_worker.isRunning()
        )
        self.act_check_availability.setEnabled(has_doc and not checking)
        self.act_clear_availability.setEnabled(has_doc)
        refreshing = (
            self._collection_refresh_worker is not None
            and self._collection_refresh_worker.isRunning()
        )
        self.act_refresh_all.setEnabled(has_doc and not refreshing)
        self.act_export.setEnabled(has_doc)
        self.act_clean_assets.setEnabled(has_doc)
        self.act_logout.setEnabled(self._profile is not None)

    def _log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def _about(self) -> None:
        QMessageBox.about(
            self,
            "关于 BiliManager",
            "BiliManager 0.1.0\n\n"
            "以多级目录树组织 B 站播放内容，导出 .bilicfg 供 BiliPlayer 遍历播放。\n"
            "仅用于个人学习与自用。",
        )

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._stop_availability()
        self.preview.shutdown()
        if not self._maybe_save():
            event.ignore()
            return
        self._persist_tree_expanded()
        self.pool.waitForDone(2000)
        super().closeEvent(event)
