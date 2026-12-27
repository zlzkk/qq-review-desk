"""Synthetic fixtures only. Running this module never opens a network connection."""
from pathlib import Path
from datetime import datetime,timedelta,date
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from deadlines import CN,deadline
from reviews import Header,extract,may_be_review,plain_body,read_header,combine,sorted_rows

NOW=datetime(2026,12,20,8,0,tzinfo=CN)
KEY="DEMO-D-26-12345"
def notice(uid,subject,body="",*,mid="",refs=(),journal="Demo Journal"):
    header=Header(subject,journal,"example.invalid",mid,refs)
    return extract(header,plain_body(body),uid,NOW+timedelta(hours=uid))


class Deadlines(unittest.TestCase):
    def match(self,text,invite=False):
        return deadline(text,NOW,invite)[0]

    def test_absolute_formats(self):
        for sample in ("5-Jan-2027","05 January 2027","January 5th, 2027","2027-01-05","2027年1月5日"):
            with self.subTest(sample=sample):
                self.assertEqual(self.match("Review due by "+sample).value,"2027-01-05")

    def test_chinese_time(self):
        due=self.match("请您于2026年12月25日 17:30 北京时间前提交审稿意见")
        self.assertEqual(due.value,"2026-12-25 17:30")
        self.assertTrue(due.converted)

    def test_clock_and_timezone(self):
        self.assertEqual(self.match("Review due 24 Dec 2026, 11:59 PM EST").value,"2026-12-25 12:59")
        self.assertEqual(self.match("Review due 24 Dec 2026, 23:59 UTC").value,"2026-12-25 07:59")
        self.assertEqual(self.match("Review due at 15:00 GMT on 24 Dec 2026").value,"2026-12-24 23:00")
        self.assertEqual(self.match("Review due 24 Dec 2026, 23:59 UTC+02:00").value,"2026-12-25 05:59")

    def test_no_invented_clock_or_zone(self):
        self.assertFalse(self.match("Review due 24 Dec 2026, 10:00 CST").converted)
        self.assertFalse(self.match("Review due 24 Dec 2026, 10:00").converted)
        self.assertEqual(self.match("Review due 24 Dec 2026").clock,"")

    def test_reply_is_not_review_deadline(self):
        text="Please respond to this invitation by 23 December 2026. Your review is due by 02 Jan 2027."
        self.assertEqual(self.match(text,True).value,"2026-12-23")
        self.assertEqual(self.match(text,False).value,"2027-01-02")

    def test_relative_and_yearless(self):
        self.assertTrue(self.match("Your review is due in 14 days.").estimate)
        self.assertEqual(self.match("Your review is due in 14 days.").value,"2027-01-03")
        self.assertEqual(self.match("请在10天内完成审稿。").value,"2026-12-30")
        self.assertEqual(self.match("Review deadline January 3").value,"2027-01-03")
        self.assertIsNone(self.match("Submit your review within 14 days of accepting the invitation."))
        self.assertIsNone(self.match("The invitation is sent on 2026-12-15."))

    def test_extension_and_unrelated_date(self):
        self.assertEqual(self.match("Submitted on 14-Dec-2026. The new review deadline is 2027-01-11.").value,"2027-01-11")
        self.assertEqual(self.match("Original deadline was 1-Jan-2027. New deadline is 18-Jan-2027.").value,"2027-01-18")

    def test_ambiguous_and_invalid(self):
        for value in ("02/03/2027","2027-02-30","2026-13-30"):
            self.assertIsNone(self.match("Your review is due "+value))
        self.assertIsNone(self.match("Review due 2026-12-26. Review due 2026-12-28."))
        self.assertEqual(self.match("Report due by 24/12/2026").day,date(2026,12,24))

    def test_order_and_time_display(self):
        self.assertIn("今天",self.match("Review due 2026-12-20").remaining(NOW)[0])
        self.assertEqual(self.match("Review due 2026-12-19").remaining(NOW)[1],"danger")
        self.assertIn("小时",self.match("Review due 2026-12-20 at 03:00 UTC").remaining(NOW)[0])


