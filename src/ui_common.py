"""Small native Qt widgets. Untrusted mail strings are displayed as plain text."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QIcon,QPainter,QPixmap,QColor,QPen
from PySide6.QtWidgets import (QLabel,QPushButton,QFrame,QVBoxLayout,QHBoxLayout,
                               QCheckBox,QComboBox)

STYLE = """
QWidget {color:#192c38; font: 14px "Microsoft YaHei UI","Microsoft YaHei","Segoe UI";}
QLabel {background:transparent;}
QMainWindow, QDialog {background:#f4f7fa;}
QFrame#surface, QFrame#topbar, QFrame#footer {background:#ffffff;}
QFrame#surface {border:1px solid #dee6eb;border-radius:15px;}
QFrame#topbar {border-bottom:1px solid #e2e9ed;}
QFrame#footer {border-top:1px solid #e2e9ed;}
QFrame#info {background:#e9f5f2;border-radius:13px;}
QLabel#title {font-size:20px;font-weight:700; color:#142b38;}
QLabel#h1 {font-size:25px;font-weight:700; color:#132e3a;}
QLabel#h2 {font-size:16px;font-weight:650;}
QLabel#muted {font-size:13px; color:#637788;}
QLabel#caption {font-size:12px;color:#637788;}
QLabel#tag {color:#096c5c;background:#e4f6ef;border-radius:7px;font-size:12px;font-weight:600;padding:5px 10px;}
QLabel#alert {color:#a93723;background:#fff0e8;border-radius:8px;font-size:13px;padding:9px 12px;}
QLabel#notice {color:#1a654e;background:#e8f6ef;border-radius:7px;font-size:13px;padding:8px 11px;}
QLabel#step {font-size:13px;font-weight:700;background:#d0ebe3;color:#146652;border-radius:12px;}
QLabel#bignum {font-size:28px;font-weight:700;}
QLabel#meta {font-size:12px;font-weight:600;color:#446071;}
QPushButton {font-weight:500;background:white;border:1px solid #d5dfe6;border-radius:8px;padding:8px 14px;min-height:18px;}
QPushButton:hover {border-color:#399484;background:#f6fcf9;color:#076958;}
QPushButton:pressed {background:#e0f1ed;}
QPushButton:focus {border:1px solid #148975;}
QPushButton#primary {background:#087767;color:#fff;border:1px solid #087767;font-weight:600;}
QPushButton#primary:hover {background:#056658;}
QPushButton#primary:pressed {background:#004f42;}
QPushButton#quiet {background:transparent;color:#557083;border:1px solid transparent;padding:7px 9px;}
QPushButton#quiet:hover {background:#eaf4f2;color:#075e51;}
QPushButton#link {border:0;background:transparent;color:#08695c;padding:3px 0;text-align:left;font-weight:600;}
QPushButton#link:hover {color:#054e44;text-decoration:underline;}
QPushButton:disabled,QPushButton#primary:disabled {color:#8b9ca7;background:#e8edef;border-color:#dce6eb;}
QLineEdit,QComboBox,QDateEdit,QTimeEdit {background:white;border:1px solid #cddce4;border-radius:7px;padding:7px 10px;min-height:21px;selection-background-color:#138775;}
QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QTimeEdit:focus {border:1px solid #198c79;}
QLineEdit:disabled,QComboBox:disabled,QDateEdit:disabled,QTimeEdit:disabled{background:#eff3f6;color:#83939d;}
QComboBox QAbstractItemView {background:white;outline:0;border:1px solid #dce4ea;padding:4px;selection-background-color:#e5f4ef;selection-color:#12634e;}
QComboBox::drop-down,QDateEdit::drop-down {border:none;width:20px;}
QCheckBox {font-size:13px;color:#445f6c;spacing:7px;background:transparent;}
QCheckBox::indicator {width:16px;height:16px;background:#fff;border:1px solid #91a9b8;border-radius:4px;}
QCheckBox::indicator:checked {background:#087767;border-color:#087767;}
QCheckBox::indicator:disabled {background:#e5ecef;border-color:#c9d6dd;}
QCheckBox:focus {color:#006457;}
QTableWidget {outline:none;gridline-color:#e7edf1;border:0;background:white;alternate-background-color:#fafcfd;selection-background-color:#e9f6f2;selection-color:#113d34;}
QTableWidget::item {border:none;border-bottom:1px solid #ebf0f3;padding:5px 8px;}
QTableWidget::item:hover {background:#eff8f6;}
QHeaderView::section {background:#f5f8fa;border:0;border-bottom:1px solid #e3eaed;text-align:left;padding:9px;font-size:12px;font-weight:600;color:#5c7482;}
QFrame#tile{border:1px solid #dfe7eb;border-radius:12px;background:white;}
QFrame#tile:hover{border-color:#7ab0a8;}
QFrame#tile[active="true"] {background:#e7f5f1;border:2px solid #268979;}
QFrame#tile:focus {border:2px solid #227d71;}
QToolTip,QMenu,QCalendarWidget,QCalendarWidget QAbstractItemView{background:white;color:#18383e;border:1px solid #d7e5e7;}
QMenu{padding:4px;}
QMenu::item{padding:6px 14px;}
QMenu::item:selected {background:#e7f5f1;}
QScrollBar:vertical {background:#fafcfd;width:10px;margin:1px;}
QScrollBar::handle:vertical {background:#c6d3dc;min-height:25px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QCalendarWidget QWidget#qt_calendar_navigationbar {background:#117965;}
QCalendarWidget QToolButton {color:white;}
"""


def icon():
    output = QIcon()
    for size in (16,24,32,48,64,128,256):
        px = QPixmap(size,size)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size/64,size/64)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#087767"))
        p.drawRoundedRect(QRectF(0,0,64,64),15,15)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(10,16,44,32),5,5)
        p.setPen(QPen(QColor("#087767"),3.5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.drawLine(12,20,32,35)
        p.drawLine(32,35,52,20)
        p.setBrush(QColor("#d0f4dd"))
        p.drawEllipse(QRectF(31,31,28,28))
        p.drawLine(39,45,43,49)
        p.drawLine(43,49,51,41)
        p.end()
        output.addPixmap(px)
    return output


class Check(QCheckBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isChecked() and self.isEnabled():
            p=QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("white"),2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            y=self.height()//2
            p.drawLine(4,y,8,y+3)
            p.drawLine(8,y+3,14,y-4)
            p.end()


class Picker(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#627f8a"),1.6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x,y=self.width()-12,self.height()//2
        p.drawLine(x-4,y-2,x,y+2)
        p.drawLine(x,y+2,x+4,y-2)
        p.end()


def label(text="",style="",wrap=False):
    w=QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setObjectName(style)
    if wrap:
        w.setWordWrap(True)
    return w


def button(text,callback,style=""):
    b=QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(callback)
    return b


def box(parent=None,*,horizontal=False,pad=0,gap=10):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setSpacing(gap)
    if isinstance(pad,int):
        pad = (pad,)*4
    layout.setContentsMargins(*pad)
    return layout


def surface(kind="surface"):
    f=QFrame()
    f.setObjectName(kind)
    return f


def configure(app):
    app.setApplicationName("审稿清单")
    app.setOrganizationName("ReviewDeskQQ")
    app.setStyle("Fusion")
    app.setWindowIcon(icon())
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)


def account_hint(address):
    local,host = address.split("@",1)
    return local[:1] + "•••" + (local[-1:] if len(local)>2 else "") + "@" + host


class Tile(QFrame):
    def __init__(self,title,description,colour,action):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setFocusPolicy(Qt.StrongFocus)
        self.action = action
        lay = box(self,pad=(17,11,17,12),gap=3)
        line=box(horizontal=True)
        line.addWidget(label(title,"h2"))
        self.number=label("—","bignum")
        self.number.setStyleSheet("color:"+colour)
        line.addStretch()
        line.addWidget(self.number)
        lay.addLayout(line)
        self.description = label(description,"caption")
        lay.addWidget(self.description)

    def activate(self,active):
        self.setProperty("active",active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseReleaseEvent(self,e):
        if e.button()==Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.action()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Return,Qt.Key_Space,Qt.Key_Enter):
            self.action()
            e.accept()
        else:
            super().keyPressEvent(e)
