"""Protocol contract tests. The fake client never attempts login or connects."""
import base64
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from mailbox_qq import (Cache,MailJob,LoginError,MailError,auth_code,decode_text,
                        normal_address,parse_structure,records,text_part,query)
from local_login import LoginStore
from reviews import combine
from deadlines import CN

TEXT=b'("TEXT" "PLAIN" ("CHARSET" "UTF-8") NIL NIL "BASE64" 92 2 NIL NIL NIL NIL)'
WEB=b'("TEXT" "HTML" ("CHARSET" "UTF-8") NIL NIL "QUOTED-PRINTABLE" 512 17 NIL NIL)'
PDF=b'("APPLICATION" "PDF" ("NAME" "file.pdf") NIL NIL "BASE64" 400 NIL ("ATTACHMENT" ("FILENAME" "file.pdf")))'
ATTACHED=b'("TEXT" "PLAIN" NIL NIL NIL "7BIT" 20 1 NIL ("ATTACHMENT" ("FILENAME" "notes.txt")))'
DATED=b' INTERNALDATE "20-Dec-2026 14:35:00 +0800" '
def structure(raw):
    return parse_structure(b'1 (UID 11 BODYSTRUCTURE '+raw+b')')


class Fake:
    def __init__(self):
        self.version=b"321"
        self.actions=[]
        self.current={1:"Ordinary correspondence",2:"Review reminder - SAMPLE-2026-11019"}
        self.fail=False

    def response(self,name):
        assert name=="UIDVALIDITY"
        return name,[self.version]

    def select(self,folder,readonly=False):
        assert folder=="INBOX" and readonly
        self.actions.append("EXAMINE")
        return "OK",[str(len(self.current)).encode()]

    def uid(self,command,*args):
        assert command in ("SEARCH","FETCH")
        if command=="SEARCH":
            assert args[0] is None and args[1]=="SINCE"
            self.actions.append("SEARCH")
            return "OK",[b" ".join(str(x).encode() for x in self.current)]
        ids,request=args
        self.actions.append(request)
        if self.fail:
            return "NO",[]
        data=[]
        for uid in map(int,ids.split(",")):
            token=b" UID "+str(uid).encode()+b" "
            if "HEADER.FIELDS" in request:
                assert "BODY.PEEK[" in request
                part=("From: Demo Journal <demo@example.invalid>\r\nSubject: "+self.current[uid]+"\r\n\r\n").encode()
                data.extend([(b"2 ("+DATED+b"BODY[HEADER.FIELDS (SUBJECT)] {88}",part),token+b")"])
            elif "BODYSTRUCTURE" in request:
                assert uid != 1, "unrelated message"
                data.append(b"2 ("+token+b"BODYSTRUCTURE ("+TEXT+PDF+b' "MIXED" NIL NIL))')
            else:
                assert uid != 1 and "BODY.PEEK[1]<0." in request
                raw = base64.b64encode(b"Your review is due on 30-Dec-2026.")
                data.extend([(b"2 ("+token+b"BODY[1]<0> {58}",raw),b")"])
        return "OK",data


class MailTests(unittest.TestCase):
    def test_sections(self):
        self.assertEqual(text_part(structure(TEXT))[:4],("1",False,"base64","utf-8"))
        self.assertEqual(text_part(structure(WEB))[1],True)
        nested = b"(("+WEB+TEXT+b' "ALTERNATIVE" NIL NIL)'+PDF+b' "MIXED")'
        self.assertEqual(text_part(structure(nested))[0],"1.2")
        self.assertIsNone(text_part(structure(ATTACHED)))
        self.assertIsNone(text_part(structure(PDF)))
        self.assertIsNone(text_part(structure(b'("MESSAGE" "RFC822" NIL NIL NIL "BASE64" 54)')))
        self.assertIsNone(text_part(structure(b'("TEXT" "PLAIN" ("NAME" "a.txt") NIL NIL "7BIT" 500 33)')))

    def test_malformed_structure(self):
        self.assertEqual(parse_structure(b"bad input"),[])
        self.assertIsNone(text_part(structure(b"(((((")))
        self.assertIsNone(text_part(structure(b"()"*3)))

    def test_transfers(self):
        raw="您已接受审稿邀请".encode("gbk")
        self.assertEqual(decode_text(base64.b64encode(raw),"base64","gb2312"),"您已接受审稿邀请")
        self.assertEqual(decode_text(b"=E5=AE=A1=E7=A8=BF","quoted-printable","utf-8"),"审稿")
        self.assertEqual(decode_text(b"inert","invalid","unknown"),"")

    def test_incremental_no_body_for_unrelated_messages(self):
        client=Fake()
        job=MailJob()
        cache=job.read(client,"sample",180,None,lambda _:None)
        self.assertEqual(cache.seen,{1,2})
        self.assertEqual(len(cache.events),1)
        self.assertEqual(cache.events[2].due.value,"2026-12-30")
        self.assertEqual(cache.events[2].received.hour,14)
        client.actions.clear()
        next_cache=job.read(client,"sample",180,cache,lambda _:None)
        self.assertEqual(client.actions,["EXAMINE","SEARCH"])
        client.current[3]="Thank you for reviewing SAMPLE-2026-11019"
        update=job.read(client,"sample",180,next_cache,lambda _:None)
        self.assertEqual(combine(update.events.values())[0].state,"closed")
        client.version=b"322"
        client.current.pop(3)
        changed=job.read(client,"sample",180,update,lambda _:None)
        self.assertEqual(combine(changed.events.values())[0].state,"pending")
        self.assertEqual(set(changed.events),{2})

    def test_failure_is_not_an_empty_mailbox(self):
        client=Fake()
        client.fail=True
        with self.assertRaises(MailError):
            MailJob().read(client,"sample",180,None,lambda _:None)
        with self.assertRaises(ValueError):
            query(client,"STORE")
        with self.assertRaises(ValueError):
            query(client,"DELETE")

    def test_missing_data_is_not_a_successful_sync(self):
        class Broken(Fake):
            def uid(self,command,*args):
                if command=="FETCH":
                    return "OK",[None]
                return super().uid(command,*args)
        with self.assertRaises(MailError):
            MailJob().read(Broken(),"demo",180,None,lambda _:None)

    def test_guard_account_input(self):
        self.assertTrue(normal_address("example"+"@foxmail.com").endswith("foxmail.com"))
        for bad in ("abc","name@example.invalid","a@qq.com\r\nLOGIN"):
            with self.assertRaises(LoginError):
                normal_address(bad)
        with self.assertRaises(LoginError):
            auth_code("ordinary password")
        self.assertEqual(auth_code("abcd "*4),"abcd"*4)

    @unittest.skipUnless(os.name=="nt","Windows DPAPI only")
    def test_encrypted_storage_is_opt_in_and_removable(self):
        with tempfile.TemporaryDirectory() as folder:
            store=LoginStore(folder)
            self.assertIsNone(store.read())
            test_code=os.urandom(8).hex()
            store.save("sample@example.invalid",test_code)
            self.assertNotIn(test_code.encode(),store.file.read_bytes())
            self.assertEqual(store.read(),("sample@example.invalid",test_code))
            store.clear()
            self.assertIsNone(store.read())


if __name__=="__main__":
    unittest.main()