class Classifier(unittest.TestCase):
    def test_invitation_is_not_pending(self):
        invite=notice(1,"Invitation to Review Manuscript ID "+KEY,
                      "Please respond by 22-Dec-2026. Please submit your report by 1-Jan-2027.")
        self.assertEqual(invite.state,"invite")
        self.assertEqual(invite.due.value,"2026-12-22")

    def test_agreement_does_not_mean_done(self):
        event=notice(1,"Review invitation accepted - "+KEY,
                     "Thank you for agreeing to review this manuscript. Your review is due 26-Dec-2026.")
        self.assertEqual(event.state,"pending")
        self.assertEqual(event.key,KEY)

    def test_merge_repeated_extension_and_receipt(self):
        a=notice(1,"Invitation to review manuscript "+KEY,"Please respond by 2026-12-22")
        b=notice(2,"Thank you for agreeing to review "+KEY,"Your review is due on 27-Dec-2026")
        c=notice(3,"Review Reminder for "+KEY,"Your review deadline has been extended to 2027-01-10")
        d=notice(4,"Review reminder "+KEY)
        rows=combine([c,d,b,a])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].state,"pending")
        self.assertEqual(rows[0].due.value,"2027-01-10")
        e=notice(5,"Thank you for reviewing manuscript "+KEY)
        self.assertEqual(combine([a,b,c,e])[0].state,"closed")

    def test_cancellation(self):
        for text in ("Your review is no longer required","Invitation to review withdrawn",
                     "The review request has been cancelled","审稿任务已撤销","审稿邀请已取消"):
            with self.subTest(text=text):
                event=notice(1,text+" "+KEY)
                self.assertEqual(event.state,"closed")

    def test_chinese_repeat(self):
        a=notice(1,"审稿邀请 · 稿号 2026-123456","请于12月25日前回复。")
        b=notice(2,"稿件编号 2026-123456 审稿任务已分配","感谢您同意审稿，审稿截止日期为2027年1月5日。")
        c=notice(3,"审稿致谢 · 稿件编号 2026-123456","已收到您的审稿意见。")
        self.assertEqual(a.state,"invite")
        self.assertEqual(b.due.value,"2027-01-05")
        self.assertEqual(combine([b,c,a])[0].state,"closed")

    def test_rounds_stay_distinct(self):
        old=notice(1,"Thank you for your review of manuscript TEST-2025-P-00012")
        new=notice(2,"Review reminder for TEST-2025-P-00012.R1")
        again=notice(3,"Review reminder for TEST-2025-P-00012R1")
        self.assertEqual(len(combine([old,new,again])),2)

    def test_date_only_without_paper_number(self):
        row=combine([notice(1,"Review Reminder: due 15-Dec-2026")])[0]
        self.assertEqual(row.key,"")
        self.assertEqual(row.state,"check")

    def test_thread_without_id_and_unrelated_mail(self):
        a=notice(1,"Review reminder for "+KEY,mid="<a@example.invalid>")
        b=notice(2,"Thank you for submitting your review",refs=("<a@example.invalid>",))
        self.assertEqual(combine([a,b])[0].state,"closed")
        self.assertIsNone(notice(3,"Decision on Manuscript "+KEY,"Please see the reviewer comments."))
        self.assertIsNone(notice(4,"Review your account","Please confirm your identity."))
        self.assertFalse(may_be_review(Header("Your weekly newsletter","Service")))

    def test_no_external_content_in_html(self):
        text=plain_body('<script>secret</script><style>.a{}</style><p>Review due</p>'
                        '<p>25-Dec-2026</p><a href="https://example.invalid/">link</a>'
                        '<blockquote>Thank you for your review</blockquote>',True)
        self.assertNotIn("secret",text)
        self.assertNotIn("example.invalid",text)
        self.assertNotIn("Thank",text)
        self.assertIn("25-Dec-2026",text)

    def test_encoded_header(self):
        h=read_header(b"Subject: =?utf-8?b?5a6h56i/6YKA6K+3?=\r\nFrom: Demo <a@example.invalid>\r\n\r\n")
        self.assertEqual(h.subject,"审稿邀请")
        self.assertTrue(may_be_review(h))

    def test_incomplete_and_different_journals(self):
        first=notice(1,"Review reminder for paper #3456",journal="Journal A")
        second=notice(2,"Review reminder for paper #3456",journal="Journal B")
        self.assertEqual(len(combine([first,second])),2)
        earlier=notice(3,"Review reminder for DEMO-32323","Review due by 2026-12-23.")
        self.assertEqual(sorted_rows(combine([first,earlier]))[0].key,"DEMO-32323")


if __name__=="__main__":
    unittest.main()
