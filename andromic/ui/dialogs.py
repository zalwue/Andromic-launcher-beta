"""Modal dialogs with Modern Dark UI and version channel filtering."""
import webbrowser

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QListWidget,
                               QListWidgetItem, QVBoxLayout, QWidget)

from ..core import optifine
from ..core.constants import CUSTOM_TEST_VERSIONS, LOADERS, OPTIFINE_DOWNLOADS
from ..core.instances import instance_dir, new_instance, unique_name
from ..core.loaders import loader_versions
from ..core.screenshots import list_screenshots, screenshot_dir
from ..core.system import open_path
from ..core.versions import is_custom_test_version, is_official_version, selectable_ids
from ..i18n import tr as _
from . import theme
from .widgets import Button, Field, Select, badge, label


_CHANNEL_ITEMS = (
    ("stable", "Stable"),
    ("snapshots", "Snapshots"),
    ("pre_release", "Pre-release"),
    ("experimental", "Experimental"),
    ("all", "All Versions"),
)


class InstanceDialog(QDialog):
    """Create or edit an instance with version channel and real loader filtering."""

    def __init__(self, app, instance, on_saved):
        super().__init__(app.window)
        self.app, self.instance, self.on_saved = app, instance, on_saved
        self._alive = True
        self.setWindowTitle(_("Edit instance") if instance else _("New instance"))
        self.setModal(True)
        self.setFixedSize(520, 680)
        self.finished.connect(lambda _code: setattr(self, "_alive", False))

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(8)

        self.name = Field(instance["name"] if instance else _("New instance"))
        self.channel = Select([_(title) for _key, title in _CHANNEL_ITEMS], _( "Stable"))
        self.mc = Select()
        self.loader = Select(LOADERS, instance["loader"] if instance else "Vanilla")
        self.lv = Select()
        self.server = Field(instance.get("server", "") if instance else "")
        self._initial_mc = instance["mc"] if instance else ""
        self._initial_lv = instance["lv"] if instance else ""
        self._test_suffix = f" ({_('User test configuration (not official)')})"

        root.addWidget(label(_("Name"), theme.TYPE_BODY, muted=True))
        root.addWidget(self.name)

        ver_row = QHBoxLayout()
        ver_row.setSpacing(8)
        ch_col = QVBoxLayout()
        ch_col.setSpacing(4)
        ch_col.addWidget(label(_("Version channel"), theme.TYPE_CAPTION, muted=True))
        ch_col.addWidget(self.channel)
        mc_col = QVBoxLayout()
        mc_col.setSpacing(4)
        mc_col.addWidget(label(_("Minecraft version"), theme.TYPE_CAPTION, muted=True))
        mc_col.addWidget(self.mc)
        ver_row.addLayout(ch_col, 1)
        ver_row.addLayout(mc_col, 1)
        root.addLayout(ver_row)

        self.exp_warning = badge(
            _("Experimental versions may be unstable or incomplete. Continue?"), "warning"
        )
        self.exp_warning.setWordWrap(True)
        self.exp_warning.setVisible(False)
        root.addWidget(self.exp_warning)

        root.addSpacing(4)
        root.addWidget(label(_("Mod loader"), theme.TYPE_BODY, muted=True))
        root.addWidget(self.loader)
        self.lv_label = label(_("Loader version"), theme.TYPE_BODY, muted=True)
        root.addWidget(self.lv_label)
        root.addWidget(self.lv)

        self.optifine_row = QWidget()
        row = QHBoxLayout(self.optifine_row)
        row.setContentsMargins(0, 4, 0, 4)
        row.addWidget(self._button(_("Get OptiFine"), lambda: webbrowser.open(OPTIFINE_DOWNLOADS)))
        row.addWidget(self._button(_("Install from jar"), self._install_optifine))
        row.addStretch()
        root.addWidget(self.optifine_row)

        root.addSpacing(4)
        root.addWidget(label(_("Auto-join server (optional)"), theme.TYPE_BODY, muted=True))
        root.addWidget(self.server)
        root.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self._button(_("Cancel"), self.reject, height=38))
        save = Button(_("Save"), "primary", 38)
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        root.addLayout(buttons)

        self.channel.picked.connect(lambda _v: self._fill_versions())
        self.mc.picked.connect(lambda _v: self._on_mc_picked())
        self.loader.picked.connect(lambda _v: self._refresh_loader())
        self._fill_versions(first=True)

    @staticmethod
    def _button(text, callback, height=34):
        button = Button(text, height=height)
        button.clicked.connect(lambda: callback())
        return button

    def _channel_key(self) -> str:
        idx = self.channel.currentIndex()
        if 0 <= idx < len(_CHANNEL_ITEMS):
            return _CHANNEL_ITEMS[idx][0]
        return "stable"

    def _clean_mc(self, display_val: str) -> str:
        if display_val.endswith(self._test_suffix):
            return display_val[: -len(self._test_suffix)]
        return display_val

    def _fill_versions(self, first=False):
        ch = self._channel_key()
        ids = selectable_ids(self.app.manifest, channel=ch)
        if ch == "experimental":
            for test_ver in CUSTOM_TEST_VERSIONS:
                if not is_official_version(test_ver, self.app.manifest):
                    ids.append(f"{test_ver}{self._test_suffix}")
        if first and self._initial_mc and self._initial_mc not in ids:
            ids.append(self._initial_mc)
        current = self.mc.value() or self._initial_mc
        self.mc.set_values(ids)
        if current in ids:
            self.mc.set_value(current)
        self._on_mc_picked()

    def _on_mc_picked(self):
        ch = self._channel_key()
        mc = self._clean_mc(self.mc.value())
        is_test = is_custom_test_version(mc, self.app.manifest)
        self.exp_warning.setVisible(ch == "experimental" or is_test)
        self._refresh_loader()

    def _refresh_loader(self):
        loader = self.loader.value()
        mc = self._clean_mc(self.mc.value())
        self.optifine_row.setVisible(loader == "OptiFine")
        show_version = loader != "Vanilla" and bool(mc)
        self.lv.setVisible(show_version)
        self.lv_label.setVisible(show_version)
        if not show_version:
            return
        if loader == "OptiFine":
            self._set_lv(loader, mc, optifine.installed_versions(mc))
            return
        if is_custom_test_version(mc, self.app.manifest):
            self._set_lv(loader, mc, [])
            return
        self.lv.set_values([_("Loading…")])

        def job():
            try:
                return loader_versions(loader, mc)
            except Exception:
                return []
        self.app.run_async(job, lambda versions: self._set_lv(loader, mc, versions))

    def _set_lv(self, loader, mc, versions):
        if not self._alive or (loader, mc) != (self.loader.value(), self._clean_mc(self.mc.value())):
            return
        wanted = self._initial_lv if self._initial_lv in versions else ""
        self.lv.set_values(versions or [_("None available")])
        self.lv.set_value(wanted or (versions[0] if versions else _("None available")))

    def _install_optifine(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "OptiFine", "", "OptiFine (OptiFine_*.jar);;JAR (*.jar)")
        if not path:
            return
        java_path = self.app.cfg["java_path"]
        self.app.pages["play"].set_status(_("Installing OptiFine"))

        def done(version_id):
            self.app.pages["play"].set_status(_("OptiFine installed"))
            if self._alive:
                self._initial_lv = version_id
                self._refresh_loader()
        self.app.run_async(
            lambda: optifine.install(path, self.app.manifest, java_path, self.app.rep), done)

    def _save(self):
        name = self.name.text().strip()
        loader = self.loader.value()
        mc = self._clean_mc(self.mc.value())
        lv = self.lv.value()
        if not name or not mc:
            return
        if self._channel_key() == "experimental" or is_custom_test_version(mc, self.app.manifest):
            if not self.app.ask(_("Experimental versions may be unstable or incomplete. Continue?")):
                return
        if loader != "Vanilla" and (not lv or lv in (_("Loading…"), _("None available"))):
            self.app.info(_("Choose a loader version"))
            return
        instances = self.app.cfg["instances"]
        others = [i["name"] for i in instances if i is not self.instance]
        if name.lower() in (n.lower() for n in others):
            name = unique_name(name, others)
        record = new_instance(name, mc, loader, lv if loader != "Vanilla" else "",
                              self.server.text().strip())
        if self.instance is None:
            instances.append(record)
        else:
            if self.instance["name"] != name:
                old_dir, new_dir = instance_dir(self.instance), instance_dir(record)
                if old_dir.exists() and not new_dir.exists():
                    old_dir.rename(new_dir)
            instances[instances.index(self.instance)] = record
        self.accept()
        self.on_saved(name)


