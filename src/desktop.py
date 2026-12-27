# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""GTK desktop for the Ubuntu-compatible build. All attachment processing is offline."""
from pathlib import Path
from threading import Event, Thread
import sys
import zipfile
import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, Pango
from core import ZIP_VERSION as VERSION, Settings, tr
import jobs
import core
from keycheck import display


def resource(name):
    if getattr(globals().get('__loader__'), 'archive', None):
        with zipfile.ZipFile(__loader__.archive) as archive:
            return archive.read(name)
    p = Path(__file__).with_name(name)
    return (p if p.is_file() else p.parent.parent / 'icons' / name).read_bytes()


def logo():
    loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
    loader.set_size(54, 54)
    loader.write(resource('5linux-zip.svg'))
    loader.close()
    return loader.get_pixbuf()


def add(parent, widget, expand=False, css=None):
    if css:
        widget.get_style_context().add_class(css)
    parent.pack_start(widget, expand, True, 0)
    return widget


def box(parent, vertical=False, gap=10, expand=False, css=None):
    direction = Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
    return add(parent, Gtk.Box(orientation=direction, spacing=gap), expand, css)


def text(parent, value, css=None, expand=False):
    item = Gtk.Label(label=value, xalign=0)
    if expand:
        item.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        item.set_width_chars(8)
    return add(parent, item, expand, css)


def button(parent, title, action, css=None, tip=None):
    item = add(parent, Gtk.Button(label=title), css=css)
    item.connect('clicked', lambda unused: action())
    if tip:
        item.set_tooltip_text(tip)
    return item


def update_label(item, value):
    item.set_text(value)
    item.set_tooltip_text(value)


