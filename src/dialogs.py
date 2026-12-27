"""QQ connection screen and per-record review window."""
from datetime import datetime
from PySide6.QtCore import Qt,QDate,QTime,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget,QLineEdit,QDialog,
                               QTableWidget,QTableWidgetItem,QAbstractItemView,
                               QDateEdit,QTimeEdit)

from deadlines import CN,Due
from reviews import LABELS
from ui_common import label,box,button,surface,Check,Picker

RANGES = (("近 30 天",30),("近 90 天",90),("近 180 天",180),("近 1 年",365))
INTERVALS = (("每 5 分钟",5),("每 10 分钟",10),("每 15 分钟",15),("每 30 分钟",30),("每 60 分钟",60),("仅手动",0))


def combo(options,key):
    w=Picker()
    for text,value in options:
        w.addItem(text,value)
    w.setCurrentIndex(max(0,w.findData(key)))
    return w


def table(headers):
    widget = QTableWidget(0,len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.setFocusPolicy(Qt.StrongFocus)
    widget.setShowGrid(False)
    widget.setWordWrap(False)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(49)
    widget.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    widget.horizontalHeader().setHighlightSections(False)
    widget.horizontalHeader().setStretchLastSection(True)
    widget.setAlternatingRowColors(True)
    return widget


class LoginScreen(QWidget):
    def __init__(self,start,forget):
        super().__init__()
        outer=box(self,pad=(32,12,32,15),gap=10)
        outer.addStretch()
        card=surface()
        card.setMaximumWidth(880)
        row=box(card,horizontal=True,pad=(28,25,24,25),gap=30)
        form=box(gap=9)
        form.addWidget(label("连接 QQ 邮箱","h1"))
        form.addWidget(label("按稿号整理待审任务、邀请和截止时间。","muted"))
        form.addSpacing(6)
        self.address=QLineEdit()
        self.address.setPlaceholderText("QQ 号或完整邮箱地址")
        self.address.setMaxLength(90)
        self.address.setAccessibleName("QQ 邮箱")
        self.token=QLineEdit()
        self.token.setPlaceholderText("16 位客户端授权码")
        self.token.setMaxLength(48)
        self.token.setAccessibleName("客户端授权码")
        self.token.setEchoMode(QLineEdit.Password)
        self.address.returnPressed.connect(self.token.setFocus)
        self.token.returnPressed.connect(start)
        form.addWidget(label("邮箱账号","meta"))
        form.addWidget(self.address)
        form.addWidget(label("IMAP 授权码","meta"))
        form.addWidget(self.token)
        options=box(horizontal=True,gap=16)
        self.days=combo(RANGES,180)
        self.poll=combo(INTERVALS,10)
        for title,widget in (("收件箱范围",self.days),("自动刷新",self.poll)):
            col=box(gap=5)
            widget.setAccessibleName(title)
            col.addWidget(label(title,"meta"))
            col.addWidget(widget)
            options.addLayout(col,1)
        form.addLayout(options)
        self.keep=Check("使用 Windows 账户加密保存登录信息")
        self.keep.setChecked(False)
        form.addWidget(self.keep)
        self.login=button("只读连接并查询",start,"primary")
        self.login.setMinimumHeight(42)
        self.login.setDefault(True)
        form.addWidget(self.login)
        self.forget=button("清除本机保存的登录信息",forget,"link")
        self.forget.hide()
        form.addWidget(self.forget)
        row.addLayout(form,11)
        info=surface("info")
        guide=box(info,pad=(22,22,22,20),gap=13)
        guide.addWidget(label("首次使用","h2"))
        for i,text in enumerate((
                "在 QQ 邮箱网页版的设置中找到“账号与安全”或“第三方服务”。",
                "开启 IMAP 服务，按 QQ 邮箱提示生成客户端授权码。",
                "只在左侧输入授权码。不要填写 QQ 密码，也不要把授权码发给他人。")):
            step=box(horizontal=True,gap=11)
            n=label(str(i+1),"step")
            n.setFixedSize(24,24)
            n.setAlignment(Qt.AlignCenter)
            step.addWidget(n,0,Qt.AlignTop)
            step.addWidget(label(text,wrap=True),1)
            guide.addLayout(step)
        guide.addStretch()
        guide.addWidget(label("程序只读取收件箱，不发信、不点链接、不下载附件。邮件内容不会写入本机文件或发给第三方。","muted",True))
        guide.addWidget(button("打开 QQ 邮箱网页版 ↗",lambda:QDesktopServices.openUrl(QUrl("https://mail.qq.com/")),"link"))
        row.addWidget(info,10)
        outer.addWidget(card,0,Qt.AlignHCenter)
        card.setMinimumWidth(775)
        self.error=label("","alert",True)
        self.error.hide()
        outer.addWidget(self.error)
        outer.addStretch()

    def show_error(self,text):
        self.error.setText(text)
        self.error.setVisible(bool(text))


class Details(QDialog):
    def __init__(self,row,parent,edited=False):
        super().__init__(parent)
        self.row=row
        self.change=None
        self.setWindowTitle("通知详情")
        self.setMinimumWidth(685)
        self.resize(730,575)
        main=box(self,pad=22,gap=12)
        title=box(horizontal=True)
        title.addWidget(label(row.key or "无明确稿号","title"),1)
        title.addWidget(label(LABELS[row.state],"tag"))
        main.addLayout(title)
        main.addWidget(label(row.journal+"    ·    "+row.reason,"muted",True))
        if row.caution:
            main.addWidget(label(row.caution,"alert",True))
        if row.due:
            date_line = ("邀请回复期限" if row.state=="invite" else "邮件期限") + "    " + row.due.value + "    " + row.due.label
            if row.due.original:
                date_line += "\n原文时间    " + row.due.original
            if row.due.estimate:
                date_line += "    （推算）"
            main.addWidget(label(date_line,"notice",True))
        main.addWidget(label("通知时间线 · 最新在前","h2"))
        timeline=table(["收到时间（北京）","识别依据","当时的期限"])
        timeline.setRowCount(len(row.events))
        timeline.setColumnWidth(0,171)
        timeline.setColumnWidth(1,248)
        timeline.verticalHeader().setDefaultSectionSize(37)
        for i,event in enumerate(row.events):
            values=[event.received.strftime("%Y-%m-%d %H:%M"),event.reason,
                    (event.due.value + ("（估）" if event.due.estimate else "")) if event.due else "—"]
            for j,value in enumerate(values):
                timeline.setItem(i,j,QTableWidgetItem(value))
        main.addWidget(timeline,1)
        main.addWidget(label("本次会话内纠正","h2"))
        fields=box(horizontal=True,gap=9)
        self.state=combo([(v,k) for k,v in LABELS.items()],row.state)
        self.change_date=Check("改期限")
        self.chosen=QDateEdit()
        self.chosen.setCalendarPopup(True)
        self.chosen.setDisplayFormat("yyyy-MM-dd")
        dt = row.due.day if row.due else datetime.now(CN).date()
        self.chosen.setDate(QDate(dt.year,dt.month,dt.day))
        self.chosen.setEnabled(False)
        self.change_clock=Check("含时刻")
        self.change_clock.setEnabled(False)
        self.clock=QTimeEdit()
        self.clock.setDisplayFormat("HH:mm")
        self.clock.setTime(QTime.fromString(row.due.clock,"HH:mm") if row.due and row.due.clock else QTime(12,0))
        self.clock.setEnabled(False)
        self.change_date.toggled.connect(self.chosen.setEnabled)
        self.change_date.toggled.connect(self.change_clock.setEnabled)
        self.change_clock.toggled.connect(lambda checked:self.clock.setEnabled(checked and self.change_date.isChecked()))
        self.change_date.toggled.connect(lambda checked:self.clock.setEnabled(checked and self.change_clock.isChecked()))
        for item in [self.state,self.change_date,self.chosen,self.change_clock,self.clock,label("北京时间","caption")]:
            fields.addWidget(item)
        main.addLayout(fields)
        main.addWidget(label("修改仅影响这里的统计，不会回复邮件或提交审稿。收到该稿的新通知后会重新识别。","muted",True))
        buttons=box(horizontal=True)
        if edited:
            buttons.addWidget(button("恢复自动识别",self.reset,"quiet"))
        buttons.addStretch()
        buttons.addWidget(button("关闭",self.reject))
        buttons.addWidget(button("应用纠正",self.apply,"primary"))
        main.addLayout(buttons)

    def reset(self):
        self.change = "reset"
        self.accept()

    def apply(self):
        state=self.state.currentData()
        due=self.row.due
        if self.change_date.isChecked():
            time=self.clock.time().toString("HH:mm") if self.change_clock.isChecked() else ""
            due=Due(self.chosen.date().toPython(),time,"北京时间" if time else "",False,"",bool(time))
        elif (self.row.state=="invite") != (state=="invite"):
            due=None
        if state=="closed":
            due=None
        self.change=(state,due)
        self.accept()
