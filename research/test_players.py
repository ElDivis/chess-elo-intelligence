import unittest
from research.player_intelligence import age_at,match,timeline,summarize
P={"id":1,"birth_date":"1965-12-03","historical_name":"illescas cordoba miguel","historical_fed":"ESP","historical_id":15660,"historical_id_period":"1990-01","historical_until":"1990-01"}
class Players(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(match(("1984-07",None,"Illescas Cordoba, Miguel","ESP",2320,None),P),"documented_historical_name")
        self.assertEqual(match(("1990-01",15660,"Illescas Cordoba, Miguel","ESP",2530,1965),P),"documented_historical_id")
        self.assertIsNone(match(("1991-01",15660,"Illescas Cordoba, Miguel","ESP",2530,1965),P))
    def test_age(self):
        self.assertEqual(age_at("1996-07",P["birth_date"]),30)
    def test_conflict(self):
        rows=[("1996-07",1,"A","ESP",2640,1965),("1996-07",1,"A","ESP",2630,1965)]
        self.assertEqual(timeline(rows,P,{}, {})[0]["status"],"rating_conflict")
    def test_adjustment(self):
        rows=[("1996-07",1,"A","ESP",2640,1965)]
        c={"1996-07":{"scope":"candidate_full_unverified","cei100_correction":"66.5"}}
        result=timeline(rows,P,c,{})
        self.assertEqual(result[0]["adjusted"],2706.5)
        self.assertEqual(summarize(result,set())["peak_raw"]["value"],2640)
if __name__=="__main__":unittest.main()
