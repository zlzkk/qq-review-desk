"""QQ Mail over TLS, read-only INBOX, selected text parts only.

Cache and mail metadata live in memory. No debug or transcript logging.
"""
from __future__ import annotations

import base64
import binascii
import imaplib
import quopri
import re
import socket
import ssl
import threading
from datetime import datetime,timedelta
from dataclasses import dataclass,field
from email.utils import parsedate_to_datetime

from deadlines import CN
from reviews import read_header,may_be_review,plain_body,extract,Event

HOST = "imap.qq.com"
PORT = 993
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FIELDS = "(UID INTERNALDATE BODY.PEEK[HEADER.FIELDS (DATE FROM SUBJECT MESSAGE-ID REFERENCES IN-REPLY-TO)])"
MAX_TEXT = 128 * 1024
MAX_HEADERS = 75
VALID_ADDR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}@(qq\.com|vip\.qq\.com|foxmail\.com)",re.I)


class MailError(Exception):
    pass


class LoginError(MailError):
    pass


class Stopped(Exception):
    pass


@dataclass
class Cache:
    scope: tuple = ()
    seen: set = field(default_factory=set)
    events: dict[int,Event] = field(default_factory=dict)
    limited: set = field(default_factory=set)
    missed: int = 0


def normal_address(address):
    address = address.strip()
    if re.fullmatch(r"\d{5,15}",address):
        address += "@qq.com"
    if not VALID_ADDR.fullmatch(address):
        raise LoginError("请填写完整的 QQ 邮箱地址或 QQ 号。支持 qq.com、vip.qq.com 和 foxmail.com。")
    return address.lower()


def auth_code(text):
    value = text.strip()
    if re.fullmatch(r"(?:[A-Za-z0-9]{4} ){3}[A-Za-z0-9]{4}",value):
        value = value.replace(" ","")
    if not re.fullmatch("[A-Za-z0-9]{16}",value):
        raise LoginError("请输入 QQ 邮箱生成的 16 位客户端授权码，不要输入 QQ 密码。")
    return value


def ranges(items,size):
    for i in range(0,len(items),size):
        yield items[i:i+size]


def query(client,method,*args):
    if method not in ("SEARCH","FETCH"):
        raise ValueError("Only SEARCH and FETCH supported")
    code,data = client.uid(method,*args)
    if code != "OK" or data is None:
        raise MailError("QQ 邮箱暂未返回完整数据，请稍后重试或缩短查询时间。")
    return data


def records(data):
    """imaplib splits a response containing a literal into tuples plus a final byte string."""
    parts,literals = [],[]
    for piece in data:
        if piece is None:
            continue
        if isinstance(piece,tuple):
            parts.append(re.sub(rb"\{\d+\}$",b' "literal" ',piece[0]))
            literals.append(piece[1])
            continue
        if not isinstance(piece,bytes):
            continue
        parts.append(piece)
        meta = b" ".join(parts)
        found = re.search(rb"\bUID\s+(\d+)\b",meta,re.I)
        if found:
            yield int(found[1]),meta,literals
        parts,literals = [],[]


def parse_structure(meta):
    """Parse one IMAP BODYSTRUCTURE value with bounded nesting."""
    begin = re.search(rb"\bBODYSTRUCTURE\s+(?=\()",meta,re.I)
    if not begin or len(meta)>512000:
        return []
    pattern = rb'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+'
    tokens = re.finditer(pattern,meta[begin.end():])
    stack = []
    for token in tokens:
        word = token[0]
        if word==b'(':
            if len(stack)>24:
                return []
            stack.append([])
        elif word==b')':
            if not stack:
                return []
            finished = stack.pop()
            if not stack:
                return finished
            stack[-1].append(finished)
        elif stack:
            if word.startswith(b'"'):
                word = re.sub(rb'\\(.)',rb'\1',word[1:-1])
            stack[-1].append(word.decode('ascii','replace'))
    return []


def has_filename(params):
    return isinstance(params,list) and any(isinstance(s,str) and re.match(r"^(?:name|filename)(?:\*|$)",s,re.I)
                                          for s in params[::2])


def is_attached(disposition):
    if not isinstance(disposition,list) or not disposition:
        return False
    return str(disposition[0]).lower()=="attachment" or (len(disposition)>1 and has_filename(disposition[1]))


