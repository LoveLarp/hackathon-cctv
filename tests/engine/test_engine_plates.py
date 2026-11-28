from types import SimpleNamespace

import numpy as np

from api.dto import track_dto
from engine.plates import PlateReader, normalize_plate
from engine.types import PlateRead, Track, VehicleClass


class Model:
    def predict(self, image):
        return [SimpleNamespace(ocr=SimpleNamespace(text=text, confidence=conf)) for text, conf in [
            ('123 abc 02', [0.96] * 8), ('garbage', 0.2), ('XY', 0.99),
        ]]


def test_local_reader_filters_noise_and_normalizes_without_inventing_characters():
    import threading
    reader = PlateReader.__new__(PlateReader)
    reader.lock = threading.Lock()
    reader.model = Model()
    result = reader.read(np.zeros((60, 120, 3), dtype=np.uint8))
    assert result.text == '123ABC02'
    assert result.valid_kz
    assert abs(result.conf - 0.96) < 0.001
    assert normalize_plate('ab-123 cd') == 'AB123CD'
    assert reader.read(np.zeros((0, 0, 3), dtype=np.uint8)) is None


def test_live_dto_includes_plate_and_explicit_missing_values():
    track = Track(1, 2, (0, 0, 100, 80), VehicleClass.car, 0.9, 1, 2, 0, None)
    assert track_dto(track, None)['plate'] is None
    track.plate = PlateRead('123ABC02', 0.95742, True)
    dto = track_dto(track, None)
    assert dto['plate'] == '123ABC02'
    assert dto['plate_conf'] == 0.957
