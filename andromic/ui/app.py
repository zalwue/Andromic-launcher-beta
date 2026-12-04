"""Application object and Modern Dark UI main window."""
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import accounts, customization, net
from ..core.config import load_config, save_config
from ..core.instances import new_instance
from ..core.paths import ROOT, ensure_dirs
from ..core.reporter import Reporter
from ..core.system import open_path
from ..core import updater
from ..core.versions import fetch_manifest, selectable_ids
from ..i18n import set_language, tr as _
from . import theme
from .avatars import head_pixmap
from .pages.console import ConsolePage
from .pages.content import ContentPage
from .pages.customization import CustomizationPage
from .pages.diagnostics import DiagnosticsPage
from .pages.play import PlayPage
from .pages.profiles import ProfilesPage
from .pages.rooms import RoomsPage
from .pages.servers import ServersPage
from .pages.settings import SettingsPage
from .pages.worlds import WorldsPage
from .widgets import Button, label

NAV = (("play", "Play", "play", PlayPage),
       ("content", "Content", "content", ContentPage),
       ("servers", "Servers", "servers", ServersPage),
       ("profiles", "Profiles", "profiles", ProfilesPage),
       ("worlds", "Worlds", "worlds", WorldsPage),
       ("rooms", "Rooms", "rooms", RoomsPage),
       ("diagnostics", "Diagnostics", "diagnostics", DiagnosticsPage),
       ("settings", "Settings", "settings", SettingsPage),
       ("customization", "Customization", "customization", CustomizationPage),
       ("console", "Console", "console", ConsolePage))


def _get_icon() -> QIcon:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    icon_file = base / "assets" / "icon.png"
    return QIcon(str(icon_file)) if icon_file.exists() else QIcon()


