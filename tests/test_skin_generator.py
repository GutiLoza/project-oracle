import hashlib
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_oracle_skin as gos  # noqa: E402


class SkinGeneratorTests(unittest.TestCase):
    def test_canonical_kawaii_goth_clown_skin_is_deterministic_64x64_rgba_png(self):
        skin_path = ROOT / "configs/skins/oracle-goth-clown.png"
        self.assertTrue(skin_path.is_file())
        raw = skin_path.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        width, height, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
        self.assertEqual((width, height, bit_depth, color_type), (64, 64, 8, 6))

        regenerated = gos.encode_png(64, 64, gos.build_goth_clown_v1("kawaii").pixels)
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(),
            hashlib.sha256(regenerated).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
