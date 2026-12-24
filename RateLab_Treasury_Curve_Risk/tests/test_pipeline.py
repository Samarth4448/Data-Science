import unittest,tempfile,sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
from rate_risk.data import load_panel
from rate_risk.features import features,PREDICTORS
from rate_risk.forecast import walk_forward,evaluate
from rate_risk.risk import Bond,price,portfolio,reprice,risk_report,curve_factors
from rate_risk.store import build_db

ROOT=Path(__file__).resolve().parents[1]

class RatesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel,cls.audit=load_panel(ROOT/"data/treasury.csv")
    def test_source(self):
        self.assertEqual(self.audit.raw_start,"1990-01-02")
        self.assertEqual(self.audit.raw_end,"2024-12-31")
        self.assertTrue(self.panel.index.is_unique)
        self.assertTrue(self.panel.index.is_monotonic_increasing)
        self.assertFalse(self.panel.isna().any().any())
        self.assertEqual(self.audit.eligible_rows-self.audit.missing_core_rows,len(self.panel))
    def test_predictor_causality(self):
        cut=self.panel.index[1300]
        all_x=features(self.panel)
        prefix=features(self.panel.loc[:cut])
        pd.testing.assert_frame_equal(all_x.loc[:cut,PREDICTORS],prefix[PREDICTORS])
    def test_target_alignment(self):
        h=21;f=features(self.panel,h);i=500
        self.assertEqual(f.target_end.iloc[i],self.panel.index[i+h])
        self.assertAlmostEqual(f.target_bp.iloc[i],100*(self.panel["10 Yr"].iloc[i+h]-self.panel["10 Yr"].iloc[i]))
        self.assertTrue(f.target_bp.tail(h).isna().all())
    def test_walk_forward_purged_and_exact(self):
        p,folds=walk_forward(self.panel,"2024-01-01",21)
        self.assertTrue((folds.max_training_label_date<folds.first_test_date).all())
        self.assertEqual(p.groupby("model").size().nunique(),1)
        self.assertEqual(len(p.groupby(["date","model"])),len(p))
        self.assertTrue((p.loc[p.model=="no_change","prediction_bp"]==0).all())
        scores,_,_=evaluate(p)
        self.assertTrue(np.isfinite(scores.mae_bp).all())
        self.assertEqual(float(scores.loc[scores.model=="no_change","mae_vs_baseline_bp"].iloc[0]),0)
    def test_pca_orthogonality(self):
        a,b,c=curve_factors(self.panel)
        np.testing.assert_allclose(a.T@a,np.eye(3),atol=1e-10)
        self.assertLessEqual(b.variance_ratio.sum(),1.000001)
        self.assertEqual(len(c),252)
    def test_par_price_and_monotonicity(self):
        b=Bond("10 Yr",10,100_000,4.0)
        self.assertAlmostEqual(price(b,4.0),100_000,places=5)
        self.assertLess(price(b,5.0),price(b,4.0))
        self.assertGreater(price(b,3.0),price(b,4.0))
    def test_portfolio_zero_and_positive_shock(self):
        bonds=portfolio(self.panel);base=self.panel.iloc[-1]
        self.assertAlmostEqual(reprice(bonds,base,pd.Series(0,index=base.index)),0,places=8)
        self.assertLess(reprice(bonds,base,pd.Series(100,index=base.index)),0)
    def test_var_es(self):
        positions,stress,hist,var=risk_report(self.panel)
        self.assertTrue((positions.dv01_usd>0).all())
        self.assertTrue((var.historical_es_usd>=var.historical_var_usd).all())
        self.assertEqual(len(hist),252)
        self.assertAlmostEqual(positions.price_usd.sum(),1_000_000,places=5)
    def test_report_database_if_built(self):
        db=ROOT/"reports/rate_risk.sqlite"
        if not db.exists():self.skipTest("Run pipeline before integration validation")
        with sqlite3.connect(db) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(c.execute("SELECT count(*) FROM v_purge_audit WHERE passed=0").fetchone()[0],0)
            pairs=c.execute("SELECT a.model, abs(a.mae_bp-b.mae_bp) FROM metrics a JOIN v_forecast_mae b USING(model)").fetchall()
            self.assertEqual(len(pairs),4)
            self.assertTrue(all(diff<1e-8 for _,diff in pairs))
if __name__=="__main__":unittest.main()