class Window:
    def __init__(self, opts, paths, use_saved=True):
        self.win = Gtk.Window(title='5Linux Zip')
        self.win.set_name('main')
        self.win.set_default_size(920, 668)
        self.win.set_position(Gtk.WindowPosition.CENTER)
        self.win.connect('delete-event', self.close)
        self.win.connect('destroy', lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        self.win.drag_dest_set(Gtk.DestDefaults.ALL, None, Gdk.DragAction.COPY)
        self.win.drag_dest_add_uri_targets()
        self.win.connect('drag-data-received', self.drop)
        self.items, self.rows, self.stop, self.exiting = [], {}, None, False
        self.review_window = None
        self.extract = opts.extract
        self.queues = {False: [], True: []}
        self.out = opts.out
        self.config = Path(GLib.get_user_config_dir())/'5Linux'/'zip-gtk-folder'
        if use_saved:
            try:
                path = Path(self.config.read_text('utf-8'))
                if path.is_absolute() and path.is_dir():
                    self.out = path
            except (OSError, ValueError):
                pass
        self.build(opts, paths)

    def build(self, opts, paths):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        outer.set_name('shell')
        outer.set_border_width(20)
        self.win.add(outer)
        top = box(outer, gap=14)
        try:
            image = logo()
            self.win.set_icon(image)
            add(top, Gtk.Image.new_from_pixbuf(image))
        except GLib.Error:
            pass
        brand = box(top, True, 4, True)
        title = box(brand)
        text(title, '5Linux Zip', 'title')
        text(title, VERSION, 'tag')
        text(brand, tr('批量压缩、解压与离线加密，原件保留。', 'Create, extract and protect ZIPs offline.'), 'quiet')
        text(top, tr('本机处理', 'On device'), 'quiet')
        self.language = add(top, Gtk.ComboBoxText())
        for code, name in zip(core.LANGUAGES, core.language_names()):
            self.language.append(code, name)
        self.language.set_active_id(core.LANGUAGE)
        self.language.set_tooltip_text('Language · 语言')
        self.language.connect('changed', self.change_language)
        button(top, tr('帮助', 'Help'), self.help)
        self.modes = box(outer, gap=6)
        self.create_mode = button(self.modes, tr('压缩', 'Create ZIPs'), lambda: self.switch(False))
        self.extract_mode = button(self.modes, tr('解压', 'Extract ZIPs'), lambda: self.switch(True))
        self.mode_note = text(self.modes, '', 'quiet', True)
        self.secure = button(self.modes, tr('加密 / 解密','Encrypt / Decrypt'), self.protect, 'tint')
        area = box(outer, True, 12, True, 'card')
        self.bar = box(area, gap=7)
        self.count = text(self.bar, '', 'strong', True)
        self.clear = button(self.bar, tr('清空', 'Clear'), self.clear_all)
        self.pick_files = button(self.bar, tr('添加文件', 'Add files'), lambda: self.choose('files'))
        self.pick_folders = button(self.bar, tr('添加文件夹', 'Add folders'), lambda: self.choose('folders'), 'tint')
        self.import_children = button(self.bar, tr('导入子文件夹', 'Import subfolders'), lambda: self.choose('children'))
        self.import_zips = button(self.bar, tr('导入文件夹中的 ZIP', 'Import ZIP folder'), lambda: self.choose('archives'))
        self.empty = add(area, Gtk.Label(label=tr('拖入文件或文件夹，分别生成 ZIP', 'Drop folders or files here')), True, 'drop')
        self.scroll = add(area, Gtk.ScrolledWindow(), True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_min_content_height(148)
        self.table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.scroll.add(self.table)

        self.options = box(outer, True, 13, False, 'card')
        self.form = form = box(self.options, gap=20)
        text(form, tr('压缩选项', 'Options'), 'strong')
        def setting(title, value):
            c = add(form, Gtk.CheckButton(label=title))
            c.set_active(value)
            c.connect('toggled', self.reset_checks)
            return c
        self.win_names = setting(tr('检查 Windows 文件名', 'Windows names'), opts.windows)
        self.hidden = setting(tr('包含隐藏项', 'Include hidden items'), opts.hidden)
        self.fast = setting(tr('快速打包', 'Fast mode'), opts.fast)
        self.fast.set_tooltip_text(tr('直接存储常见照片、视频和压缩包，结果可能略大。', 'Store common media as-is. Archives may be larger.'))
        guard = text(form, tr('密钥检查已开', 'Key check on'), 'quiet')
        guard.set_tooltip_text(tr('打包前在本机检查文件名和文本。不会上传或验证密钥。', 'Checks names and text locally before packing. No uploads or credential validation.'))
        self.extract_note = text(self.options, tr('逐一校验文件内容。重名文件夹自动编号，压缩包原件会保留。',
            'Files are verified during extraction. Existing folders are kept and new copies are numbered.'), 'quiet', True)
        dest = box(self.options)
        text(dest, tr('保存到', 'Save to'), 'strong')
        self.folder = text(dest, '', 'quiet', True)
        self.show_folder()
        button(dest, tr('更改位置', 'Change'), lambda: self.choose('output'))

        bottom = box(outer)
        status = box(bottom, True, 5, True)
        self.summary = text(status, '', 'quiet', True)
        self.meter = add(status, Gtk.ProgressBar())
        self.open_btn = button(bottom, tr('打开目录', 'Open folder'), lambda: self.open(self.out))
        self.check_btn = button(bottom, tr('批量预检', 'Check list'), lambda: self.start(True), 'tint')
        self.start_btn = button(bottom, '', lambda: self.start(False), 'primary')
        self.win.show_all()
        self.mode_ui()
        self.add_paths(paths)

    def protect(self, path=None):
        if self.stop is not None:
            return
        from secure_ui import Protect
        if path is None and len(self.items) == 1:
            item = self.items[0]
            path = item.path if self.extract else item.result
        Protect(self,path).run()

    def mode_ui(self):
        for card, flag in ((self.create_mode, False), (self.extract_mode, True)):
            ctx = card.get_style_context()
            if flag == self.extract:
                ctx.add_class('selected')
            else:
                ctx.remove_class('selected')
        for widget in (self.form, self.pick_folders, self.import_children):
            widget.set_visible(not self.extract)
        self.import_zips.set_visible(self.extract)
        self.extract_note.set_visible(self.extract)
        self.pick_files.set_label(tr('添加 ZIP', 'Add ZIPs') if self.extract else tr('添加文件', 'Add files'))
        self.empty.set_text(tr('拖入一个或多个 ZIP，或拖入包含 ZIP 的文件夹', 'Drop ZIP files or a folder containing ZIPs') if self.extract
                            else tr('拖入文件或文件夹，分别生成 ZIP', 'Drop folders or files here'))
        update_label(self.mode_note, tr('每个 ZIP 解压到独立文件夹', 'One output folder per ZIP') if self.extract
                     else tr('每个项目分别生成 ZIP', 'One ZIP per file or folder'))

    def switch(self, extract):
        if self.stop is not None or self.extract == extract:
            return
        self.queues[self.extract] = self.items
        self.extract = extract
        for row, *_ in self.rows.values():
            row.destroy()
        self.items, self.rows = [], {}
        self.mode_ui()
        self.restore(self.queues[self.extract])

    def restore(self, previous):
        self.add_paths([i.path for i in previous])
        for item, old in zip(self.items, previous):
            item.state, item.note, item.result = old.state, old.note, old.result
            self.paint(item)
        self.refresh()

    def show_folder(self):
        shown = self.out
        if shown.is_relative_to(Path.home()):
            shown = Path('~') / shown.relative_to(Path.home())
        self.folder.set_text(str(shown))
        self.folder.set_tooltip_text(str(self.out))

    def change_language(self, control):
        choice = control.get_active_id()
        if self.stop is not None or choice not in core.LANGUAGES or choice == core.LANGUAGE:
            return
        try:
            core.choose_language('zip', choice, save=True)
        except OSError as exc:
            control.set_active_id(core.LANGUAGE)
            self.message(tr('无法保存语言设置', 'Could not save language'), str(exc))
            return
        opts = Settings(self.out, windows=self.win_names.get_active(), hidden=self.hidden.get_active(),
                        fast=self.fast.get_active())
        previous = self.items
        self.win.get_child().destroy()
        self.items, self.rows = [], {}
        self.build(opts, [])
        self.restore(previous)

    def message(self, title, value, confirm=False):
        dlg = Gtk.MessageDialog(transient_for=self.win, modal=True, destroy_with_parent=True,
            message_type=Gtk.MessageType.QUESTION if confirm else Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.YES_NO if confirm else Gtk.ButtonsType.OK, text=title)
        dlg.format_secondary_text(value)
        try:
            return dlg.run() == Gtk.ResponseType.YES
        finally:
            dlg.destroy()

    def help(self):
        if self.extract:
            self.message('5Linux Zip  '+VERSION, tr(
                '拖入一个或多个 ZIP，或导入文件夹中直接可见的 ZIP。每个压缩包解到独立文件夹，重名自动编号。预检检查目录结构与可用空间，实际解压时逐个校验文件。点击已完成可打开结果。\n\n支持普通存储和 Deflate ZIP。请先在「加密 / 解密」中还原 .5lz。暂不支持传统加密 ZIP、分卷或链接。单个压缩包最多 5 万项、16 GiB。只处理可信来源的文件。',
                'Drop ZIPs or import the visible ZIPs in a folder. Each archive gets a new folder. Check list reviews paths and free space. Extraction also checks file contents. Click Done to open the result.\n\nStore and Deflate ZIPs only. Restore .5lz copies with Encrypt / Decrypt first. Traditional password ZIPs, split archives and links are unsupported. Up to 50,000 entries and 16 GiB per ZIP. Use trusted sources.'))
            return
        self.message('5Linux Zip  '+VERSION, '5Linux  ·  www.5linux.com/zip/\nadmin@5linux.com\n\n' + tr(
            '「加密 / 解密」将一个 ZIP 加密成 .5lz。首次打开保护按本机时间判断。首次成功解密并保存后，本机当前账户保留解锁记录。以后仍需密码。更换设备或清除记录后会重新检查期限。离线期限无法防止改时钟。\n\n添加文件或文件夹，每项分别生成一个 ZIP。导入子文件夹只读取下一层可见目录。\n\n预检与打包都会在本机检查常见私钥、敏感配置文件和文本凭据。不检查嵌套压缩包内容或图片。提醒可能误报或漏报。排除只影响本次 ZIP。请勿分享含有密钥的文件。\n\n批量预检不生成文件。点击状态可查看冲突或打开成品目录。请将 ZIP 保存到源文件夹之外。\n\n默认跳过内部隐藏项。快速打包直接存储常见媒体文件，压缩包可能稍大。所有文件均读回校验。重名结果自动编号，原件保留。',
            'Encrypt / Decrypt protects a ZIP as a .5lz copy. First Open Protection checks the local clock. Saving the first restored ZIP records an unlock for this profile. The password remains required. A new device or lost record means the deadline applies again. Clock changes can bypass this offline limit.\n\nEach input gets its own archive. Import subfolders adds only visible folders one level down.\n\nLocal checks flag common private keys, configuration files and credentials in plain text. Images and nested archives are not inspected. Matches can be wrong or missed. Exclusion affects this ZIP only.\n\nCheck list creates no output. Click a status for details. Save outside the input folder.\n\nNested hidden files are skipped by default. Fast mode stores common media as-is. All entries are verified. Existing results are kept.'))

    def open(self, path):
        try:
            Gtk.show_uri_on_window(self.win, path.as_uri(), Gtk.get_current_event_time())
        except (GLib.Error, ValueError) as exc:
            self.message(tr('无法打开目录', 'Cannot open folder'), str(exc))

    def choose(self, mode):
        action = Gtk.FileChooserAction.OPEN if mode == 'files' else Gtk.FileChooserAction.SELECT_FOLDER
        titles = {'files':tr('添加文件','Add files'), 'folders':tr('添加文件夹','Add folders'),
                  'children':tr('选择包含子文件夹的目录','Select the parent folder'),
                  'output':tr('选择保存位置','Select output folder')}
        titles['archives'] = tr('导入文件夹中的 ZIP', 'Import ZIPs from a folder')
        if self.extract:
            titles['files'] = tr('添加 ZIP', 'Add ZIPs')
        dlg = Gtk.FileChooserDialog(title=titles[mode], transient_for=self.win, action=action, modal=True)
        dlg.add_buttons(tr('取消','Cancel'), Gtk.ResponseType.CANCEL, tr('选择','Select'), Gtk.ResponseType.OK)
        if mode == 'files' and self.extract:
            filt = Gtk.FileFilter()
            filt.set_name('ZIP (*.zip)')
            for suffix in ('zip', 'ziP', 'zIp', 'zIP', 'Zip', 'ZiP', 'ZIp', 'ZIP'):
                filt.add_pattern('*.'+suffix)
            dlg.add_filter(filt)
        dlg.set_local_only(True)
        dlg.set_select_multiple(mode in ('files','folders'))
        if mode == 'output' and self.out.is_dir():
            dlg.set_current_folder(str(self.out))
        try:
            paths = dlg.get_filenames() if dlg.run() == Gtk.ResponseType.OK else []
        finally:
            dlg.destroy()
        if not paths:
            return
        try:
            if mode == 'output':
                self.out = Path(paths[0])
                self.show_folder()
                for item in self.queues[not self.extract]:
                    if item.state in ('checked', 'problem'):
                        item.reset()
                self.reset_checks()
                self.config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                self.config.write_text(str(self.out), encoding='utf-8')
            elif self.extract:
                self.import_archives(paths)
            elif mode == 'children':
                selected = jobs.children(paths[0])
                if selected:
                    self.add_paths(selected)
                else:
                    update_label(self.summary, tr('未找到可导入的子文件夹','No visible subfolders.'))
            else:
                self.add_paths(paths)
        except (ValueError, OSError) as exc:
            self.message(tr('目录访问失败', 'Folder unavailable'), str(exc))

    def drop(self, widget, context, x, y, data, info, when):
        if self.stop is None:
            paths = [Gio.File.new_for_uri(uri).get_path() for uri in data.get_uris() if uri.startswith('file:')]
            self.receive([Path(p) for p in paths if p])

    def receive(self, paths):
        if not paths or self.stop is not None:
            return
        if len(paths)==1 and paths[0].suffix.lower()=='.5lz':
            self.protect(paths[0])
            return
        if not self.extract and not self.items and all(p.suffix.lower()=='.zip' and p.is_file() for p in paths):
            self.switch(True)
        if self.extract:
            self.import_archives(paths)
        else:
            self.add_paths(paths)

    def import_archives(self, paths):
        try:
            zips = jobs.zip_files(paths)
        except (OSError, ValueError) as exc:
            self.message(tr('无法导入', 'Cannot import'), str(exc))
            return
        if zips:
            self.add_paths(zips)
        else:
            update_label(self.summary, tr('没有找到可解压的 ZIP 文件。', 'No ZIP files found.'))

    def add_paths(self, paths):
        if self.stop is not None:
            return
        for item in jobs.collect(paths, (i.path for i in self.items)):
            self.items.append(item)
            row = box(self.table, gap=12, css='entry')
            glyph = 'package-x-generic' if self.extract else ('folder' if item.path.is_dir() else 'text-x-generic')
            add(row, Gtk.Image.new_from_icon_name(glyph, Gtk.IconSize.LARGE_TOOLBAR))
            left = box(row, True, 3, True)
            name = text(left, display(item.path.name or str(item.path)), 'strong', True)
            name.set_tooltip_text(display(str(item.path)))
            desc = text(left, '', 'quiet', True)
            badge = button(row, '', lambda it=item: self.details(it))
            remove = button(row, '×', lambda it=item: self.remove(it), tip=tr('移除','Remove'))
            self.rows[id(item)] = row, desc, badge, remove
            row.show_all()
            self.paint(item)
        self.refresh()

    def details(self, item):
        if item.result:
            self.open(item.result if self.extract else item.result.parent)
        elif item.note:
            self.message(display(item.path.name), item.note)

    def remove(self, item):
        if self.stop is None:
            self.items.remove(item)
            self.rows.pop(id(item))[0].destroy()
            self.refresh()

    def clear_all(self):
        if self.stop is None:
            for row, *_ in self.rows.values():
                row.destroy()
            self.items.clear()
            self.rows.clear()
            self.refresh()

    def reset_checks(self, *_):
        for item in self.items:
            if item.state in ('problem', 'checked'):
                item.reset()
                self.paint(item)
        self.refresh()

    def paint(self, item):
        row, desc, badge, remove = self.rows[id(item)]
        title = {'ready':tr('等待中','Ready'), 'checked':tr('预检通过','Checked'), 'ok':tr('已完成 ↗','Done ↗'),
                 'problem':tr('查看问题','Review'), 'error':tr('查看原因','Details'),
                 'cancel':tr('已取消','Cancelled'), 'active':tr('处理中','Working')}[item.state]
        parent = item.path.parent
        if parent.is_relative_to(Path.home()):
            parent = Path('~') / parent.relative_to(Path.home())
        update_label(desc, (item.note.split('\n',1)[0] if item.note else display(str(parent)))
                     + ('  ·  '+display(item.result.name) if item.result else ''))
        badge.set_label(title)
        badge.set_sensitive(item.state in ('checked','ok','problem','error'))
        ctx = badge.get_style_context()
        for css in ('problem','ok'):
            ctx.remove_class(css)
        if item.state in ('ok','checked'):
            ctx.add_class('ok')
        if item.state in ('problem','error'):
            ctx.add_class('problem')

    def refresh(self):
        n = len(self.items)
        self.empty.set_visible(not n)
        self.scroll.set_visible(bool(n))
        self.count.set_text(tr(f'解压列表   {n}', f'ZIPs to extract   {n}') if self.extract else tr(f'打包列表   {n}',f'Archive queue   {n}'))
        self.clear.set_sensitive(bool(n))
        self.open_btn.set_sensitive(self.out.is_dir())
        self.check_btn.set_sensitive(bool(jobs.plan(self.items, True)))
        self.start_btn.set_sensitive(bool(n))
        left = len(jobs.plan(self.items, True))
        self.start_btn.set_label(tr('重新处理全部','Run all again') if n and not left else
                                 tr('处理剩余项','Run remaining') if left < n else (tr('开始解压','Extract ZIPs') if self.extract else tr('开始打包','Create ZIPs')))
        self.meter.hide()
        counts = []
        for state, label in [('problem', tr('需处理','Issues')), ('error', tr('失败','Failed')),
                             ('ok',tr('已解压','Extracted') if self.extract else tr('已生成','Created')), ('checked',tr('预检通过','Checked')),
                             ('cancel',tr('已取消','Cancelled')), ('ready',tr('等待中','Ready'))]:
            amount = sum(item.state == state for item in self.items)
            if amount:
                counts.append(f'{label} {amount}')
        update_label(self.summary, '   ·   '.join(counts) or tr('保留原件，重名自动编号','Originals kept. Conflicts get a new number.'))

    def request_review(self, alerts, cancel):
        """The worker pauses before creating the temporary ZIP. GTK runs on the main thread."""
        answer = ['skip']
        ready = Event()

        def prompt():
            try:
                if not cancel.is_set() and self.stop is cancel:
                    answer[0] = self.review_dialog(alerts)
            finally:
                ready.set()
            return GLib.SOURCE_REMOVE

        GLib.idle_add(prompt)
        while not ready.wait(.1):
            core.check(cancel)
        return answer[0]

    def review_dialog(self, alerts):
        dialog = Gtk.Dialog(title=tr('打包前检查', 'Review before packing'), transient_for=self.win,
                            modal=True, destroy_with_parent=True)
        dialog.set_name('review')
        dialog.set_default_size(650, 406)
        dialog.set_border_width(12)
        dialog.add_button(tr('跳过此项', 'Skip item'), Gtk.ResponseType.CANCEL)
        dialog.add_button(tr('本次保留…', 'Include this time…'), 2)
        exclude = dialog.add_button(tr('排除后打包', 'Exclude and pack'), 1)
        exclude.get_style_context().add_class('suggested-action')
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        body = dialog.get_content_area()
        body.set_spacing(12)
        body.set_border_width(10)
        count = len(alerts)
        heading = text(body, tr(f'{count} 个文件可能含有密钥或凭据',
                     '1 file may contain secrets' if count == 1 else f'{count} files may contain secrets'), 'warning')
        heading.set_line_wrap(True)
        msg = text(body, tr('以下文件还没有写入 ZIP。排除只影响本次压缩，不会改动原件。',
                  'These files have not been added to the ZIP. Excluding them leaves the originals untouched.'))
        msg.set_line_wrap(True)
        msg.set_max_width_chars(68)
        scroll = add(body, Gtk.ScrolledWindow(), True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(130)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        listing.set_border_width(10)
        scroll.add(listing)
        for alert in alerts[:100]:
            label = text(listing, alert.description())
            label.set_line_wrap(True)
            label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            label.set_max_width_chars(62)
            label.set_selectable(True)
        if count > 100:
            text(listing, tr('只显示前 100 项。排除时将移除所有标记文件。',
                 'Showing the first 100 files. Exclusion applies to all flagged files.'))
        footer = text(body, tr('仅在本机检查，未展示密钥值。请在分享前复核其余文件。',
                    'Local check only. Values are hidden. Review other files before sharing.'), 'footnote')
        footer.set_line_wrap(True)
        footer.set_max_width_chars(72)
        dialog.show_all()
        self.review_window = dialog
        try:
            choice = dialog.run()
        finally:
            self.review_window = None
            dialog.destroy()
        if choice == 1:
            return 'exclude'
        if choice == 2 and self.message(tr('确认将这些文件打包？', 'Include flagged files?'),
                    tr('ZIP 没有加密。收到压缩包的人可以读取这些文件中的密钥或凭据。仅对当前项目生效。',
                       'This ZIP is not encrypted. Recipients can read the credentials. This choice applies to this item only.'), True):
            return 'include'
        return 'skip'

    def start(self, checking):
        if self.stop is not None:
            self.stop.set()
            self.start_btn.set_sensitive(False)
            self.start_btn.set_label(tr('正在取消…','Cancelling…'))
            return
        self.queue = jobs.plan(self.items, checking)
        if not self.queue:
            return
        settings = Settings(self.out, windows=self.win_names.get_active(), hidden=self.hidden.get_active(),
                            fast=self.fast.get_active(), check_only=checking, extract=self.extract, review=self.request_review)
        self.stop = Event()
        for item in self.queue:
            item.reset()
            self.paint(item)
        for control in (self.modes, self.bar, self.options, self.check_btn, self.table, self.language):
            control.set_sensitive(False)
        self.meter.set_fraction(0)
        self.meter.show()
        self.start_btn.set_label(tr('取消任务','Cancel'))
        def post(*msg):
            GLib.idle_add(self.report, *msg)
        Thread(target=jobs.run, args=(self.queue, settings, self.stop, post), daemon=False).start()

    def report(self, index, state, note, result, value):
        if state == 'finished':
            self.stop = None
            for control in (self.modes, self.bar, self.options, self.table, self.language):
                control.set_sensitive(True)
            self.refresh()
            if self.exiting:
                self.win.destroy()
        else:
            item = self.queue[index]
            item.state, item.note, item.result = state, note, result
            self.paint(item)
            self.meter.set_fraction((index + value/100) / len(self.queue))
            update_label(self.summary, f'{index+1} / {len(self.queue)}    {display(item.path.name)}    {value}%')
        return GLib.SOURCE_REMOVE

    def close(self, *_):
        if self.stop is None:
            return False
        if self.message(tr('取消剩余任务并关闭？','Cancel remaining jobs and close?'),
                        tr('已生成的文件会保留。','Finished files will be kept.'), True):
            if self.stop is None:
                return False
            self.exiting = True
            self.stop.set()
        return True


def launch(opts, paths, use_saved=True):
    if not Gtk.init_check([])[0]:
        print(tr('请从桌面环境启动，或使用 --batch。', 'Start in a desktop session or use --batch.'), file=sys.stderr)
        return 2
    GLib.set_application_name('5Linux Zip')
    css = Gtk.CssProvider()
    css.load_from_data(resource('theme.css'))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    attachment = len(paths) == 1 and paths[0].suffix.lower() == '.5lz'
    window = Window(opts, [] if attachment else paths, use_saved)
    if attachment:
        GLib.idle_add(window.protect, paths[0].absolute())
    Gtk.main()
    return 0
