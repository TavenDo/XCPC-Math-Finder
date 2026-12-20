import unittest
from problem_catalog import *

class ProblemCatalogTests(unittest.TestCase):
    def test_existing_integrity(self):
        rows = read(PROBLEMS)
        ids = {p["id"] for p in rows}
        self.assertEqual(len(ids), len(rows))
        self.assertEqual(len({p["source_key"] for p in rows}), len(rows))
        for p in rows:
            self.assertEqual(set(p["tags"]), set(TAG_DIMENSIONS))
            self.assertEqual(p, enrich_problem(p))
        for path in ("Math_work.json", "daily_checkin.json"):
            self.assertTrue(all(x["id"] in ids for x in read(ROOT/path)))
        events = {x["id"] for x in read(CATALOG)}
        self.assertTrue(all(not p["contest_id"] or p["contest_id"] in events for p in rows))

    def test_same_platform_duplicate(self):
        rows=read(PROBLEMS)
        example=next(p for p in rows if p["id"]=="Codeforces_problem_F")
        alias=enrich_problem({**example, "id":"Codeforces_2204_F", "contest_url":example["contest_url"]+"?locale=en"})
        self.assertEqual(duplicate_problem(rows,alias)["id"],example["id"])

    def test_tags(self):
        self.assertEqual(tags_from_primary("GCD")["knowledge"],["GCD"])
        self.assertEqual(tags_from_primary("DP")["algorithms"],["DP"])
        self.assertEqual(tags_from_primary("拆贡献")["thinking"],["拆贡献"])
        self.assertEqual(tags_from_primary("新标签")["other"],["新标签"])
        self.assertEqual(merge_tags("新标签",{"thinking":["新标签"]})["other"],[])

    def test_direct_links(self):
        self.assertEqual(infer_problem_url("Codeforces","https://codeforces.com/gym/42","A"),"https://codeforces.com/gym/42/problem/A")
        self.assertIsNone(infer_problem_url("QOJ","https://qoj.ac/contest/123","K"))
        self.assertEqual(problem_key("Luogu","https://www.luogu.com.cn/problem/P1001","P1001"),"Luogu:problem:P1001")

if __name__ == "__main__":
    unittest.main()
