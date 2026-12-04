import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QProgressBar,
                               QVBoxLayout, QWidget)

from ...core import accounts, backup, crash, importers
from ...core.instances import instance_dir
from ...core.java import guess_major
from ...core.launcher import GameLauncher
from ...core.modpacks import install_mrpack
from ...core.system import open_path, total_ram_mb
from ...i18n import tr as _
from .. import theme
from ..avatars import head_pixmap
from ..dialogs import InstanceDialog, ScreenshotsDialog
from ..widgets import Button, Card, Select, badge, label, page_title


class ImportDropZone(QLabel):
    pathDropped = Signal(str)

    def __init__(self):
        super().__init__(_("Drop a Prism / MultiMC ZIP or Modrinth .mrpack here"))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(44)
        self.setFont(theme.font(theme.TYPE_CAPTION))
        self.setAcceptDrops(True)
        c = theme.colors
        self.setStyleSheet(
            f"background: {c.surface_alt}; color: {c.muted};"
            f"border: 1px dashed {c.border_strong}; border-radius: 10px; padding: 8px;"
        )

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(
                url.isLocalFile() and url.toLocalFile().lower().endswith((".zip", ".mrpack"))
                for url in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith((".zip", ".mrpack")):
                self.pathDropped.emit(url.toLocalFile())
                event.acceptProposedAction()
                return
        event.ignore()


class PlayPage:
    def __init__(self, app):
        self.app = app
        self._auto_fix_retry_used = False
        self._base_info = ""
        self._cancel_token = None
        self.frame = QWidget()
        root = QVBoxLayout(self.frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # ---- Top Row: Selected Instance Card + Launch CTA Card ----
        hero = QHBoxLayout()
        hero.setSpacing(12)

        inst_card = Card(margins=(16, 14, 16, 14), spacing=8)
        inst_head = QHBoxLayout()
        inst_head.setSpacing(8)
        inst_head.addWidget(label(_("Selected instance"), theme.TYPE_CAPTION, muted=True))
        inst_head.addStretch()
        self.loader_badge = badge("Vanilla", "neutral")
        self.java_badge = badge("Java", "accent")
        inst_head.addWidget(self.loader_badge)
        inst_head.addWidget(self.java_badge)
        inst_card.lay.addLayout(inst_head)

        pick = QHBoxLayout()
        pick.setSpacing(8)
        self.instance_select = Select()
        self.instance_select.picked.connect(self._instance_picked)
        pick.addWidget(self.instance_select, 1)
        for text, kind, callback in ((_("New"), "tonal", self.new_instance),
                                     (_("Edit"), "tonal", self.edit_instance),
                                     (_("Delete"), "danger", self.delete_instance)):
            button = Button(text, kind, 34)
            button.clicked.connect(lambda _checked=False, cb=callback: cb())
            pick.addWidget(button)
        inst_card.lay.addLayout(pick)
        self.info = label("", theme.TYPE_CAPTION, muted=True)
        inst_card.lay.addWidget(self.info)
        hero.addWidget(inst_card, 3)

        cta_card = Card(margins=(16, 14, 16, 14), spacing=8)
        cta_card.lay.addWidget(label(_("Ready to launch"), theme.TYPE_CAPTION, muted=True))
        cta_row = QHBoxLayout()
        cta_row.setSpacing(8)
        self.play_button = Button(_("Play").upper(), "primary", 44, icon="play", size=12, bold=True)
        self.play_button.clicked.connect(lambda _checked=False: self.start())
        self.cancel_button = Button(_("Cancel"), "danger", 44)
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(lambda _checked=False: self.cancel_download())
        cta_row.addWidget(self.play_button, 1)
        cta_row.addWidget(self.cancel_button)
        cta_card.lay.addLayout(cta_row)
        self.status = label(_("Ready"), theme.TYPE_CAPTION, muted=True)
        cta_card.lay.addWidget(self.status)
        hero.addWidget(cta_card, 2)
        root.addLayout(hero)

        # ---- Download Status Panel ----
        dl_card = Card(margins=(16, 12, 16, 12), spacing=6)
        dl_head = QHBoxLayout()
        dl_head.addWidget(label(_("Download status"), theme.TYPE_CAPTION, bold=True))
        dl_head.addStretch()
        self.download_label = label(_("No active downloads"), theme.TYPE_CAPTION, muted=True)
        dl_head.addWidget(self.download_label)
        dl_card.lay.addLayout(dl_head)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        dl_card.lay.addWidget(self.progress)
        root.addWidget(dl_card)

        # ---- Middle Grid: Profile + Tools (Left) & News/Recommendations (Right) ----
        mid = QHBoxLayout()
        mid.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        account_card = Card(margins=(16, 14, 16, 14), spacing=10)
        acc_head = QHBoxLayout()
        acc_head.addWidget(label(_("Account"), theme.TYPE_CAPTION, muted=True))
        acc_head.addStretch()
        self.account_badge = badge("Offline", "neutral")
        acc_head.addWidget(self.account_badge)
        account_card.lay.addLayout(acc_head)

        acc_row = QHBoxLayout()
        acc_row.setSpacing(12)
        self.avatar = QLabel()
        self.avatar.setFixedSize(48, 48)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.nick_label = label("", 13, bold=True)
        self.acc_sub = label(_("Offline profile"), theme.TYPE_CAPTION, muted=True)
        texts.addWidget(self.nick_label)
        texts.addWidget(self.acc_sub)
        self.account_select = Select()
        self.account_select.setMinimumWidth(160)
        self.account_select.picked.connect(self._account_picked)
        acc_row.addWidget(self.avatar)
        acc_row.addLayout(texts, 1)
        acc_row.addWidget(self.account_select)
        account_card.lay.addLayout(acc_row)
        left_col.addWidget(account_card)

        tools_card = Card(margins=(16, 14, 16, 14), spacing=10)
        tools_card.lay.addWidget(label(_("Quick actions"), theme.TYPE_H2, bold=True))
        tools_row1 = QHBoxLayout()
        tools_row1.setSpacing(8)
        tools_row2 = QHBoxLayout()
        tools_row2.setSpacing(8)
        for idx, (text, callback) in enumerate((
            (_("Open folder"), self.open_folder),
            (_("Back up worlds"), self.backup),
            (_("Screenshots"), self.open_screenshots),
            (_("Import pack"), self.choose_import),
        )):
            button = Button(text, "tonal", 34)
            button.clicked.connect(lambda _checked=False, cb=callback: cb())
            (tools_row1 if idx < 2 else tools_row2).addWidget(button, 1)
        tools_card.lay.addLayout(tools_row1)
        tools_card.lay.addLayout(tools_row2)
        self.drop_zone = ImportDropZone()
        self.drop_zone.pathDropped.connect(self.import_archive)
        tools_card.lay.addWidget(self.drop_zone)
        left_col.addWidget(tools_card)
        left_col.addStretch()
        mid.addLayout(left_col, 3)

        # News & Recommendations Card
        news_card = Card(margins=(16, 14, 16, 14), spacing=10)
        news_head = QHBoxLayout()
        news_head.addWidget(label(_("News and recommendations"), theme.TYPE_H2, bold=True))
        news_head.addStretch()
        news_head.addWidget(badge("Andromic 3.0", "accent"))
        news_card.lay.addLayout(news_head)

        for title_text, desc_text, page_key, btn_text in (
            (_("Content"), _("Install mods, resource packs, shaders and modpacks from Modrinth."),
             "content", _("Content")),
            (_("Worlds and backups"), _("Manage saves, create full or world-only backups."),
             "worlds", _("Worlds")),
            (_("Rooms"), _("Create a co-op room, share an invite code or scan LAN."),
             "rooms", _("Rooms")),
            (_("Diagnostics"), _("Check Java, config, logs and apply safe automatic fixes."),
             "diagnostics", _("Diagnostics")),
        ):
            item_row = QHBoxLayout()
            item_row.setSpacing(10)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(title_text, theme.TYPE_BODY, bold=True))
            col.addWidget(label(desc_text, theme.TYPE_CAPTION, muted=True, wrap=True))
            item_row.addLayout(col, 1)
            go_btn = Button(btn_text, "tonal", 30, size=9)
            go_btn.clicked.connect(lambda _c=False, k=page_key: self.app.show(k))
            item_row.addWidget(go_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            news_card.lay.addLayout(item_row)
        news_card.lay.addStretch()
        mid.addWidget(news_card, 2)

        root.addLayout(mid, 1)

    # ---- display ----
    def set_status(self, text):
        self.status.setText(text)

    def set_progress(self, done, total, text=""):
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        if text:
            self.set_status(f"{text} ({done}/{total})")

    def set_download_progress(self, info):
        """Real-time download speed (B/s) + ETA + byte progress."""
        from ...core.net import format_bytes, format_eta, format_speed
        fraction = getattr(info, "fraction", 0.0) or 0.0
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(fraction * 1000))
        speed = format_speed(getattr(info, "speed_bps", 0.0) or 0.0)
        eta = format_eta(getattr(info, "eta_seconds", None))
        done_bytes = format_bytes(getattr(info, "done_bytes", 0) or 0)
        total_bytes = format_bytes(getattr(info, "total_bytes", 0) or 0)
        files = f"{getattr(info, 'files_done', 0)}/{getattr(info, 'files_total', 0)}"
        label_text = getattr(info, "label", "") or ""
        current = getattr(info, "current_file", "") or ""
        parts = [p for p in (label_text, current, f"{done_bytes} / {total_bytes}",
                             speed, _("ETA") + " " + eta, files) if p]
        self.download_label.setText("  ·  ".join(parts))

    def cancel_download(self):
        token = self._cancel_token
        if token is not None:
            token.cancel()
            self.download_label.setText(_("Cancelling…"))

    def _account_labels(self):
        labels, seen = {}, set()
        for acc in self.app.cfg["accounts"]:
            name = acc["nick"] if acc["nick"] not in seen else f"{acc['nick']} ({acc['id'][:4]})"
            seen.add(acc["nick"])
            labels[name] = acc["id"]
        return labels

    def refresh(self):
        cfg = self.app.cfg
        acc = self.app.current_account()
        labels = self._account_labels()
        self.account_select.set_values(list(labels))
        self.account_select.set_value(next((n for n, i in labels.items() if i == acc["id"]), acc["nick"]))
        self.nick_label.setText(acc["nick"])
        is_ely = acc.get("type") == "ely"
        self.account_badge.setText("Ely.by" if is_ely else "Offline")
        self.acc_sub.setText(_("Ely.by account") if is_ely else _("Offline profile"))
        self.avatar.setPixmap(head_pixmap(accounts.skin_file(acc), 48))

        self.instance_select.set_values([i["name"] for i in cfg["instances"]])
        inst = self.app.current_instance()
        if inst:
            cfg["instance"] = inst["name"]
            self.instance_select.set_value(inst["name"])
            loader = inst["loader"] if inst["loader"] == "Vanilla" else f"{inst['loader']} {inst['lv']}"
            self.loader_badge.setText(inst["loader"])
            major = guess_major(inst["mc"])
            self._base_info = f"{inst['mc']}  ·  {loader}"
            self.set_java(major)
        else:
            self._base_info = ""
            self.loader_badge.setText("—")
            self.java_badge.setText("Java")
            self.info.setText(_("Create an instance to start playing"))
        self.app.window.refresh_header()

    def set_java(self, major):
        java = _("Java {major} (auto)").format(major=major) if major else _("Java (auto)")
        self.java_badge.setText(f"Java {major}" if major else "Java auto")
        self.info.setText(f"{self._base_info}  ·  {java}")

    def _account_picked(self, name):
        self.app.cfg["account"] = self._account_labels()[name]
        self.app.refresh()

    def _instance_picked(self, name):
        self.app.cfg["instance"] = name
        self.refresh()

    # ---- instances ----
    def new_instance(self):
        InstanceDialog(self.app, None, self._saved).exec()

    def edit_instance(self):
        inst = self.app.current_instance()
        if inst:
            InstanceDialog(self.app, inst, self._saved).exec()

    def _saved(self, name):
        self.app.cfg["instance"] = name
        self.app.save()
        self.app.refresh()

    def delete_instance(self):
        inst = self.app.current_instance()
        if inst:
            self.delete_instance_by_name(inst["name"])

    def delete_instance_by_name(self, name):
        instances = self.app.cfg["instances"]
        inst = next((i for i in instances if i["name"] == name), None)
        if inst is None:
            return
        if len(instances) <= 1:
            self.app.info(_("At least one instance must remain"))
            return
        if not self.app.ask(_("Delete instance \"{name}\" and all its files?").format(name=name)):
            return
        shutil.rmtree(instance_dir(inst), ignore_errors=True)
        instances.remove(inst)
        self.app.cfg["instance"] = instances[0]["name"]
        self.app.save()
        self.app.refresh()

    def open_folder(self):
        inst = self.app.current_instance()
        if inst:
            folder = instance_dir(inst)
            folder.mkdir(parents=True, exist_ok=True)
            open_path(folder)

    def open_screenshots(self):
        inst = self.app.current_instance()
        if inst:
            ScreenshotsDialog(self.app, inst).exec()

    def choose_import(self):
        path, _filter = QFileDialog.getOpenFileName(
            self.frame, _("Import modpack"), "",
            "Minecraft packs (*.zip *.mrpack);;ZIP archives (*.zip);;Modrinth packs (*.mrpack)")
        if path:
            self.import_archive(path)

    def import_archive(self, path):
        path = str(path)
        existing = [item["name"] for item in self.app.cfg["instances"]]
        self.set_status(_("Importing modpack…"))
        if path.lower().endswith(".mrpack"):
            job = lambda: install_mrpack(Path(path), Path(path).stem, existing, self.app.rep)
        else:
            job = lambda: importers.import_prism_multimc(Path(path), Path(path).stem, existing)

        def done(instance):
            self.app.cfg["instances"].append(instance)
            self.app.cfg["instance"] = instance["name"]
            self.app.save()
            self.app.refresh()
            self.set_status(_("Imported: {name}").format(name=instance["name"]))
        self.app.run_async(job, done)

    def backup(self):
        inst = self.app.current_instance()
        if not inst:
            return
        self.set_status(_("Backing up worlds"))

        def job():
            path = backup.create_backup(inst, "worlds")
            if path is not None:
                backup.prune_backups(inst, int(self.app.cfg.get("auto_backup_keep", 5)))
            return path

        def done(path):
            self.set_status(_("Backup saved: {name}").format(name=path.name) if path
                            else _("No worlds to back up"))
        self.app.run_async(job, done)

    # ---- launching ----
    def start(self, server=None, _auto_retry=False):
        if not _auto_retry:
            self._auto_fix_retry_used = False
        app = self.app
        inst, acc = app.current_instance(), app.current_account()
        if inst and server:
            inst = {**inst, "server": server}
        if app.busy:
            return
        if not inst or not app.manifest:
            app.info(_("Versions are still loading"))
            return
        app.save()
        app.busy = True
        self.play_button.setEnabled(False)
        from ...core.net import CancelToken
        self._cancel_token = CancelToken()
        self.cancel_button.setEnabled(True)
        cfg = dict(app.cfg)
        launcher = GameLauncher(app.manifest, app.rep)
        cancel_token = self._cancel_token

        def job():
            return launcher.run(
                cfg, inst, acc,
                on_java=lambda major: app.ui(self.set_java, major),
                on_start=(lambda: app.ui(app.window.hide)) if cfg["hide_launcher"] else None,
                cancel=cancel_token)

        def finished(code):
            app.busy = False
            self.play_button.setEnabled(True)
            self.cancel_button.setEnabled(False)
            self._cancel_token = None
            app.window.show()
            self.download_label.setText(_("No active downloads"))
            self.set_status(_("Ready") if code == 0 else
                            _("Game exited with code {code}").format(code=code))
            if code != 0:
                hints = crash.analyze(launcher.log_tail)
                plan = crash.auto_fix_plan(launcher.log_tail, app.cfg, inst, total_ram_mb())
                if (plan["actions"] and not self._auto_fix_retry_used and app.ask(
                        "\n".join(plan["actions"]) + "\n\n" +
                        _("Apply these fixes and retry once?"))):
                    self._auto_fix_retry_used = True
                    app.cfg.update(plan["changes"])
                    app.save()
                    self.start(_auto_retry=True)
                else:
                    app.warn("\n\n".join(hints) if hints
                             else _("The game crashed. See the console for details."))

        def failed(_exc):
            app.busy = False
            self.play_button.setEnabled(True)
            self.cancel_button.setEnabled(False)
            self._cancel_token = None
            app.window.show()

        app.run_async(job, finished, failed)
