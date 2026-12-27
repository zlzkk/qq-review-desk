"""Local, rule-based review classification. No document content is retained."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from email import policy
from email.parser import BytesHeaderParser
from email.utils import parseaddr
import re
import unicodedata

from deadlines import Due,deadline

LABELS = {"pending":"待提交","invite":"待答复","check":"待核对","closed":"已结束"}
REVIEW_WORDS = re.compile(
    r"review(?:er|ing|ed|s)?|referee|manuscript|paper (?:number|id|#)|invitation|"
    r"(?:report|comments?) (?:due|received)|peer[- ]?review|reviewer|review request|"
    r"稿件|审稿|外审|审阅|审读|评审|评阅|审回|送审|审理邀请|审稿人|同行评议|约审|审查意见",re.I)
PUBLISHER = re.compile(
    r"(?:^|\.)(?:manuscriptcentral\.com|scholarone\.com|editorialmanager\.com|ieee\.org|"
    r"mdpi\.com|springernature\.com|springer\.com|elsevier\.com|wiley\.com|openreview\.net|"
    r"frontiersin\.org|sagepub\.com|tandf\.co\.uk|acm\.org|sciencedirect\.com|"
    r"hindawi\.com|atyponrex\.com|sciengine\.com|journal\.org\.cn|easychair\.org)$",re.I)
SKIP = re.compile(r"newsletter|webinar|invoice|payment|subscription|book review|review of your purchase|"
                  r"review your (?:order|account|sign[- ]in|profile|subscription|security)|"
                  r"password reset|verification code|login code|验证码|广告推广|订单评价|发票|安全提醒",re.I)
AUTHOR = re.compile(r"(?:decision (?:letter|on|regarding|for)|your (?:paper|manuscript|submission) "
                    r"(?:has been|is |entitled|was )|proofs? (?:of|for)|submission confirmation|"
                    r"submitted your manuscript|revis(?:e|ion) (?:your|of your) manuscript|"
                    r"your article (?:has|is)|revised manuscript received|reviews of your manuscript|"
                    r"您的(?:来稿|稿件|论文|投稿)|投稿确认|投稿成功|录用通知|退稿通知|稿件处理决定|作者校样)",re.I)
CANCEL = re.compile(
    r"(?:review|invitation|assignment|request).{0,45}(?:no longer (?:needed|required|necessary)|"
    r"(?:has been |is |was )?(?:cancelled|canceled|withdrawn|rescinded|revoked|declined|expired))|"
    r"no longer (?:need|require|ask|able to accept).{0,40}(?:review|report|services|assistance)|"
    r"(?:cancel(?:lation)?|withdrawal|rescission|expiration|revocation) of .{0,35}(?:review|invitation)|"
    r"(?:you (?:have )?declined|declining (?:our |the |this )?(?:request|invitation)|"
    r"unable to (?:accept|review) (?:our|the|this)|proceed without your (?:review|report)|"
    r"please (?:stop|disregard) (?:your|our|this) (?:review|request|invitation))|"
    r"取消(?:了)?(?:您的)?(?:审稿|评审|邀请)|撤(?:销|回)(?:了)?(?:对您的)?(?:邀请|审稿|评审)|"
    r"(?:审稿|审稿邀请|审稿任务|评审任务|邀请)(?:已|已经|现已)(?:撤回|撤销|取消|失效|拒绝)|"
    r"不再需要您.{0,9}(?:评审|审稿|审阅)|您已(?:婉拒|拒绝)",re.I)
COMPLETE = re.compile(
    r"(?:thank(?:s| you)(?: very much)? (?:again )?for (?:your (?:valuable |careful |expert |thorough |timely |kind |detailed |constructive )*"
    r"(?:review(?!er|\s+(?:invitation|request))\b|referee report|report on|reviewer report|comments on|assessment of)|"
    r"(?:taking the time (?:to |in ))?(?:reviewing|review of)|(?:submitting|providing|completing|sending|returning) (?:us )?(?:your |a |the )?(?:review|report|comments|assessment)))|"
    r"(?:your (?:peer )?(?:review|report|recommendation|comments|referee report)|reviewer report) "
    r"(?:(?:has been|was|is|has now been) )?(?:successfully )?(?:submitted|received|recorded|completed|acknowledged)|"
    r"(?:we (?:have |have now )?received|receipt of|acknowledg(?:e|ement of|ment of)) (?:your|the) (?:review|referee report|report|recommendation)|"
    r"(?:review|referee report) (?:submission confirmation|completed|submitted|received|acknowledg(?:e)?ment)|"
    r"(?:thank you (?:letter )?to reviewer|reviewer thank[- ]you|certificate of reviewing|review confirmation of receipt)|"
    r"感谢您(?:为.{0,40})?(?:完成|提交|审阅了|评审了|审读了|提供.{0,6}意见|的审稿意见)|"
    r"(?:收到|收悉).{0,12}(?:审稿意见|评审意见|审稿报告|审稿结果)|"
    r"(?:评审意见|审稿意见|外审意见|审稿报告|审稿结果)(?:已|已经)?(?:成功)?(?:提交|收到|录入|返回)|"
    r"审稿(?:完成|回执|致谢)|审毕|评审已完成|审稿费发放",re.I)
ASSIGNED = re.compile(
    r"(?:thank(?:s| you)(?: very much)? (?:again )?for (?:kindly )?(?:agreeing|accepting|undertaking|your agreement|your acceptance)"
    r".{0,95}(?:review|invitation|referee|evaluate))|"
    r"you(?:'ve| have)? (?:kindly )?(?:agreed to (?:review|referee|evaluate)|accepted .{0,45}(?:invitation|review)|been assigned (?:as )?(?:a |the )?reviewer)|"
    r"(?:invitation to review|review invitation).{0,20}(?:accepted|acceptance)|"
    r"(?:review assignment confirmation|reviewer assignment confirmation|confirmation of (?:your )?(?:agreement|acceptance) to review)|"
    r"感谢您(?:的)?(?:同意|接受|承担|应允).{0,25}(?:评审|审稿|审阅|审读|邀请|外审)|"
    r"您(?:已|已经)(?:同意|接受).{0,22}(?:审稿|审阅|评审|审读|外审|邀请)|审稿任务已分配",re.I)
INVITE = re.compile(
    r"(?:invitation (?:for you )?to (?:peer[ -]?)?(?:review|referee|evaluate|assess|act as (?:a )?reviewer)|"
    r"review(?:er)? invitation|invite you to (?:review|referee|assess|serve as (?:a )?reviewer)|"
    r"request (?:for (?:a |your )?(?:peer )?review|to (?:peer )?review)|"
    r"would you (?:be (?:willing|able|available) to )?(?:review|referee)|"
    r"(?:answer|respond to|response to|reply to|considering) (?:our |the |this |my |a )?(?:review )?invitation|"
    r"invitation reminder|(?:accept or decline|agree or decline) (?:this |our |the |my )?(?:invitation|request))|"
    r"(?:审稿|评审|审阅|审读|评阅|外审|送审)(?:任务)?邀请|邀请您.{0,15}(?:审稿|审阅|评审|评阅|外审|审读)|"
    r"约审(?:函|通知)|是否(?:同意|愿意|方便).{0,10}(?:审稿|审阅|评审)|邀请审稿|审稿邀请函",re.I)
REMIND = re.compile(
    r"(?:review(?:er)?(?: report)? (?:is |was |will be |has become |is now |is currently )?(?:due|overdue|past due|reminder|deadline|late|outstanding)|"
    r"reminder (?:for (?:your )?|to (?:complete |submit )?(?:your )?|of (?:your )?)(?:review|referee report)|"
    r"(?:review|reviewer|report).{0,25}(?:due date|extension granted|deadline extended)|"
    r"(?:due date|deadline).{0,34}(?:your |the )?(?:review|report|referee report)|"
    r"(?:complete|submit|send|return|have not (?:yet )?received) your (?:review|report|referee report|recommendation)|"
    r"(?:your )?(?:referee report|report|comments|recommendation).{0,12}(?:overdue|due (?:by|on|in))|"
    r"(?:your )?(?:review|report).{0,25}(?:has been extended|is still outstanding))|"
    r"(?:审稿|评审|评阅|审回|审阅|外审).{0,9}(?:即将到期|催审|已逾期|到期提醒|截止日期|截止时间|延期|催促|超期|延长|提醒)|"
    r"(?:催审(?:函|信|通知)?|催稿提醒|请.{0,18}(?:提交|返回|上传|完成).{0,8}(?:审稿意见|评审意见|评审报告|审稿|审阅))",re.I)
ID_LABEL = re.compile(
    r"(?:manuscript|submission|article|paper|reference|ms\.?)[ \t]*(?:(?:id|number|no\.?|ref\.?|code)\b\s*\.?|#)|"
    r"稿件编号|论文编号|稿件号|稿号|文章编号|稿件编码|稿件ID|编号",re.I)
CODE = re.compile(
    r"(?<![A-Za-z0-9_])((?:[A-Za-z][A-Za-z0-9]{0,18}[-_.]){1,4}"
    r"(?:\d{2,4}[-_.](?:[A-Za-z]{1,6}[-_.])?){0,3}\d{3,10}(?:[._-]?R\d+)?)(?![\w/-])",re.I)
BAD_PREFIX = re.compile(r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|https?|review|due|reminder)[-_.]",re.I)
JOURNAL = re.compile(r"ieee|acm|transactions|letters|journal|springer|elsevier|frontiers|mdpi|proceedings|"
                     r"science|computing|engineering|communications|出版社|期刊|学报|杂志|编辑部",re.I)


def squash(s):
    return re.sub(r"\s+"," ",s).strip()


def normalize_text(text):
    text = unicodedata.normalize("NFKC",text).replace("\u00ad","")
    return re.sub(r"[\u200b-\u200f\ufeff]","",text).translate(str.maketrans("‐‑–—","----"))


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignore = 0
        self.chunks = []

    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","title","head","blockquote","noscript","svg"):
            self.ignore += 1
        elif not self.ignore and tag in ("br","p","li","div","td","tr","h1","h2","hr"):
            self.chunks.append("\n")

    def handle_endtag(self,tag):
        if tag in ("script","style","title","head","blockquote","noscript","svg"):
            self.ignore = max(0,self.ignore-1)
        elif not self.ignore and tag in ("p","li","div","tr","td"):
            self.chunks.append("\n")

    def handle_data(self,data):
        if not self.ignore:
            self.chunks.append(data)


def plain_body(text,is_html=False):
    if is_html:
        parser = PlainHTML()
        parser.feed(text)
        parser.close()
        text = "".join(parser.chunks)
    text = normalize_text(text[:150000].replace("\r\n","\n").replace("\r","\n"))
    text = re.split(r"(?im)^\s*(?:-{2,}\s*(?:original message|原始邮件|原邮件)|On [^\n]{0,200}wrote:|发件人\s*:[^\n]+@)",text,maxsplit=1)[0]
    text = re.sub(r"(?m)^\s*>[^\n]*","",text)
    text = re.sub(r"(?i)\b(?:https?://|www\.)\S+"," ",text)
    return re.sub(r"[ \t]+"," ",re.sub(r"\n+","\n",text)).strip()


def read_header(raw):
    msg = BytesHeaderParser(policy=policy.default).parsebytes(raw,headersonly=True)
    def take(key):
        return squash(normalize_text(str(msg.get(key,""))))[:1024]
    name,addr = parseaddr(take("From"))
    domain = addr.rsplit("@",1)[-1].lower() if "@" in addr else ""
    if not re.fullmatch("[a-z0-9.-]{2,125}",domain):
        domain = ""
    journal = name[:58] if JOURNAL.search(name) else domain or "未注明来源"
    refs = tuple(re.findall(r"<[^\s<>]{1,255}>",take("References")+" "+take("In-Reply-To")))
    mid = re.search(r"<[^\s<>]{1,255}>",take("Message-ID"))
    return Header(take("Subject"),journal,domain,mid.group() if mid else "",refs,take("Date"))


@dataclass(frozen=True)
class Header:
    subject: str
    journal: str
    domain: str = ""
    mid: str = ""
    refs: tuple[str,...] = ()
    date: str = ""


def may_be_review(header):
    if SKIP.search(header.subject):
        return False
    if AUTHOR.search(header.subject) and not COMPLETE.search(header.subject):
        return False
    if REVIEW_WORDS.search(header.subject) or re.search(r"催审|约稿函|专家审查",header.subject):
        return True
    return bool((PUBLISHER.search(header.domain) or JOURNAL.search(header.journal)) and
                re.search(r"request|thank|assignment|remind|due|deadline|extension|accepted|acknowledg|"
                          r"receipt|邀请|致谢|感谢|到期|延期|提醒|确认|任务",header.subject,re.I))


def valid_key(key):
    key = key.strip(" .,:;()[]{}<>\"'#").upper()
    if not re.search(r"\d",key) or BAD_PREFIX.match(key) or len(key)>82:
        return ""
    if re.fullmatch(r"20\d\d[-./]\d{1,2}[-./]\d{1,2}",key) or re.fullmatch(r"20\d\d",key):
        return ""
    if re.fullmatch(r"[A-Z]{1,10}[-.]20\d\d",key):
        return ""
    if re.fullmatch(r"(?:[A-Z]+[-.])+(?:19|20)\d\d",key) and len(key.split("-"))<=2:
        return ""
    if key.count("/")>1 or "://" in key:
        return ""
    return re.sub(r"(?<=\d)[._-]?R(\d+)$",r".R\1",key)


def paper_id(subject,body):
    for text in (subject,body[:9000]):
        for label in ID_LABEL.finditer(text):
            match = re.match(r"\s*(?:(?:is|为|是)\s*)?[:#\s\[\]()<>.'\"-]*([a-zA-Z0-9][\w./:-]{1,82})",text[label.end():label.end()+115],re.I|re.ASCII)
            if match:
                key = valid_key(match[1])
                if key:
                    return key
    for text in (subject,body[:3500]):
        for hit in CODE.finditer(text):
            key = valid_key(hit[1])
            if key:
                return key
        hit = re.search(r"(?:manuscript|paper|submission)\s*#?\s*(\d{3,11})\b",text,re.I)
        if hit and valid_key(hit[1]):
            return valid_key(hit[1])
    return ""


def classify(subject,body):
    """Strong evidence in the current subject outranks quoted or generic body boilerplate."""
    front = squash(body[:9000])
    if SKIP.search(subject):
        return None
    if CANCEL.search(subject):
        return "closed","已取消或已婉拒","cancel"
    if COMPLETE.search(subject):
        return "closed","已提交审稿意见","done"
    if AUTHOR.search(subject):
        return None
    if ASSIGNED.search(subject):
        return "pending","已接受审稿","accept"
    if CANCEL.search(front[:1850]) and not re.search(r"if (?:you|we) (?:are |can )?unable to",front[:1850],re.I):
        return "closed","已取消或已婉拒","cancel"
    if COMPLETE.search(front[:1850]):
        return "closed","已收到审稿意见","done"
    if ASSIGNED.search(front[:2600]):
        return "pending","已接受审稿","accept"
    if INVITE.search(subject) or INVITE.search(front[:2600]):
        return "invite","邀请待回复","invite"
    if AUTHOR.search(front[:700]):
        return None
    if REMIND.search(subject) or REMIND.search(front):
        return "pending","收到催审或期限通知","reminder"
    if re.search(r"审稿|外审|评审|评阅|reviewer|review (?:of|for|request)|referee|"
                 r"(?:reminder|thank you).{0,65}(?:review|manuscript)",subject,re.I):
        return "check","缺少明确的接审或完成信息","unknown"
    return None


@dataclass(frozen=True)
class Event:
    uid: int
    received: datetime
    key: str
    journal: str
    domain: str
    state: str
    reason: str
    kind: str
    due: Due | None
    caution: str = ""
    mid: str = ""
    refs: tuple[str,...] = ()


@dataclass(frozen=True)
class Review:
    identity: str
    key: str
    journal: str
    state: str
    reason: str
    due: Due | None
    caution: str
    last: datetime
    events: tuple[Event,...]


def extract(header,body,uid,received,*,sent=None,limited=False):
    result = classify(header.subject,body)
    if not result:
        return None
    state,reason,kind = result
    key = paper_id(header.subject,body)
    due,warning = None,""
    if state != "closed":
        due,warning = deadline(header.subject+"\n\n"+body,sent or received,invite=state=="invite")
    if limited:
        warning = "正文不完整，请核对" + (" · "+warning if warning else "")
    return Event(uid,received,key,header.journal,header.domain,state,reason,kind,due,
                 warning,header.mid,header.refs)


def _identity(event):
    if not event.key:
        return ""
    if re.fullmatch(r"\d+(?:\.R\d+)?",event.key):
        return event.journal.lower()+"|"+event.key
    return "id|"+event.key


def combine(events):
    """Link explicit paper numbers or a reliable mail thread. Do not merge by subject similarity."""
    ordered = sorted((e for e in events if e),key=lambda e:(e.received,e.uid))
    thread_keys = {}
    for event in ordered:
        key = _identity(event)
        if key:
            for ref in (event.mid,*event.refs):
                if ref:
                    thread_keys.setdefault(ref,set()).add(key)
    groups,thread_id = {},{}
    for event in ordered:
        key = _identity(event)
        refs = (*event.refs,event.mid)
        if not key:
            known = {item for ref in refs for item in thread_keys.get(ref,())}
            if len(known)==1:
                key = next(iter(known))
            else:
                key = next((thread_id[r] for r in refs if r in thread_id),"uid|"+str(event.uid))
        if event.mid:
            thread_id[event.mid] = key
        groups.setdefault(key,[]).append(event)
    rows = []
    for identity,history in groups.items():
        key = next((e.key for e in history if e.key),"")
        state,reason,warning,due = "check","","",None
        for e in history:
            if e.state == "check" and reason:
                continue
            if e.state == "invite" and state == "pending":
                continue
            if e.kind == "reminder" and state == "closed":
                state,reason,warning,due = "check","结束后又收到提醒","可能是延迟通知或新一轮审稿",e.due
                continue
            if e.state != state:
                due = None
                warning = ""
            if e.due and (not due or not e.due.estimate or due.estimate):
                due = e.due
                warning = e.caution
            elif e.caution:
                warning = e.caution
                if "日期" in warning:
                    due = None
            state,reason = e.state,e.reason
        if not key and state=="pending":
            state = "check"
            warning = "缺少稳定稿号，无法排除重复"
        rows.append(Review(identity,key,history[-1].journal,state,reason,due,warning,
                           history[-1].received,tuple(reversed(history))))
    return rows


def sorted_rows(rows):
    return sorted(rows,key=lambda row:(row.due is None,row.due.sort_key() if row.due else (),
                                      -row.last.timestamp()))