class ScreenshotsDialog(QDialog):
    """Simple per-instance screenshot gallery with native image opening."""

    def __init__(self, app, instance):
        super().__init__(app.window)
        self.app, self.instance = app, instance
        self.setWindowTitle(_("Screenshots") + " — " + instance["name"])
        self.resize(720, 520)
        root = QVBoxLayout(self)
        self.gallery = QListWidget()
        self.gallery.setViewMode(QListWidget.ViewMode.IconMode)
        self.gallery.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.gallery.setMovement(QListWidget.Movement.Static)
        self.gallery.setIconSize(QSize(120, 90))
        self.gallery.setGridSize(QSize(164, 132))
        self.gallery.itemDoubleClicked.connect(lambda _item: self._open_selected())
        root.addWidget(self.gallery, 1)
        actions = QHBoxLayout()
        self.count = label("", theme.TYPE_CAPTION, muted=True)
        actions.addWidget(self.count)
        actions.addStretch()
        refresh = Button(_("Refresh"), "tonal", 36)
        folder = Button(_("Open screenshots folder"), "tonal", 36)
        open_button = Button(_("Open selected"), "primary", 36)
        close = Button(_("Close"), height=36)
        refresh.clicked.connect(lambda _c=False: self.refresh())
        folder.clicked.connect(lambda _c=False: self._open_folder())
        open_button.clicked.connect(lambda _c=False: self._open_selected())
        close.clicked.connect(self.accept)
        for button in (refresh, folder, open_button, close):
            actions.addWidget(button)
        root.addLayout(actions)
        self.refresh()

    def refresh(self):
        self.gallery.clear()
        files = list_screenshots(self.instance)
        for path in files:
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                pixmap = pixmap.scaled(self.gallery.iconSize(), Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
            item = QListWidgetItem(QIcon(pixmap), path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.gallery.addItem(item)
        self.count.setText(_("Screenshots: {count}").format(count=len(files)))

    def _open_selected(self):
        item = self.gallery.currentItem()
        if item:
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)))

    def _open_folder(self):
        folder = screenshot_dir(self.instance)
        folder.mkdir(parents=True, exist_ok=True)
        open_path(folder)
