import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.client import HTTPConnection
from admin_server import *

class AdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        for f in DATA_FILES:
            write(self.root/f,read(ROOT/f))
        self.store=Store(self.root)
    def tearDown(self):
        self.tmp.cleanup()
    def problem(self, **kwargs):
        return dict(platform="Codeforces",contest_name="Test round",contest_url="https://codeforces.com/contest/9999999",
                    problem_id="A",problem_url="",title="Trial",category="计数问题",subcategory="DP",difficulty="Medium",
                    collection_status="approved",tags={"thinking":"拆贡献"},thinking="关键观察",recommendation=4,platform_rating=None,**kwargs)
    def contest(self, **kwargs):
        base=dict(platform="QOJ",url="https://qoj.ac/contest/9999999",name="2099 ICPC 福州邀请赛",
                  year=2099,series="ICPC",location="福州",type="invitational",date="",duration=0,merge_id="")
        base.update(kwargs); return base
    def test_parse_links(self):
        p=parse_link("https://codeforces.com/problemset/problem/2204/F?locale=en")
        self.assertEqual(p["problem_id"],"F")
        self.assertEqual(p["contest_url"],"https://codeforces.com/contest/2204")
        q=parse_link("https://qoj.ac/contest/2609/problem/14724")
        self.assertEqual(q["problem_id"],"")
        self.assertEqual(q["problem_url"],"https://qoj.ac/contest/2609/problem/14724")
        self.assertEqual(parse_link("https://www.luogu.com.cn/problem/P1001")["problem_id"],"P1001")
        self.assertEqual(parse_link("https://ac.nowcoder.com/acm/contest/123/A")["problem_id"],"A")
        x=self.store.resolve("https://codeforces.com/problemset/problem/2204/F","problem")
        self.assertEqual(x["existing_id"],"Codeforces_problem_F")
        with self.assertRaises(InputError): parse_link("http://127.0.0.1:8000/")
    def test_shorthand(self):
        p=parse_shorthand("https://codeforces.com/gym/42/problem/A\n@DP @拆贡献 @知识:组合数学\n#Medium\n先做观察\n再转移")
        self.assertEqual(p["primary"],"DP")
        self.assertEqual(p["tags"]["thinking"],["拆贡献"])
        self.assertEqual(p["tags"]["knowledge"],["组合数学"])
        self.assertEqual(p["difficulty"],"Medium")
        self.assertEqual(p["thinking"],"先做观察\n再转移")
    def test_save_edit_archive(self):
        old=len(self.store.state()["problems"])
        p=self.store.save_problem(self.problem())
        self.assertEqual(len(self.store.state()["problems"]),old+1)
        self.assertEqual(p["source_key"],"Codeforces:contest:9999999:A")
        self.assertEqual(p["tags"]["thinking"],["拆贡献"])
        self.assertEqual(next(n for n in self.store.state()["notes"] if n["id"]==p["id"])["thinking"],"关键观察")
        with self.assertRaises(InputError): self.store.save_problem(self.problem())
        change=self.problem(edit_id=p["id"]); change["thinking"]="更新后的思路"
        edited=self.store.save_problem(change)
        self.assertEqual(edited["id"],p["id"])
        self.store.set_status({"id":p["id"],"status":"archived"})
        self.assertEqual(next(x for x in self.store.state()["problems"] if x["id"]==p["id"])["collection_status"],"archived")
    def test_contest_add_and_merge(self):
        before=len(self.store.state()["contests"])
        c=self.store.save_contest(self.contest())
        self.assertEqual(len(self.store.state()["contests"]),before+1)
        with self.assertRaises(InputError): self.store.save_contest(self.contest())
        link=self.contest(platform="Codeforces",url="https://codeforces.com/gym/9999999")
        with self.assertRaises(InputError): self.store.save_contest(link)
        link["merge_id"]=c["id"]
        merged=self.store.save_contest(link)
        self.assertEqual(merged["id"],c["id"])
        self.assertEqual(len(merged["sources"]),2)
        self.assertEqual(len(self.store.state()["contests"]),before+1)
    def test_http_security_and_save(self):
        server=Server(("127.0.0.1",0),self.store)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        port=server.server_port
        def req(method,path,body=None,authorized=False,origin=None):
            conn=HTTPConnection("127.0.0.1",port,timeout=5)
            headers={}
            if authorized:headers["X-XCPC-Token"]=server.token
            if origin:headers["Origin"]=origin
            if body is not None:headers["Content-Type"]="application/json";body=json.dumps(body).encode("utf-8")
            conn.request(method,path,body,headers);res=conn.getresponse();data=res.read();status=res.status;conn.close();return status,data
        try:
            self.assertEqual(req("GET","/")[0],403)
            self.assertEqual(req("GET","/api/state")[0],403)
            status,page=req("GET","/session/"+server.token)
            self.assertEqual(status,200);self.assertIn(server.token.encode(),page)
            self.assertEqual(req("GET","/api/state",authorized=True)[0],200)
            self.assertEqual(req("POST","/api/problems/save",self.problem(),True,"https://evil.example")[0],403)
            self.assertEqual(req("POST","/api/problems/save",self.problem(),False,f"http://127.0.0.1:{port}")[0],403)
            self.assertEqual(req("POST","/api/problems/save",self.problem(),True,f"http://127.0.0.1:{port}")[0],200)
        finally:
            server.shutdown();server.server_close();thread.join()

if __name__=="__main__": unittest.main()