class Bridge(QObject):
    """Runs callables on the GUI thread; safe to trigger from worker threads."""

    call = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.call.connect(self._dispatch)

    def _dispatch(self, fn, args):
        fn(*args)


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(_get_icon())
        self.resize(1160, 760)
        self.setMinimumSize(980, 660)
        self.root_widget = None

    def build(self):
        app = self.app
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(12)

        # ---- Top Header Bar ----
        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(48)
        top_row = QHBoxLayout(topbar)
        top_row.setContentsMargins(14, 6, 14, 6)
        top_row.setSpacing(10)

        brand = label("Andromic", 12, bold=True)
        ver = label("3.0", 9, muted=True)
        dot = QLabel("●")
        dot.setFont(theme.font(8))
        dot.setStyleSheet(f"color: {theme.colors.success}; background: transparent;")
        help_btn = Button("?", "ghost", 28, size=10, bold=True)
        help_btn.setFixedWidth(30)
        help_btn.setToolTip(_("Diagnostics"))
        help_btn.clicked.connect(lambda _c=False: app.show("diagnostics"))
        top_row.addWidget(brand)
        top_row.addWidget(ver)
        top_row.addWidget(dot)
        top_row.addWidget(help_btn)
        top_row.addStretch(1)

        # Active instance pill in center
        inst_pill = QFrame()
        inst_pill.setObjectName("pill")
        inst_pill.setFixedHeight(34)
        pill_row = QHBoxLayout(inst_pill)
        pill_row.setContentsMargins(12, 3, 6, 3)
        pill_row.setSpacing(8)
        self.top_inst_label = label(_("No instance"), 10, bold=True)
        self.top_inst_meta = label("", 9, muted=True)
        top_play = Button("", "ghost", 26, icon="play")
        top_play.setFixedWidth(30)
        top_play.setToolTip(_("Play"))
        top_play.clicked.connect(lambda _c=False: self._quick_play())
        top_edit = Button("", "ghost", 26, icon="settings")
        top_edit.setFixedWidth(30)
        top_edit.setToolTip(_("Edit"))
        top_edit.clicked.connect(lambda _c=False: self._quick_edit())
        pill_row.addWidget(self.top_inst_label)
        pill_row.addWidget(self.top_inst_meta)
        pill_row.addWidget(top_play)
        pill_row.addWidget(top_edit)
        top_row.addWidget(inst_pill)
        top_row.addStretch(1)

        # User profile pill on right
        prof_pill = QFrame()
        prof_pill.setObjectName("pill")
        prof_pill.setFixedHeight(34)
        prof_row = QHBoxLayout(prof_pill)
        prof_row.setContentsMargins(8, 3, 6, 3)
        prof_row.setSpacing(8)
        self.top_avatar = QLabel()
        self.top_avatar.setFixedSize(22, 22)
        self.top_nick = label("", 10, bold=True)
        prof_btn = Button(_("Profiles"), "ghost", 26, size=9)
        prof_btn.clicked.connect(lambda _c=False: app.show("profiles"))
        prof_row.addWidget(self.top_avatar)
        prof_row.addWidget(self.top_nick)
        prof_row.addWidget(prof_btn)
        top_row.addWidget(prof_pill)
        outer.addWidget(topbar)

        # ---- Main Body: Compact Sidebar + Page Stack ----
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(196)
        column = QVBoxLayout(side)
        column.setContentsMargins(10, 12, 10, 10)
        column.setSpacing(4)

        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        nav_holder = QWidget()
        nav_holder.setObjectName("navHolder")
        nav_column = QVBoxLayout(nav_holder)
        nav_column.setContentsMargins(0, 0, 0, 0)
        nav_column.setSpacing(3)
        self.stack = QStackedWidget()
        app.pages, self.nav = {}, {}
        for key, title, icon, page_class in NAV:
            button = Button(_(title), "nav", 38, icon=icon, size=10)
            button.clicked.connect(lambda _c=False, k=key: app.show(k))
            nav_column.addWidget(button)
            self.nav[key] = button
            page = page_class(app)
            app.pages[key] = page
            self.stack.addWidget(page.frame)
        nav_column.addStretch()
        nav_scroll.setWidget(nav_holder)
        column.addWidget(nav_scroll, 1)

        folder = Button(_("Data folder"), "ghost", 32, anchor="left", size=9)
        folder.clicked.connect(lambda _c=False: open_path(ROOT))
        column.addWidget(folder)
        ver_footer = label(f"v{__version__}", 8.5, muted=True)
        ver_footer.setContentsMargins(10, 2, 0, 0)
        column.addWidget(ver_footer)

        sidebar_position = app.custom.get("sidebar_position", "left")
        if sidebar_position == "right":
            body.addWidget(self.stack, 1)
            body.addWidget(side)
        else:
            body.addWidget(side)
            body.addWidget(self.stack, 1)

        outer.addLayout(body, 1)
        self.root_widget = root
        self.setCentralWidget(root)
        self._apply_background()
        self.refresh_header()

    def _quick_play(self):
        play = self.app.pages.get("play")
        if play:
            self.app.show("play")
            play.start()

    def _quick_edit(self):
        play = self.app.pages.get("play")
        if play:
            play.edit_instance()

    def refresh_header(self):
        if not hasattr(self, "top_inst_label"):
            return
        inst = self.app.current_instance()
        if inst:
            self.top_inst_label.setText(inst["name"])
            self.top_inst_meta.setText(f"{inst['mc']} · {inst['loader']}")
        else:
            self.top_inst_label.setText(_("No instance"))
            self.top_inst_meta.setText("")
        acc = self.app.current_account()
        self.top_nick.setText(acc["nick"])
        self.top_avatar.setPixmap(head_pixmap(accounts.skin_file(acc), 22))

    def _apply_background(self):
        """Optional background image on an opaque root; no translucency."""
        root = self.root_widget
        if root is None:
            return
        image = theme.background_image if theme.use_background_image else ""
        if image and Path(image).is_file():
            safe = str(Path(image)).replace("\\", "/").replace("'", "")
            root.setStyleSheet(
                f"#root {{ background-image: url('{safe}');"
                f" background-position: center; background-repeat: no-repeat; }}")
        else:
            root.setStyleSheet("")

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_background()

    def show_page(self, key):
        app = self.app
        page = app.pages[key]
        for name, button in self.nav.items():
            button.set_kind("nav_active" if name == key else "nav")
        self.stack.setCurrentWidget(page.frame)
        page.refresh()
        self.refresh_header()

    def closeEvent(self, event):
        self.app.save()
        event.accept()


