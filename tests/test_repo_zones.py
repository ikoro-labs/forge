"""ikoro-labs/forge#462 : this repository's `zones` and `zone-command`, as the two agent places read them.

The command declared in `docs/agents/usine.md` is run for real, as `zone_labels.py pr` runs it: split into
arguments, no shell, one path.
"""

import unittest

import support
import zone_labels

CONFIG = support.repo_usine()


def zones_of_path(path: str) -> list[str]:
    template = CONFIG["zone-command"][0]
    return zone_labels.zones_printed(zone_labels.command_argv(template, path), path, support.REPO_ROOT)


class RepoZonesTest(unittest.TestCase):
    def test_each_declared_zone_is_a_plugin_folder_the_command_names(self) -> None:
        """#462: a file under `plugins/forge/<zone>/` prints that zone, for every declared zone."""
        zones = zone_labels.zones_of(CONFIG)
        self.assertEqual(zones, ["hooks", "scripts", "skills", "agents", "templates"])
        for zone in zones:
            with self.subTest(zone=zone):
                self.assertTrue((support.PLUGIN / zone).is_dir())
                self.assertEqual(zones_of_path(f"plugins/forge/{zone}/some/file.md"), [zone])

    def test_a_file_outside_the_zones_prints_none(self) -> None:
        """#462: tests, documentation and the other files of the plugin are held by no zone."""
        for path in (
            "tests/test_dispatch_tick.py",
            "docs/agents/usine.md",
            "CHANGELOG.md",
            "plugins/forge/socle.md",
            "plugins/forge/evals/case.md",
            "plugins/forge/hooks",
            "other/forge/hooks/file.py",
            "-plugins/forge/hooks/file.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(zones_of_path(path), [])


if __name__ == "__main__":
    unittest.main()
