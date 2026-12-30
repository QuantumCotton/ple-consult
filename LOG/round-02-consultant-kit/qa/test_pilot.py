import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Options
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageDraw
from pilot import launch
from public_probe import Recorder
from reader import js, sha
from wire import build


class Pilot(TestCase):
    def test_nonzero_run_preserves_proof_and_exit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = Path(__file__).resolve().parent
            probe = root / "probe"
            shutil.copytree(folder.parent / "entry", probe)
            shutil.copyfile(folder / "public_probe.py", probe / "public_probe.py")
            (probe / "submission.yaml").write_text(
                "serve: python {src}/public_probe.py\n"
            )
            private = root / "empty.env"
            private.touch()
            im = Image.new("RGB", (60, 60), "white")
            ImageDraw.Draw(im).rectangle((5, 5, 55, 55), outline="black")
            im.save(root / "source.png")
            b = [0, 0, 60, 60]
            info = build(im, b)[0]
            event = dict(
                recipe=dict(
                    sheet="sheet/1",
                    pixels=sha(im.tobytes()),
                    size=im.size,
                    zone=dict(id="sheet/1/r2", name="plot", box=b, kind="drawing"),
                    trial=1,
                    labels=[],
                    run=7,
                    threshold=182,
                    defect="initial",
                    line_digest=sha(js(info["lines"]).encode()),
                ),
                result=dict(status="prepared"),
            )
            args = Options(
                out=root / "run",
                kit=root,
                probe=probe,
                task="diagram",
                env_file=private,
                sheets=root,
                tasks_dir=None,
            )

            def fake_run(cmd, cwd, check):
                self.assertIn("--no-export", cmd)
                self.assertEqual(cmd[cmd.index("--attempts") + 1], "1")
                log = Path(cmd[cmd.index("--out") + 1]) / "example" / "serve.log"
                log.parent.mkdir(parents=True)
                rows = ['ROLE_V2 {"call":1}']
                recorder = Recorder(rows.append)
                recorder.emit(event)
                recorder.finish()
                log.write_text("\n".join(rows))
                return Options(returncode=1)

            with patch("pilot.subprocess.run", side_effect=fake_run):
                self.assertEqual(launch(args), 1)
            self.assertTrue(
                (args.out / "output/proof/sheet/1/r2/attempt-1/six-views.png").is_file()
            )
            self.assertEqual(
                json.loads((args.out / "calls.json").read_text()), [{"call": 1}]
            )