def text_part(node,path=""):
    """Prefer plain over HTML. Ignore attached messages, files and inline resources."""
    if not node or len(node)<2:
        return None
    if isinstance(node[0],list):
        children = []
        for child in node:
            if not isinstance(child,list):
                break
            children.append(child)
        k = len(children)
        if k>=len(node) or (k+2<len(node) and is_attached(node[k+2])):
            return None
        options = []
        for index,child in enumerate(children,1):
            part = text_part(child,(path+"." if path else "")+str(index))
            if part:
                options.append(part)
                if str(node[k]).lower()!="alternative" or not part[1]:
                    break
        return min(options,key=lambda x:x[1]) if options else None
    if len(node)<8 or str(node[0]).lower()!="text" or str(node[1]).lower() not in ("plain","html"):
        return None
    if has_filename(node[2]) or (len(node)>9 and is_attached(node[9])):
        return None
    charset = ""
    if isinstance(node[2],list):
        for name,value in zip(node[2][::2],node[2][1::2]):
            if str(name).lower()=="charset":
                charset = str(value).lower()
    size = int(node[6]) if isinstance(node[6],str) and re.fullmatch(r"\d{1,12}",node[6]) else 0
    return (path or "1",str(node[1]).lower()=="html",str(node[5]).lower(),charset,size)


