"""Windows desktop entry point for a read-only QQ review inbox."""
from __future__ import annotations
import sys
from dataclasses import replace
from datetime import datetime,timedelta
from queue import Queue,Empty
from threading import Thread
from time import monotonic

from PySide6.QtCore import Qt,QTimer,QLockFile,QDir,QStandardPaths
from PySide6.QtGui import QColor,QBrush
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLineEdit,QHeaderView,
    QStackedWidget,QTableWidgetItem,QMessageBox,QMenu,QSystemTrayIcon)

from ui_common import configure,label,box,button,surface,account_hint,Tile,Check
from dialogs import LoginScreen,Details,table,combo,INTERVALS,RANGES
from reviews import LABELS,combine,sorted_rows
from deadlines import CN
from local_login import LoginStore
from mailbox_qq import MailJob,LoginError,MailError,Stopped,normal_address,auth_code

COLOURS={"danger":"#bc392a","urgent":"#ad6407","normal":"#126a5a","unknown":"#667683"}


class Window(QMainWindow):
    def __init__(self,store=None,job_factory=MailJob):
        super().__init__()
        self.store=store or LoginStore()
        self.job_factory=job_factory
        self.setWindowTitle("审稿清单 · QQ 邮箱")
        self.setMinimumSize(852,580)
        self.resize(946,650)
        self.events=Queue()
        self.job=None
        self.address=self.token=""
        self.cache=None
        self.rows=[]
        self.visible_rows=[]
        self.edits={}
        self.mode="pending"
        self.last=None
        self.next_check=None
        self.error_message=""
        self.login_blocked=False
        self.tray_notice=False
        self._active_days=None
        self._now_minute=None
        self._refresh_after=0
        parent=QWidget()
        self.setCentralWidget(parent)
        layout=box(parent,gap=0)
        top=surface("topbar")
        bar=box(top,horizontal=True,pad=(24,13,23,13),gap=11)
        logo=label()
        logo.setPixmap(QApplication.windowIcon().pixmap(35,35))
        bar.addWidget(logo)
        bar.addWidget(label("审稿清单","title"))
        self.account=label("QQ 邮箱","muted")
        bar.addWidget(self.account)
        bar.addStretch()
        bar.addWidget(label("只读访问","tag"))
        self.hide_btn=button("最小化到托盘",self.to_tray,"quiet")
        self.logout_btn=button("退出登录",self.logout,"quiet")
        for item in [self.hide_btn,self.logout_btn]:
            bar.addWidget(item)
            item.hide()
        layout.addWidget(top)
        self.pages=QStackedWidget()
        self.login=LoginScreen(self.start_login,self.forget)
        self.pages.addWidget(self.login)
        self.dashboard=QWidget()
        self.build_dashboard()
        self.pages.addWidget(self.dashboard)
        layout.addWidget(self.pages,1)
        self.make_tray()
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(250)
        self.load_account()

    def load_account(self):
        try:
            pair = self.store.read()
            if pair:
                self.login.address.setText(normal_address(pair[0]))
                self.login.token.setText(auth_code(pair[1]))
                self.login.keep.setChecked(True)
                self.login.forget.show()
                QTimer.singleShot(10,self.start_login)
        except Exception:
            self.login.forget.show()
            self.login.show_error("无法读取已保存的授权信息。可清除后重新连接。")

    def forget(self):
        try:
            self.store.clear()
            self.login.token.clear()
            self.login.keep.setChecked(False)
            self.login.forget.hide()
            self.login.show_error("")
            return True
        except OSError:
            self.login.show_error("无法清除保存的授权信息，请检查 Windows 账户权限。")
            return False

    def build_dashboard(self):
        layout=box(self.dashboard,pad=(22,16,22,14),gap=13)
        line=box(horizontal=True,gap=10)
        self.sync_info=label("尚未同步","muted",True)
        line.addWidget(self.sync_info,1)
        self.days=combo(RANGES,180)
        self.poll=combo(INTERVALS,10)
        self.days.setAccessibleName("收件箱范围")
        self.poll.setAccessibleName("刷新间隔")
        self.days.activated.connect(self.change_scope)
        self.poll.activated.connect(self.schedule)
        self.refresh_btn=button("立即刷新",self.refresh,"primary")
        for item in (self.days,self.poll,self.refresh_btn):
            line.addWidget(item)
        layout.addLayout(line)
        self.banner=label("","alert",True)
        self.banner.hide()
        layout.addWidget(self.banner)
        cards=box(horizontal=True,gap=12)
        self.tiles={}
        for key,note,color in (
            ("pending","已接审或收到催审","#087968"),
            ("invite","未确认接受的邀请","#2f609c"),
            ("check","稿号或进度不明确","#a96615"),
            ("closed","已交、婉拒或已取消","#526777")):
            tile=Tile(LABELS[key],note,color,lambda k=key:self.switch(k))
            cards.addWidget(tile,1)
            self.tiles[key]=tile
        layout.addLayout(cards)
        panel=surface()
        body=box(panel,pad=(1,0,1,6),gap=0)
        row=box(horizontal=True,pad=(17,12,16,11),gap=10)
        self.list_title=label("待提交","h2")
        self.list_note=label("按截止时间排序","caption")
        row.addWidget(self.list_title)
        row.addWidget(self.list_note)
        row.addStretch()
        self.private=Check("隐藏稿号和来源")
        self.private.toggled.connect(self.paint_rows)
        row.addWidget(self.private)
        self.search=QLineEdit()
        self.search.setPlaceholderText("搜索稿号或来源")
        self.search.setAccessibleName("搜索稿号或来源")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(182)
        self.search.textChanged.connect(self.paint_rows)
        row.addWidget(self.search)
        body.addLayout(row)
        self.table=table(["稿号","期刊或来源","审稿截止时间","距离期限","最近通知"])
        h=self.table.horizontalHeader()
        h.setStretchLastSection(False)
        for n in (0,1):
            h.setSectionResizeMode(n,QHeaderView.Stretch)
        self.table.setColumnWidth(2,188)
        self.table.setColumnWidth(3,127)
        self.table.setColumnWidth(4,153)
        self.table.verticalHeader().setDefaultSectionSize(61)
        self.table.itemDoubleClicked.connect(lambda item:self.details())
        self.table.itemSelectionChanged.connect(self.update_selection)
        self.no_rows=QWidget()
        empty=box(self.no_rows,pad=(20,5,20,10))
        empty.addStretch()
        self.empty_title=label("正在同步…","h2",True)
        self.empty_detail=label("邮箱返回结果前暂不显示数量。","muted",True)
        for item in (self.empty_title,self.empty_detail):
            item.setAlignment(Qt.AlignCenter)
            empty.addWidget(item)
        empty.addStretch()
        self.list_content=QStackedWidget()
        self.list_content.addWidget(self.table)
        self.list_content.addWidget(self.no_rows)
        self.list_content.setCurrentIndex(1)
        body.addWidget(self.list_content,1)
        foot=box(horizontal=True,pad=(17,8,14,4),gap=9)
        self.footnote=label("下一次检查时间将在同步后显示","caption",True)
        foot.addWidget(self.footnote,1)
        self.show_detail=button("详情与纠正",self.details)
        self.show_detail.setEnabled(False)
        foot.addWidget(self.show_detail)
        body.addLayout(foot)
        layout.addWidget(panel,1)
        self.explain=label("仅按所选时段内 IMAP 可见的收件箱通知推断。其他文件夹或未收到确认邮件的任务可能遗漏。","caption",True)
        layout.addWidget(self.explain)
        self.switch("pending")

    def make_tray(self):
        self.tray=QSystemTrayIcon(QApplication.windowIcon(),self)
        self.tray.setToolTip("审稿清单")
        menu=QMenu(self)
        menu.addAction("打开审稿清单",self.restore)
        self.tray_update=menu.addAction("立即刷新",self.refresh)
        menu.addSeparator()
        menu.addAction("退出程序",self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.tray_clicked)

    def tray_clicked(self,reason):
        if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):
            self.restore()

    def to_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
            self.hide()
            if not self.tray_notice:
                self.tray_notice=True
                self.tray.showMessage("审稿清单","程序在托盘运行。右键托盘图标可彻底退出。",QSystemTrayIcon.Information,4000)
        else:
            self.showMinimized()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self.close()

    def closeEvent(self,event):
        # Only an explicit tray action leaves the app running.
        if self.job:
            self.job.cancel()
        self.clock.stop()
        self.tray.hide()
        self.token=""
        self.cache=None
        self.rows.clear()
        event.accept()
        QApplication.instance().quit()

    def start_login(self):
        if self.job or self.pages.currentWidget()!=self.login:
            return
        self.login.show_error("")
        try:
            address=normal_address(self.login.address.text())
            token=auth_code(self.login.token.text())
        except LoginError as ex:
            self.login.show_error(str(ex))
            return
        if not self.login.keep.isChecked() and self.login.forget.isVisible():
            if not self.forget():
                return
        self.address,self.token=address,token
        self.login.token.clear()
        self.days.setCurrentIndex(self.login.days.currentIndex())
        self.poll.setCurrentIndex(self.login.poll.currentIndex())
        self.account.setText(account_hint(self.address))
        self.pages.setCurrentWidget(self.dashboard)
        self.logout_btn.show()
        self.hide_btn.show()
        self.tray.show()
        self.error_message=""
        self.login_blocked=False
        self._refresh_after=0
        self._active_days=None
        self._now_minute=None
        self.search.clear()
        self.switch("pending")
        self.refresh()

    def logout(self):
        if self.job:
            self.job.cancel()
            self.job=None
        self.address=self.token=""
        self.last=self.next_check=None
        self.rows,self.visible_rows=[],[]
        self.cache=None
        self.edits.clear()
        self.login.address.clear()
        self.login.token.clear()
        self.table.clearContents()
        self.table.setRowCount(0)
        self.search.clear()
        self.account.setText("QQ 邮箱")
        self.logout_btn.hide()
        self.hide_btn.hide()
        self.tray.hide()
        self.banner.hide()
        self.login.days.setCurrentIndex(self.days.currentIndex())
        self.login.poll.setCurrentIndex(self.poll.currentIndex())
        self.pages.setCurrentWidget(self.login)
        self.forget()
        self.restore()

    def change_scope(self):
        if self.days.currentData()!=self._active_days:
            self._refresh_after=0
            self.refresh()

    def schedule(self):
        minutes=self.poll.currentData()
        self.next_check=monotonic()+60*minutes if minutes and self.token and not self.login_blocked else None
        self.update_footer()

    def update_footer(self):
        if self.job:
            self.footnote.setText("读取期间可收至托盘，关闭窗口会退出程序。")
            return
        if self.next_check:
            when=datetime.now(CN)+timedelta(seconds=max(0,self.next_check-monotonic()))
            next_label="下次检查 "+when.strftime("%H:%M")
        else:
            next_label="自动检查已暂停"
        if not self.cache:
            self.footnote.setText(next_label)
        else:
            text=f"已筛选 {len(self.cache.seen)} 封邮件  ·  {next_label}"
            if self.cache.limited or self.cache.missed:
                text+=f"  ·  正文受限 {len(self.cache.limited)} 封，未读到 {self.cache.missed} 封"
            self.footnote.setText(text)

    def refresh(self):
        if not self.address or self.job or self.login_blocked or monotonic()<self._refresh_after:
            return
        self.job=self.job_factory()
        self.next_check=None
        self.error_message=""
        self.banner.hide()
        self.sync_info.setText("正在连接…")
        self.days.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        self.tray_update.setEnabled(False)
        self.refresh_btn.setText("查询中…")
        self._refresh_after=monotonic()+12
        self.update_footer()
        self.paint_rows()
        params = (self.job,self.events,self.address,self.token,self.days.currentData(),self.cache)
        Thread(target=self.execute,args=params,daemon=True,name="QQ-IMAP-readonly").start()

    @staticmethod
    def execute(job,queue,address,code,days,cache):
        def progress(text):
            queue.put((job,"progress",text))
        try:
            result=job.run(address,code,days,cache,progress)
            queue.put((job,"success",result))
        except Stopped:
            return
        except LoginError as ex:
            queue.put((job,"auth",str(ex)))
        except MailError as ex:
            queue.put((job,"error",str(ex)))
        except Exception:
            # Never display raw protocol exceptions, message fragments or credentials.
            queue.put((job,"error","有部分数据无法安全处理，查询未完成。请稍后重试或缩短时间范围。"))

    def tick(self):
        for _ in range(200):
            try:
                job,kind,value=self.events.get_nowait()
            except Empty:
                break
            if job is not self.job or not self.job:
                continue
            if kind=="progress":
                self.sync_info.setText(value)
            else:
                self.finish(kind,value)
        if not self.address:
            return
        if not self.job:
            enabled=not self.login_blocked and monotonic()>=self._refresh_after
            if self.refresh_btn.isEnabled()!=enabled:
                self.refresh_btn.setEnabled(enabled)
                self.tray_update.setEnabled(enabled)
            if self.next_check and monotonic()>=self.next_check:
                self.refresh()
        minute = datetime.now(CN).strftime("%Y%m%d%H%M")
        if minute!=self._now_minute:
            self._now_minute=minute
            self.paint_rows()

    def finish(self,kind,value):
        self.job=None
        self.days.setEnabled(True)
        self.refresh_btn.setText("立即刷新")
        if kind=="auth":
            self.login_blocked=True
            address=self.address
            self.logout()
            self.login.address.setText(address)
            self.login.show_error(value)
            self.login.token.setFocus()
            return
        if kind=="success":
            initial=self.cache is None
            before={r.identity:(r.state,r.due) for r in self.rows}
            if self.cache and self.cache.scope[:2]!=value.scope[:2]:
                self.edits.clear()
            self.cache=value
            self.last=datetime.now(CN)
            self._active_days=self.days.currentData()
            self.sync_info.setText(f"收件箱  ·  更新于 {self.last:%m-%d %H:%M}  北京时间")
            if initial and self.login.keep.isChecked():
                try:
                    self.store.save(self.address,self.token)
                except OSError:
                    self.banner.setText("无法保存授权信息。连接仍有效，本次退出后请重新输入。")
                    self.banner.show()
            self.rebuild()
            if initial and not any(r.state=="pending" for r in self.rows):
                for group in ("check","invite","closed"):
                    if any(r.state==group for r in self.rows):
                        self.switch(group); break
            after={r.identity:(r.state,r.due) for r in self.rows}
            if not initial and before!=after and not self.isVisible():
                self.tray.showMessage("审稿清单","审稿状态或期限有变化，请打开清单查看。",QSystemTrayIcon.Information,6000)
        else:
            self.error_message=value
            self.banner.setText(value)
            self.banner.show()
            if self.last:
                self.days.setCurrentIndex(self.days.findData(self._active_days))
                self.sync_info.setText(f"刷新失败  ·  显示 {self.last:%m-%d %H:%M} 的结果")
            else:
                self.sync_info.setText("尚未取得收件箱数据")
            self.paint_rows()
        self.schedule()

    def rebuild(self):
        self.rows=combine(self.cache.events.values()) if self.cache else []
        for i,row in enumerate(self.rows):
            edit=self.edits.get(row.identity)
            if edit:
                uid,state,due=edit
                if row.events[0].uid == uid:
                    self.rows[i]=replace(row,state=state,due=due,reason="已在本次会话中纠正",caution="")
                else:
                    self.edits.pop(row.identity,None)
        self.paint_rows()

    def switch(self,mode):
        self.mode=mode
        for key,tile in self.tiles.items():
            tile.activate(mode==key)
        self.paint_rows()

    def paint_rows(self):
        counts = {name:sum(row.state==name for row in self.rows) for name in LABELS}
        for key,tile in self.tiles.items():
            tile.number.setText(str(counts[key]) if self.cache is not None else "—")
        self.list_title.setText(LABELS[self.mode])
        self.list_note.setText({"pending":"按审稿截止时间排序","invite":"仅显示邀请回复期限",
            "check":"请对照原邮件核对","closed":"按最新通知排序"}[self.mode])
        self.table.horizontalHeaderItem(2).setText({"pending":"审稿截止时间","invite":"邀请回复期限",
            "check":"可能的期限","closed":"结束依据"}[self.mode])
        self.table.horizontalHeaderItem(3).setText("距离期限" if self.mode!="closed" else "通知数")
        hide=self.private.isChecked()
        if self.address:
            self.account.setText("QQ 邮箱" if hide else account_hint(self.address))
        self.search.setVisible(not hide)
        text="" if hide else self.search.text().strip().lower()
        current=[r for r in self.rows if r.state==self.mode and text in (r.key+" "+r.journal).lower()]
        current = (sorted(current,key=lambda r:r.last,reverse=True) if self.mode=="closed"
                   else sorted_rows(current))
        previous=self.table.currentRow()
        selected=self.visible_rows[previous].identity if 0 <= previous < len(self.visible_rows) else None
        self.visible_rows=current
        self.table.setRowCount(0)
        if not current:
            self.list_content.setCurrentWidget(self.no_rows)
            if self.cache is None:
                self.empty_title.setText("暂时无法统计" if self.error_message else "正在读取收件箱…")
                self.empty_detail.setText("查询成功后才显示数量。")
            elif text:
                self.empty_title.setText("未找到匹配的记录")
                self.empty_detail.setText("试试输入稿号的一部分，或清空搜索内容。")
            else:
                self.empty_title.setText("所选范围内没有识别到"+LABELS[self.mode]+"的任务")
                self.empty_detail.setText("可切换上方分类或调整时间范围。请留意待核对及其他文件夹中的邮件。")
            self.show_detail.setEnabled(False)
            return
        self.list_content.setCurrentWidget(self.table)
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(current))
        selected_at=0
        for i,r in enumerate(current):
            if r.identity==selected:
                selected_at=i
            if self.mode=="closed":
                due,remaining,tone=r.reason,f"{len(r.events)} 封","unknown"
            elif r.due:
                due=r.due.value+"\n"+("推算 · " if r.due.estimate else "")+r.due.label
                remaining,tone=r.due.remaining()
            else:
                due="未识别到日期"
                remaining,tone="待核对","unknown"
            key = f"任务 {i+1}" if hide else (r.key or "未识别稿号")
            if r.caution and not hide:
                key+="\n需核对"
            values=[key,"已隐藏" if hide else r.journal,due,remaining,r.last.strftime("%Y-%m-%d\n%H:%M 北京")]
            for j,cell in enumerate(values):
                item=QTableWidgetItem(cell)
                if j==3:
                    item.setForeground(QBrush(QColor(COLOURS[tone])))
                if j==0:
                    font=item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(i,j,item)
        self.table.setUpdatesEnabled(True)
        self.table.selectRow(selected_at)
        self.update_selection()

    def update_selection(self):
        self.show_detail.setEnabled(0<=self.table.currentRow()<len(self.visible_rows) and not self.private.isChecked())

    def details(self):
        index=self.table.currentRow()
        if self.private.isChecked() or not (0<=index<len(self.visible_rows)):
            return
        row=self.visible_rows[index]
        dialog=Details(row,self,row.identity in self.edits)
        if dialog.exec() and dialog.change is not None:
            if dialog.change=="reset":
                self.edits.pop(row.identity,None)
            else:
                self.edits[row.identity]=(row.events[0].uid,*dialog.change)
            self.rebuild()
            latest=next((r for r in self.rows if r.identity==row.identity),None)
            if latest:
                self.switch(latest.state)


def main():
    app=QApplication(sys.argv)
    configure(app)
    lock=QLockFile(QDir(QStandardPaths.writableLocation(QStandardPaths.TempLocation)).filePath("ReviewDeskQQ-app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None,"审稿清单","程序可能已经运行，请检查任务栏或系统托盘。")
        return 0
    window=Window()
    window.show()
    try:
        return app.exec()
    finally:
        lock.unlock()


if __name__=="__main__":
    sys.exit(main())
