"""Tüm testler için ortak koruma.

/api/analyze her başarılı çağrıda eğitim CSV'sine (StudentsPerformance_Extended.csv) satır
ekler. Testler bunu engellemezse her test koşusu veri setine sahte satırlar yazar
(geçmişte 217 adet `75,65,85,3.0,7.0` satırı bu yüzden birikti) ve modeli bozar.

Bu fixture app'in kullandığı referansı her test için no-op'a çevirir. Thread-safety
testleri `backend.submission_csv.append_analyze_submission`'ı doğrudan, tmp_path ile
çağırdığı için etkilenmez.
"""
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _no_training_csv_writes():
    with patch("backend.app.append_analyze_submission", return_value=True):
        yield
