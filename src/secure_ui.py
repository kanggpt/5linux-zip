# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Explicit user-driven protection dialog. The original ZIP always stays local."""
from pathlib import Path
import os
from threading import Thread
import time
from desktop import Gtk, GLib, Pango, tr, box, add, text, button
from core import Problem
from keycheck import display
import protection


def note(parent):
    label = text(parent,'','footnote')
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_max_width_chars(53)
    return label


class Protect:
    def __init__(self, owner, path=None):
        self.owner = owner
        self.folder = owner.out
        self.busy = False
        self.source = None
        self.mode = None
        self.deadline = 0
        self.d = Gtk.Dialog(title=tr('加密 / 解密','Encrypt / Decrypt'),transient_for=owner.win,
                            modal=True,destroy_with_parent=True,resizable=False)
        self.d.set_name('review')
        self.d.set_default_size(535,-1)
        self.d.connect('delete-event',lambda *_:self.busy)
        self.d.connect('close',self.on_close)
        panel = box(self.d.get_content_area(),True,12,True)
        panel.set_border_width(18)
        self.fields = box(panel,True,10)
        row = box(self.fields)
        self.title = text(row,tr('创建加密副本','Create an encrypted copy'),'strong',True)
        button(row,tr('选择文件…','Choose file…'),lambda:self.choose(False))
        self.name = text(self.fields,'','file',True)
        self.method = add(self.fields,Gtk.ComboBoxText())
        self.method.append('offline',tr('密码加密 · 不限时','Password only  ·  No expiry'))
        self.method.append('first',tr('首次打开保护 · 离线','First Open Protection  ·  Offline'))
        self.method.append('quick',tr('首次打开保护 · 1 分钟试用','First Open Protection  ·  1-minute trial'))
        self.method.set_active_id('offline')
        self.duration = box(self.fields)
        text(self.duration,tr('从生成时起','From creation'))
        self.hours = add(self.duration,Gtk.SpinButton.new_with_range(1,protection.MAX_HOURS,1))
        self.hours.set_value(24)
        text(self.duration,tr('小时内首次解密，最多 7 天','hours to first open, up to 7 days'))
        self.info = note(self.fields)
        pwrow = box(self.fields)
        text(pwrow,tr('密码','Passphrase'),'strong',True)
        self.pwhint = text(pwrow,tr('12 至 256 个字符','12 to 256 characters'),'footnote')
        self.pw = self.entry(tr('密码 · 12 至 256 个字符','Passphrase  ·  12–256 characters'))
        self.confirm = self.entry(tr('再输一次密码','Confirm passphrase'))
        self.show = add(self.fields,Gtk.CheckButton(label=tr('显示密码','Show passphrase')))
        self.show.connect('toggled',lambda b:[e.set_visibility(b.get_active()) for e in (self.pw,self.confirm)])
        destination = box(self.fields)
        text(destination,tr('保存到','Save to'))
        self.dest = text(destination,'','file',True)
        self.set_folder(self.folder)
        button(destination,tr('更改…','Change…'),lambda:self.choose(True))
        self.status = note(panel)
        self.status.set_selectable(True)
        self.status.set_size_request(-1,24)
        self.actions = box(panel)
        self.open_folder = button(self.actions,tr('打开目录','Open folder'),lambda:owner.open(self.folder))
        add(self.actions,Gtk.Label(),True)
        self.cancel = button(self.actions,tr('关闭','Close'),lambda:self.d.response(Gtk.ResponseType.CANCEL))
        self.go = button(self.actions,'',self.submit,'suggested-action')
        self.method.connect('changed',self.refresh)
        self.d.show_all()
        self.set_source(path)
        self.timer = GLib.timeout_add(500,self.tick)
        self.d.connect('destroy',lambda *_:GLib.source_remove(self.timer))

    def on_close(self,*args):
        if self.busy:
            self.d.stop_emission_by_name('close')

    def entry(self,placeholder):
        e = add(self.fields,Gtk.Entry())
        e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        e.set_visibility(False)
        e.set_placeholder_text(placeholder)
        e.get_accessible().set_name(placeholder)
        e.set_max_length(257)
        e.connect('activate',lambda *_:self.submit())
        return e

    def set_folder(self,path):
        self.folder = Path(path).absolute()
        short = self.folder
        if short.is_relative_to(Path.home()):
            short = Path('~') / self.folder.relative_to(Path.home())
        self.dest.set_text(display(str(short)))
        self.dest.set_max_width_chars(33)
        self.dest.set_tooltip_text(display(str(self.folder)))
        if hasattr(self,'open_folder'):
            self.open_folder.set_sensitive(self.folder.is_dir())

    def choose(self,folder):
        dlg = Gtk.FileChooserDialog(title=tr('选择保存目录','Select output folder') if folder else
                                    tr('选择 ZIP 或 5LZ','Select a ZIP or 5LZ'),transient_for=self.d,modal=True,
             action=Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(tr('取消','Cancel'),Gtk.ResponseType.CANCEL,tr('选择','Select'),Gtk.ResponseType.OK)
        dlg.set_local_only(True)
        if not folder:
            filt = Gtk.FileFilter()
            filt.set_name('ZIP / 5LZ')
            for pat in ('*.[zZ][iI][pP]','*.5[lL][zZ]'):
                filt.add_pattern(pat)
            dlg.add_filter(filt)
            everything = Gtk.FileFilter()
            everything.set_name(tr('所有文件','All files'))
            everything.add_pattern('*')
            dlg.add_filter(everything)
        if self.folder.is_dir():
            dlg.set_current_folder(str(self.folder))
        try:
            if dlg.run() == Gtk.ResponseType.OK and dlg.get_filename():
                (self.set_folder if folder else self.set_source)(Path(dlg.get_filename()))
        finally:
            dlg.destroy()

    def reset_pw(self):
        self.show.set_active(False)
        self.pw.set_text('')
        self.confirm.set_text('')

    def set_source(self,path):
        self.reset_pw()
        self.source = self.mode = None
        self.deadline = 0
        self.status.set_text('')
        if path:
            path = Path(path).absolute()
            try:
                if path.is_symlink() or not path.is_file() or path.suffix.lower() not in ('.zip','.5lz'):
                    raise Problem(tr('请选择一个 ZIP 或 5LZ 文件。','Choose a single ZIP or 5LZ file.'))
                if path.suffix.lower() == '.5lz':
                    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW),'rb') as src:
                        self.mode,_,self.deadline = protection.metadata(src.read(protection.FIRST_HEADER))
                self.source = path
            except (Problem,OSError) as exc:
                self.status.set_text(str(exc) if isinstance(exc,Problem) else tr('无法读取文件。','Cannot read file.'))
        self.name.set_max_width_chars(42)
        self.name.set_text(display(self.source.name) if self.source else
                           tr('请选择 ZIP 或 .5lz 文件 · ZIP 上限 64 MiB','Select a ZIP or .5lz file  ·  ZIP limit 64 MiB'))
        self.method.set_active_id('offline')
        self.refresh()
        if self.source:
            self.pw.grab_focus()

    def tick(self):
        if self.deadline and not self.busy:
            self.refresh()
        return GLib.SOURCE_CONTINUE

    def refresh(self,*_):
        locked = self.mode is not None
        kind = self.method.get_active_id()
        timed = self.mode == protection.FIRST or (not locked and kind in ('first','quick'))
        self.title.set_text(tr('解密为新的 ZIP','Restore a new ZIP') if locked else tr('创建加密副本','Create an encrypted copy'))
        self.go.set_label(tr('解密','Decrypt') if locked else tr('加密副本','Encrypt copy'))
        self.go.set_sensitive(bool(self.source))
        self.method.set_visible(not locked)
        self.duration.set_visible(not locked and kind == 'first')
        self.confirm.set_visible(not locked)
        self.open_folder.set_sensitive(self.folder.is_dir())
        if timed and locked:
            left = self.deadline - int(time.time())
            if left > 0:
                tip = tr('首次解密截止  ','First open by  ')+protection.pretty(self.deadline)
                if left <= 90:
                    tip += tr(f'  ·  剩余 {left} 秒',f'  ·  {left}s left')
                tip += tr('\n成功保存 ZIP 后，本账户不再限时。再次解密仍需密码。',
                          '\nSave the ZIP once to lift the deadline for this profile. Keep the passphrase.')
            else:
                tip = tr('首次打开期限已过。已在此账户解锁过的副本仍可用原密码打开。',
                         'First-open deadline passed. Previously unlocked here? Use the same passphrase.')
        elif timed:
            tip = tr('从生成副本时计时。首次成功解密后，本账户不再限时。仅依据本机时钟，无法防止改时钟。只发 .5lz，密码另发。',
                     'Starts at creation. First successful decryption lifts the deadline for this profile. Clock changes can bypass it. Send only the .5lz and share the passphrase separately.')
        elif locked:
            tip = tr('离线解密。原文件和同名 ZIP 都会保留。','Offline decryption. The attachment and existing ZIPs are kept.')
        else:
            tip = tr('离线生成 .5lz 副本，原 ZIP 保留。仅发送副本，密码另行告知。忘记密码无法找回。',
                     'Keep the original ZIP. Send only the .5lz copy and share its passphrase separately. There is no password reset.')
        self.info.set_text(tip)

    def submit(self):
        if self.busy or not self.go.get_sensitive() or self.source is None:
            return
        password = self.pw.get_text()
        if not self.mode and password != self.confirm.get_text():
            self.status.set_text(tr('两次密码不一致。','Passphrases do not match.'))
            self.confirm.grab_focus()
            return
        source,folder,mode = self.source,self.folder,self.mode
        method = self.method.get_active_id()
        self.hours.update()
        hours = self.hours.get_value_as_int() if method == 'first' else None
        self.busy = True
        self.reset_pw()
        self.fields.set_sensitive(False)
        self.actions.set_sensitive(False)
        self.status.set_text(tr('处理中…','Working…'))
        def work():
            try:
                if mode:
                    result = protection.decrypt(source,folder,password,expected_mode=mode)
                else:
                    result = protection.encrypt(source,folder,password,hours=hours,quick=method=='quick')
            except Problem as err:
                GLib.idle_add(self.finish,None,str(err))
            except Exception:
                GLib.idle_add(self.finish,None,tr('操作未完成，请检查可用空间、权限和依赖。',
                                                   'Could not finish. Check space, permissions and dependencies.'))
            else:
                GLib.idle_add(self.finish,result,'')
        Thread(target=work,daemon=True).start()

    def finish(self,result,error):
        self.busy = False
        self.fields.set_sensitive(True)
        self.actions.set_sensitive(True)
        self.owner.refresh()
        if result:
            self.set_source(result.path)
            msg = tr('已保存  ','Saved  ')+display(result.path.name)
            if result.warning:
                msg += '\n'+result.warning
            elif result.path.suffix == '.zip':
                if result.mode == protection.FIRST:
                    msg += '\n'+tr('本账户已解除时限。附件仍需密码。保留解密出的 ZIP 即可长期使用。',
                                   'Unlocked here. The attachment still needs a password. The saved ZIP has no expiry.')
                else:
                    msg += '\n'+tr('已解密的 ZIP 可长期保存。','The restored ZIP has no expiry.')
            self.status.set_text(msg)
        else:
            self.status.set_text(error)
            self.pw.grab_focus()
        return GLib.SOURCE_REMOVE

    def run(self):
        try:
            self.d.run()
        finally:
            self.reset_pw()
            self.d.destroy()
