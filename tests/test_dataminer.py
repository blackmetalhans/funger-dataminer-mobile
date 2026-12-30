import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_dataminer_html as bdh


class DataminerBuilderTests(unittest.TestCase):
    def test_build_html_from_synthetic_www(self):
        with tempfile.TemporaryDirectory() as tmp:
            www = Path(tmp) / "www"
            (www / "data").mkdir(parents=True)
            (www / "data" / "System.json").write_text(json.dumps({
                "gameTitle": "Synthetic Game",
                "switches": [None, "ENDING_C", "NORMAL_SW"],
                "variables": [None, "V1_TEST"],
            }), encoding="utf-8")
            (www / "data" / "Items.json").write_text(json.dumps([None, {"id": 1, "name": "UNUSED_Debug_Key", "description": "cut item"}]), encoding="utf-8")
            (www / "data" / "Weapons.json").write_text("[]", encoding="utf-8")
            (www / "data" / "Armors.json").write_text("[]", encoding="utf-8")
            (www / "data" / "Skills.json").write_text("[]", encoding="utf-8")
            (www / "data" / "Enemies.json").write_text("[]", encoding="utf-8")
            (www / "data" / "MapInfos.json").write_text(json.dumps([None, {"id": 1, "name": "Hexen", "parentId": 0}]), encoding="utf-8")
            (www / "data" / "Map001.json").write_text(json.dumps({
                "events": [None, {"id": 1, "name": "RedArc", "x": 8, "y": 15, "pages": [{"conditions": {"switch1Valid": True, "switch1Id": 1}}]}]
            }), encoding="utf-8")

            game = bdh.read_dir_game(www, "synth", "Synthetic", sprites=[{"c": "enemies", "n": "Crow", "p": "img_pack/synth/enemies/Crow.webp", "s": 1024, "u": 1}])
            self.assertEqual(game["stats"]["cut"], 1)
            self.assertEqual(game["stats"]["hexen"], 1)
            self.assertEqual(game["stats"]["sprites"], 1)
            self.assertEqual(game["stats"]["unused_sprites"], 1)
            out_html = Path(tmp) / "index.html"
            bdh.build_explorer_html([game], out_html)
            txt = out_html.read_text(encoding="utf-8")
            self.assertIn("UNUSED_Debug_Key", txt)
            self.assertIn("pageSize: 48", txt)
            self.assertIn("LZString", txt)
            self.assertIn("Save Editor", txt)


if __name__ == "__main__":
    unittest.main()
