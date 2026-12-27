"""Extract a review deadline without substituting arbitrary dates from a message."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

CN = timezone(timedelta(hours=8), "北京时间")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
NAME = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
SEP = r"[ \t.,/-]+"
DATES = re.compile(
    rf"(?<!\d)(?:"
    rf"(?P<iso>20\d\d[-/.年]\s*\d{{1,2}}[-/.月]\s*\d{{1,2}}\s*[日号]?)|"
    rf"(?P<eu>\d{{1,2}}(?:st|nd|rd|th)?{SEP}{NAME}{SEP}20\d\d)|"
    rf"(?P<us>{NAME}{SEP}\d{{1,2}}(?:st|nd|rd|th)?{SEP}20\d\d)|"
    rf"(?P<num>\d{{1,2}}[./-]\d{{1,2}}[./-]20\d\d)|"
    rf"(?P<shortcn>\d{{1,2}}月\s*\d{{1,2}}[日号])|"
    rf"(?P<shorten>(?:{NAME}{SEP}\d{{1,2}}(?:st|nd|rd|th)?|\d{{1,2}}(?:st|nd|rd|th)?{SEP}{NAME}))"
    rf")(?!\d)",re.I)
RELATIVE = re.compile(
    r"(?:due\s+(?:in|within)|within(?:\s+the\s+next)?|in\s+the\s+next)\s+(\d{1,3})\s+(?:calendar\s+)?days?\b|"
    r"(?:请(?:您)?在|还剩|请于|剩余|从今天起)\s*(\d{1,3})\s*[天日](?:内|之内|后)?",re.I)
TIME = re.compile(r"(?<![\d:+-])([01]?\d|2[0-3])[:：时点]([0-5]\d)(?::\d\d)?分?\s*([ap]\.?m\.?)?(?!\d)", re.I)
ZONE = re.compile(
    r"北京时间|中国标准时间|香港时间|(?:GMT|UTC)\s*[+-]\s*\d{1,2}(?::?\d\d)?|"
    r"(?<![\w-])[+-]\d{2}:?\d{2}\b|"
    r"\b(?:PST|PDT|EDT|EST|MST|MDT|CDT|CST|CEST|CET|EET|EEST|BST|JST|KST|HKT|SGT|GMT|UTC|"
    r"AoE|PT|ET|CT|MT|IST|Eastern Time|Pacific Time|Central Time|Mountain Time)\b",re.I)
FIXED = {
    "北京时间":8,"中国标准时间":8,"香港时间":8,"HKT":8,"SGT":8,
    "UTC":0,"GMT":0,"AOE":-12,"PST":-8,"PDT":-7,"MST":-7,"MDT":-6,
    "CDT":-5,"EST":-5,"EDT":-4,"CET":1,"CEST":2,"EET":2,"EEST":3,"JST":9,"KST":9,
}
REGIONS = {"ET":"New_York","PT":"Los_Angeles","MT":"Denver","CT":"Chicago",
           "EASTERN TIME":"New_York","PACIFIC TIME":"Los_Angeles",
           "CENTRAL TIME":"Chicago","MOUNTAIN TIME":"Denver"}
MAIN_DUE = re.compile(r"\bdue\b|\bdeadline\b|no later than|not later than|"
                      r"extended (?:to|until)|extension (?:to|until)|"
                      r"截止|截稿|到期|最迟|最晚|延期至|延长至|完成时间|审回时间|送回日期",re.I)
BY = re.compile(r"\b(?:by|before|until|on or before)\b|请(?:您)?[于在]|不迟于",re.I)
REPLY = re.compile(r"\b(?:respond|reply|response|accept or decline|confirm your availability|"
                   r"accept the invitation|invitation expires?)\b|答复|确认邀请|回复|接受邀请|是否愿意",re.I)
REVIEW = re.compile(r"\b(?:reviews?|reports?|comments?|recommendation|referee|assessment|feedback)\b|"
                    r"审稿|评审|审回|审评|审阅|评阅|审查意见",re.I)
EXTEND = re.compile(r"new (?:due date|deadline)|(?:deadline|date) (?:is |has been )?(?:now |extended|changed)|"
                    r"extended (?:to|until)|extension (?:to|until)|新的截止|变更为|改为|延期至|延长至",re.I)


@dataclass(frozen=True)
class Due:
    day: date
    clock: str = ""
    zone: str = ""
    estimate: bool = False
    original: str = ""
    converted: bool = False

    @property
    def label(self):
        if self.converted:
            return "北京时间"
        if self.clock:
            return (self.zone + " · 时区待核") if self.zone else "未注明时区"
        return "仅日期" if not self.zone else self.zone + " · 仅日期"

    @property
    def value(self):
        return f"{self.day:%Y-%m-%d}" + ((" " + self.clock) if self.clock else "")

    def sort_key(self):
        return self.day, self.clock or "24:00"

    def remaining(self, now=None):
        now = (now or datetime.now(CN)).astimezone(CN)
        days = (self.day - now.date()).days
        approximate = "约" if self.estimate else ""
        if self.converted and self.clock:
            when = datetime.fromisoformat(self.value).replace(tzinfo=CN)
            minutes = (when-now).total_seconds()/60
            if -1440 < minutes < 0:
                return "已到期", "danger"
            if 0 <= minutes < 60:
                return approximate + "不足 1 小时", "danger"
            if 60 <= minutes < 1440:
                return approximate + f"剩 {int(minutes//60)} 小时", "danger"
        if days < 0:
            return approximate + f"已过 {-days} 天", "danger"
        if not days:
            return "今天", "danger"
        return approximate + f"剩 {days} 天", "urgent" if days <= 3 else "normal"


def _zone(value):
    key = value.upper().strip()
    if key in FIXED:
        return timezone(timedelta(hours=FIXED[key]))
    if key in REGIONS:
        return ZoneInfo("America/" + REGIONS[key])
    offset = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d\d))?",key)
    if offset and int(offset[2]) <= 14 and int(offset[3] or 0) < 60:
        minutes = int(offset[2])*60+int(offset[3] or 0)
        return timezone(timedelta(minutes=minutes if offset[1]=="+" else -minutes))
    return None


def _date_value(m, base):
    part = m.group()
    nums = list(map(int, re.findall(r"\d+",part)))
    short = m.lastgroup.startswith("short")
    if m.lastgroup == "iso":
        year,month,day = nums
    elif m.lastgroup == "num":
        a,b,year = nums
        if a <= 12 and b <= 12 and a != b:
            raise ValueError("Ambiguous numeric date")
        month,day = (b,a) if a>12 else (a,b)
    elif m.lastgroup == "shortcn":
        month,day = nums
        year = base.year
    else:
        month = MONTHS.index(re.search(NAME,part,re.I).group()[:3].lower())+1
        day = nums[0]
        year = base.year if short else nums[1]
    if not short:
        return date(year,month,day),False
    # Near New Year, a yearless January deadline often belongs to next year.
    possibilities = []
    for y in (year-1,year,year+1):
        try:
            opt = date(y,month,day)
            if -45 <= (opt-base).days <= 180:
                possibilities.append(opt)
        except ValueError:
            pass
    if len(possibilities) != 1:
        raise ValueError("Year unavailable")
    return possibilities[0],True


def _with_clock(day, estimate, before, after, raw):
    # Do not treat dates from adjacent clauses as times or offsets.
    suffix = re.split(r"[;\n。；]|[.!?]\s+(?=[A-Z])",after[:56],maxsplit=1)[0]
    prefix = before[-40:]
    tm = TIME.search(suffix)
    if tm and tm.start()>19:
        tm = None
    if not tm:
        times = list(TIME.finditer(prefix))
        if times and len(prefix)-times[-1].end()<=25:
            tm = times[-1]
    local = re.search(r"北京时间|中国标准时间|香港时间",prefix[-25:])
    zm = ZONE.search(suffix[:36]) or local
    if tm and not zm:
        zm = ZONE.search(prefix[-26:])
    zone = zm.group().strip() if zm else ""
    if not tm:
        return Due(day,zone=zone,estimate=estimate,original=raw.strip())
    hour,minute = int(tm[1]), int(tm[2])
    if tm[3] and 1 <= hour <= 12:
        hour = hour%12 + (12 if tm[3][0].lower()=="p" else 0)
    clock = f"{hour:02}:{minute:02}"
    tz = _zone(zone)
    orig = f"{raw.strip()} {tm.group().strip()} {zone}".strip()
    if tz:
        point = datetime(day.year,day.month,day.day,hour,minute,tzinfo=tz)
        # A clock change can leave the local time ambiguous or nonexistent.
        if point.replace(fold=1).utcoffset() == point.utcoffset():
            point = point.astimezone(CN)
            return Due(point.date(),point.strftime("%H:%M"),zone,estimate,orig,True)
    return Due(day,clock,zone,estimate,orig)


def deadline(text, sent, invite=False):
    """Return (deadline, caution). Reply and report deadlines are separate."""
    base = sent.date()
    text = re.sub(r"[ \t\u00a0]+"," ",text.replace("–","-").replace("—","-"))
    candidates = []
    unclear = False
    for m in DATES.finditer(text):
        before = text[max(0,m.start()-125):m.start()]
        after = text[m.end():m.end()+72]
        before = re.split(r"[;。；!?]|\.\s+(?=[A-Z])|\n\s*\n",before)[-1]
        after = re.split(r"[;。；!?]|\.\s+(?=[A-Z])|\n\s*\n",after)[0]
        left = before[-68:]
        right = after[:30]
        # Avoid confusing a previous deadline with a subsequent extension.
        hint = left + " " + right
        is_reply = bool(REPLY.search(left) or re.search(r"前.{0,5}(?:回复|答复|确认邀请)",right))
        about_review = bool(REVIEW.search(before[-100:]) or REVIEW.search(right))
        if invite != is_reply:
            continue
        hard = bool(MAIN_DUE.search(left) or re.match(r"^\s*(?:为|是|即为|is (?:the )?)?(?:截止|到期|the deadline|deadline|is due)",right,re.I))
        soft = bool(BY.search(left) or re.search(r"前.{0,9}(?:提交|完成|审回|返回|回复|答复)",right))
        if not hard and not (soft and (about_review or is_reply)):
            continue
        if re.search(r"(?:original(?:ly)?|previous|former|原定|原截止)\s*(?:due date|deadline|due|was|is|日期|为|是|:|\s)*$",left,re.I):
            continue
        if re.search(r"(?:submitted|sent|invited|published|received|assigned|dated|收稿|发送|提交于)\s*(?:on|at|:|：)?\s*$",left,re.I):
            continue
        try:
            day,est = _date_value(m,base)
        except (ValueError,OverflowError):
            unclear = True
            continue
        points = 10*bool(EXTEND.search(left)) + 4*hard + 2*about_review + int(not est)
        due = _with_clock(day,est,before,after,m.group())
        candidates.append((points,due))
    if candidates:
        top = max(score for score,_ in candidates)
        best = [due for score,due in candidates if score == top]
        if len({item.sort_key() for item in best})>1:
            return None,"有多个可能的截止日期"
        item = best[-1]
        return item, "年份按邮件日期推算" if item.estimate else ""
    if unclear:
        return None, "数字日期有歧义或日期无效"
    for m in RELATIVE.finditer(text):
        around = text[max(0,m.start()-80):m.end()+34]
        count = int(m[1] or m[2])
        if not (0<count<=120) or bool(REPLY.search(around)) != invite:
            continue
        if not (REVIEW.search(around) or MAIN_DUE.search(around) or (invite and REPLY.search(around))):
            continue
        if re.search(r"of (?:accepting|agreeing)|after (?:acceptance|agreeing)|接受后|同意后",around,re.I):
            continue
        return Due(base+timedelta(days=count),estimate=True,original=m.group()),"从邮件日期推算，请核对"
    return None, ""
