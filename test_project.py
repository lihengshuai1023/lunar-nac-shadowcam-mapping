"""Dependency-free checks for configuration, initialization and repeat-run behavior."""
import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import run
from project_config import ProjectPaths


class ProjectBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lunar project 中文 ")
        self.root = Path(self.temp.name)
        self.config = self.root / "config.toml"
        self.config.write_text('[paths]\nworkspace="working data"\nseed_workspace="seed"\nisis_root="isis env"\n')
        self.paths = ProjectPaths(self.config)

    def tearDown(self):
        self.temp.cleanup()

    def quiet(self, function, *args, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return function(*args, **kwargs)

    def test_preview_does_not_create_outputs_or_execute(self):
        with patch("run.subprocess.run") as process:
            for stage in run.STAGES:
                self.quiet(run.execute, stage, self.paths, True)
        process.assert_not_called()
        self.assertFalse(self.paths.workspace.exists())

    def test_initialize_is_repeatable_and_preserves_user_edits(self):
        self.quiet(run.initialize, self.paths)
        self.quiet(run.initialize, self.paths)
        source = self.paths.workspace / "work/supplement/build_matches.py"
        source.write_text("# local user edit\n")
        with self.assertRaisesRegex(FileExistsError, "Preserving"):
            self.quiet(run.initialize, self.paths)
        self.assertEqual(source.read_text(), "# local user edit\n")

    def test_camera_corrections_cannot_be_applied_twice(self):
        self.quiet(run.initialize, self.paths)
        marker = self.paths.workspace / "outputs/NAC_ShadowCam_supplement/.camera_applied.json"
        marker.write_text('{"sha256":"already applied"}')
        for stage in ["apply", "network", "solve-initial", "solve-final"]:
            with self.subTest(stage=stage), patch("run.subprocess.run") as process:
                with self.assertRaisesRegex(RuntimeError, "already been applied"):
                    self.quiet(run.execute, stage, self.paths)
                process.assert_not_called()

    def test_paths_with_spaces_remain_single_command_arguments(self):
        command = run.stage_commands("apply", self.paths)[0]
        self.assertEqual(len(command), 3)
        self.assertEqual(command[1], "fromlist=" + str(
            self.paths.workspace / "outputs/NAC_ShadowCam_supplement/all_images.lis"))
        env = run.environment(self.paths)
        self.assertEqual(env["ISISROOT"], str(self.root / "isis env"))

    def test_imported_metadata_is_relocated_without_modifying_seed(self):
        seed = self.paths.seed_workspace
        for folder in ["outputs/NAC_ShadowCam_auto_BA", "outputs/NAC_ShadowCam_23scene_2m"]:
            (seed / folder).mkdir(parents=True)
        source = seed / "outputs/NAC_ShadowCam_23scene_2m/scene_products.json"
        original = '[{"file":"/other/machine/outputs/NAC_ShadowCam_23scene_2m/DOMs/A.tif"}]'
        source.write_text(original)
        (seed / "work/supplement").mkdir(parents=True)
        (seed / "work/supplement/prior_solved.pvl").write_text("reference control network")
        self.quiet(run.initialize, self.paths)
        self.quiet(run.import_seed, self.paths)
        value = json.loads((self.paths.workspace /
            "outputs/NAC_ShadowCam_23scene_2m/scene_products.json").read_text())
        self.assertEqual(value[0]["file"], str(self.paths.workspace /
            "outputs/NAC_ShadowCam_23scene_2m/DOMs/A.tif"))
        self.assertEqual(source.read_text(), original)

    def test_configuration_rejects_invalid_worker_count(self):
        self.config.write_text("[runtime]\nprojection_workers=0\n")
        with self.assertRaisesRegex(ValueError, "positive"):
            ProjectPaths(self.config)

    def test_split_reference_weight_restores_a_valid_numpy_archive(self):
        self.quiet(run.initialize, self.paths)
        asset = self.paths.workspace / "work/seam_revision/blend_300.npz"
        with zipfile.ZipFile(asset) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn("weight.npy", archive.namelist())


if __name__ == "__main__":
    unittest.main()
