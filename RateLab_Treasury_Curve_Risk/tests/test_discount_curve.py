from pathlib import Path
import unittest
import numpy as np
import pandas as pd
from rate_risk.data import load_panel, TENOR_YEARS
from rate_risk.risk import portfolio, risk_report
from rate_risk.discount_curve import bootstrap,pv,book_value,key_rate_dv01,discount_report

class TestDiscountCurve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel,_=load_panel(Path('data/treasury.csv'));cls.base=cls.panel.iloc[-1];cls.bonds=portfolio(cls.panel)
    def test_flat_curve_exact(self):
        flat=pd.Series(4.,index=self.base.index);d=bootstrap(flat)
        np.testing.assert_allclose(d.to_numpy(),(1.02)**(-np.arange(1,61)),rtol=1e-12)
    def test_par_node_calibration(self):
        d=bootstrap(self.base)
        for t,y in self.base.items():
            x=d.loc[:TENOR_YEARS[t]]
            self.assertAlmostEqual(float(y/200*x.sum()+x.iloc[-1]),1.,places=12)
    def test_existing_par_bonds_reprice_at_par(self):
        d=bootstrap(self.base)
        for b in self.bonds:self.assertAlmostEqual(pv(b,d),b.face,places=7)
    def test_key_rate_parallel_reconciliation(self):
        k=key_rate_dv01(self.bonds,self.base)
        parallel=(book_value(self.bonds,self.base-.01)-book_value(self.bonds,self.base+.01))/2
        self.assertLess(abs(k.book_dv01_usd.sum()-parallel),.01)
    def test_discount_scenario_identity(self):
        _,s,_,_=risk_report(self.panel)
        d,k,stress,c,off=discount_report(self.panel,s)
        np.testing.assert_allclose(stress.discount_curve_exact_pnl_usd,stress.key_rate_linear_pnl_usd+stress.nonlinear_residual_usd)
        self.assertLess(stress.loc[stress.scenario=='parallel_up_100bp','discount_curve_exact_pnl_usd'].iloc[0],0)
        self.assertEqual(len(d),60);self.assertEqual(len(k),9)
        self.assertLess(abs(c['off_par_parallel_dv01_usd']-c['off_par_sum_key_rate_dv01_usd']),.01)
        self.assertGreater(abs(off.loc[off.tenor=='7 Yr','book_dv01_usd'].iloc[0]),.01)
    def test_smaller_bump_converges(self):
        k1=key_rate_dv01(self.bonds,self.base,1.).book_dv01_usd
        k2=key_rate_dv01(self.bonds,self.base,.1).book_dv01_usd
        np.testing.assert_allclose(k1,k2,atol=.01)