def decode_text(raw,encoding,charset):
    if encoding=="base64":
        compact = re.sub(rb"[^a-zA-Z0-9+/=]",b"",raw)
        compact = compact[:len(compact)//4*4] if len(compact)%4==1 else compact
        raw = base64.b64decode(compact+b"===")
    elif encoding=="quoted-printable":
        raw = quopri.decodestring(raw)
    elif encoding not in ("7bit","8bit","binary","nil",""):
        return ""
    charset = charset.lower().replace("_","-")
    if charset in ("gb2312","gbk","x-gbk","cp936"):
        charset = "gb18030"
    allowed = {"utf-8","utf8","us-ascii","ascii","gb18030","big5","iso-8859-1",
               "windows-1252","iso-8859-15","shift-jis","iso-2022-jp","euc-kr","utf-16"}
    codecs = [charset] if charset in allowed else []
    for codec in codecs + ["utf-8","gb18030","windows-1252"]:
        try:
            return raw.decode(codec)
        except (LookupError,UnicodeError):
            pass
    return raw.decode("utf-8","replace")


def _datetime(value):
    try:
        when = parsedate_to_datetime(value)
        if not when.tzinfo:
            when = when.replace(tzinfo=CN)
        return when
    except (ValueError,TypeError,OverflowError,IndexError):
        return None


def mail_dates(meta,header_date):
    hit = re.search(rb'INTERNALDATE\s+"([^"]{12,50})"',meta,re.I)
    stamp = _datetime(hit[1].decode("ascii","replace").strip().replace("-"," ",2)) if hit else None
    sent = _datetime(header_date)
    received = stamp or sent
    if not received:
        return None,None
    # A forwarded or falsified Date header should not move an entire thread.
    if not sent or abs((sent-received).days)>7:
        sent = received
    return received.astimezone(CN),sent


class MailJob:
    def __init__(self):
        self.cancelled = threading.Event()
        self.client = None

    def cancel(self):
        self.cancelled.set()
        try:
            if self.client and self.client.sock:
                self.client.sock.shutdown(socket.SHUT_RDWR)
        except (OSError,AttributeError):
            pass

    def check(self):
        if self.cancelled.is_set():
            raise Stopped()

    def run(self,address,code,days,old,progress):
        address = normal_address(address)
        code = auth_code(code)
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            progress("正在建立加密连接…")
            self.check()
            client = imaplib.IMAP4_SSL(HOST,PORT,ssl_context=context,timeout=25)
            self.client = client
            self.check()
            try:
                client.login(address,code)
            except imaplib.IMAP4.abort:
                raise
            except imaplib.IMAP4.error:
                raise LoginError("登录未通过。请确认已开通 IMAP，并使用该邮箱的有效客户端授权码。已暂停自动重试。") from None
            return self.read(client,address,days,old,progress)
        except ssl.SSLCertVerificationError:
            raise MailError("QQ 邮箱证书校验未通过，已中止。请核对电脑时间和网络。") from None
        except ssl.SSLError:
            raise MailError("无法建立安全的邮件连接，已中止。") from None
        except (socket.timeout,TimeoutError):
            raise MailError("连接超时，请稍后重试。") from None
        except (OSError,imaplib.IMAP4.error,EOFError):
            self.check()
            raise MailError("QQ 邮箱连接中断或服务暂不可用。请检查网络及 IMAP 服务。") from None
        finally:
            if self.client:
                try:
                    if self.client.sock:
                        self.client.sock.settimeout(3)
                    self.client.logout()
                except Exception:
                    try:
                        self.client.shutdown()
                    except Exception:
                        pass
                self.client = None

    def read(self,client,address,days,old,progress):
        self.check()
        if days not in (30,90,180,365):
            raise MailError("查询时间范围不正确。")
        progress("正在只读打开收件箱…")
        status,_ = client.select("INBOX",readonly=True)
        if status!="OK":
            raise MailError("无法只读打开收件箱，未更改任何邮件。")
        _,values = client.response("UIDVALIDITY")
        validity = values[0] if values else None
        scope = (address,validity,days)
        since = datetime.now(CN).date()-timedelta(days=days-1)
        date_spec = f"{since.day:02}-{MONTHS[since.month-1]}-{since.year}"
        data = query(client,"SEARCH",None,"SINCE",date_spec)
        if not data or not isinstance(data[0],bytes):
            raise MailError("邮件列表不完整，请重试。")
        uids = {int(s) for s in data[0].split() if s.isdigit()}
        cache = Cache(scope=scope)
        if validity and old and old.scope==scope:
            cache.seen = old.seen & uids
            cache.events = {k:v for k,v in old.events.items() if k in cache.seen}
            cache.limited = old.limited & cache.seen
        new = sorted(uids-cache.seen,reverse=True)
        choices = {}
        for batch in ranges(new,MAX_HEADERS):
            self.check()
            ids = ",".join(map(str,batch))
            results = query(client,"FETCH",ids,FIELDS)
            for uid,meta,values in records(results):
                if uid not in batch or not values:
                    continue
                try:
                    header = read_header(values[0])
                    if may_be_review(header):
                        received,sent = mail_dates(meta,header.date)
                        if not received:
                            continue
                        choices[uid] = header,received,sent
                    else:
                        cache.seen.add(uid)
                except (ValueError,TypeError,KeyError,UnicodeError,IndexError,OverflowError,RecursionError):
                    continue
            progress(f"已筛选 {len(cache.seen)+len(choices)} / {len(uids)} 封邮件的邮件头")
        for batch in ranges(list(choices),25):
            self.check()
            info = query(client,"FETCH",",".join(map(str,batch)),"(UID BODYSTRUCTURE)")
            parts = {uid:text_part(parse_structure(meta)) for uid,meta,_ in records(info) if uid in batch}
            for uid in batch:
                self.check()
                header,received,sent = choices[uid]
                part = parts.get(uid)
                body,limited = "",True
                try:
                    if part:
                        section,html,encoding,charset,size = part
                        fields = f"(UID BODY.PEEK[{section}]<0.{MAX_TEXT}>)"
                        body_data = query(client,"FETCH",str(uid),fields)
                        for current,_,values in records(body_data):
                            if current==uid and values:
                                raw = values[0][:MAX_TEXT]
                                body = plain_body(decode_text(raw,encoding,charset),html)
                                limited = not body or size>MAX_TEXT or len(raw)>=MAX_TEXT
                                break
                    event = extract(header,body,uid,received,sent=sent,limited=limited)
                    if event:
                        cache.events[uid] = event
                    if limited:
                        cache.limited.add(uid)
                    cache.seen.add(uid)
                except (UnicodeError,ValueError,OverflowError,IndexError,TypeError,RecursionError,binascii.Error):
                    continue
                progress(f"正在分析审稿通知 · {len(cache.seen)} / {len(uids)}")
        cache.missed = len(uids-cache.seen)
        if cache.missed and not cache.seen:
            raise MailError("QQ 邮箱未返回可识别的邮件头，暂时无法统计。")
        return cache