class App:
    def __init__(self):
        ensure_dirs()
        self.cfg = load_config()
        set_language(self.cfg["lang"])
        self.custom = customization.from_config(self.cfg)
        theme.set_theme(self.custom["theme"], self.custom["accent_color"], self.custom)
        self.qt = QApplication.instance()
        if self.qt is None:
            try:
                QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
            except Exception:
                pass
            try:
                QApplication.setHighDpiScaleFactorRoundingPolicy(
                    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
            except Exception:
                pass
            self.qt = QApplication(sys.argv)
        self.qt.setApplicationName("Andromic")
        self.qt.setWindowIcon(_get_icon())
        self.qt.setFont(theme.init_fonts())
        self.qt.setStyleSheet(theme.stylesheet())
        net.apply_thread_config(self.cfg)
        self.bridge = Bridge()
        self.manifest, self.busy, self.pages, self.current_page = [], False, {}, "play"
        self.rep = Reporter(
            log=lambda message: self.ui(self.pages["console"].append, message),
            status=lambda message: self.ui(self.pages["play"].set_status, message),
            progress=lambda done, total, text="": self.ui(self.pages["play"].set_progress,
                                                         done, total, text),
            download=lambda info: self.ui(self._download_progress, info))
        self.window = MainWindow(self)
        self.window.build()
        self.show(self.current_page)
        threading.Thread(target=self._load_manifest, daemon=True).start()
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    # ---- threading ----
    def ui(self, fn, *args):
        self.bridge.call.emit(fn, args)

    def run_async(self, job, on_done=None, on_error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.rep.log(traceback.format_exc())
                self.ui(self._fail, exc, on_error)
                return
            if on_done:
                self.ui(on_done, result)
        threading.Thread(target=worker, daemon=True).start()

    def _fail(self, exc, on_error):
        cancelled = isinstance(exc, net.DownloadCancelled)
        self.pages["play"].set_status(_("Download cancelled") if cancelled else str(exc))
        if on_error:
            on_error(exc)
        if not cancelled:
            self.error(str(exc))

    def _download_progress(self, info):
        page = self.pages.get("play")
        if page is not None and hasattr(page, "set_download_progress"):
            page.set_download_progress(info)

    # ---- message boxes ----
    def info(self, text):
        QMessageBox.information(self.window, APP_NAME, text)

    def warn(self, text):
        QMessageBox.warning(self.window, APP_NAME, text)

    def error(self, text):
        QMessageBox.critical(self.window, APP_NAME, text)

    def ask(self, text) -> bool:
        answer = QMessageBox.question(self.window, APP_NAME, text)
        return answer == QMessageBox.StandardButton.Yes

    # ---- state ----
    def current_instance(self):
        for inst in self.cfg["instances"]:
            if inst["name"] == self.cfg["instance"]:
                return inst
        return self.cfg["instances"][0] if self.cfg["instances"] else None

    def current_account(self):
        for acc in self.cfg["accounts"]:
            if acc["id"] == self.cfg["account"]:
                return acc
        return self.cfg["accounts"][0]

    def save(self):
        save_config(self.cfg)

    def _load_manifest(self):
        try:
            versions = fetch_manifest()
        except Exception:
            self.ui(self.pages["play"].set_status, _("Version list is unavailable (offline)"))
            return
        self.ui(self._manifest_ready, versions)

    def _manifest_ready(self, versions):
        self.manifest = versions
        if not self.cfg["instances"]:
            available = selectable_ids(versions)
            if not available:
                self.pages["play"].set_status(
                    _("No supported Minecraft versions were found")
                )
                return
            name = _("Main")
            self.cfg["instances"].append(new_instance(name, available[0]))
            self.cfg["instance"] = name
        self.pages["play"].set_status(_("Ready"))
        self.refresh()

    def _check_updates_worker(self):
        try:
            release = updater.check_latest_release()
        except Exception as exc:
            self.rep.log(f"Update check skipped: {exc}")
            self.ui(self._update_check_failed, str(exc))
            return
        self.ui(self._updates_checked, release)

    def _update_check_failed(self, message):
        settings_page = self.pages.get("settings")
        if settings_page:
            settings_page.update_status.setText(_("Update check failed: {error}").format(error=message))

    def _updates_checked(self, release):
        settings_page = self.pages.get("settings")
        if release:
            self.update_release = release
            if settings_page:
                settings_page.set_update_release(release)
            self.info(_("Andromic {version} is available. Open Settings to download it.")
                      .format(version=release["version"]))
        elif settings_page:
            settings_page.set_up_to_date()

    # ---- navigation ----
    def show(self, key):
        self.current_page = key
        self.window.show_page(key)

    def refresh(self):
        for page in self.pages.values():
            page.refresh()
        self.window.refresh_header()

    def rebuild(self):
        self.save()
        set_language(self.cfg["lang"])
        self.custom = customization.from_config(self.cfg)
        theme.set_theme(self.custom["theme"], self.custom["accent_color"], self.custom)
        self.qt.setStyleSheet(theme.stylesheet())
        self.qt.setFont(theme.init_fonts())
        net.apply_thread_config(self.cfg)
        self.window.build()
        self.show(self.current_page)
        if self.manifest:
            self.pages["play"].set_status(_("Ready"))


def main():
    app = App()
    app.window.show()
    sys.exit(app.qt.exec())
