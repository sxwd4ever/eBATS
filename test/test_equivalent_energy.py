"""Physical limiting cases for the combined energy objective."""
import unittest

import numpy as np
import pandas as pd

from cases.C0037.equivalent_energy import rank


class EquivalentEnergyTests(unittest.TestCase):
    def setUp(self):
        self.data=pd.DataFrame(dict(design=['light','middle','heavy'],
                                   mass_kg=[1.,1.2,1.5],total_kJ=[110.,85.,65.],
                                   peak_C=[44.,43.,42.],mean_spread_K=[4.,3.,2.]))

    def test_fixed_hardware_mass_and_common_energy_do_not_change_rank(self):
        a=rank(self.data,126.)
        shifted=self.data.copy()
        shifted.mass_kg+=100.
        shifted.total_kJ+=500.
        b=rank(shifted,126.)
        np.testing.assert_allclose(a[['z_Eeq','z_T','z_dT','J3']],b[['z_Eeq','z_T','z_dT','J3']],atol=1e-12)
        np.testing.assert_array_equal(a.front3,b.front3)

    def test_zero_mass_sensitivity_recovers_three_raw_objectives(self):
        result=rank(self.data,0.)
        np.testing.assert_allclose(result.equivalent_kJ,self.data.total_kJ)
        self.assertEqual(result.loc[result.rank3.eq(1),'design'].item(),'heavy')

    def test_energy_benefit_balances_extra_mass(self):
        result=rank(self.data,100.)
        # Heavy saves 45 kJ but adds 0.5 kg, a 50 kJ mission penalty.
        self.assertAlmostEqual(result.equivalent_kJ.iloc[2]-result.equivalent_kJ.iloc[0],5.)


if __name__=='__main__':
    unittest.main()
