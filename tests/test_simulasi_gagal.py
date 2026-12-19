import unittest


class TestSimulasiGagalCI(unittest.TestCase):
    def test_sengaja_gagal_untuk_p11(self):
        # Simulasi perhitungan kalori / logika yang sengaja dibuat salah
        hasil_perhitungan = 100 + 50
        nilai_ekspektasi_salah = 999999
        self.assertEqual(
            hasil_perhitungan,
            nilai_ekspektasi_salah,
            "Simulasi bug: hasil perhitungan tidak sesuai ekspektasi!",
        )


if __name__ == "__main__":
    unittest.main()
