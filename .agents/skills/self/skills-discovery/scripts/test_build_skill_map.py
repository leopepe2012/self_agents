import tempfile
import unittest
from pathlib import Path

from build_skill_map import create_map, user_skill_roots


class SkillMapTest(unittest.TestCase):
    def test_discovers_project_and_user_skills_with_descriptions(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            project = base / "project"
            project_skill = project / ".agents" / "skills" / "self" / "planning"
            project_skill.mkdir(parents=True)
            (project_skill / "SKILL.md").write_text(
                "---\nname: planning\ndescription: >\n  Plan and explore\n  project work.\n---\n",
                encoding="utf-8",
            )
            omp_project_skill = project / ".omp" / "skills" / "release"
            omp_project_skill.mkdir(parents=True)
            (omp_project_skill / "SKILL.md").write_text(
                "---\nname: release\ndescription: Prepare releases\n---\n",
                encoding="utf-8",
            )
            home = base / "user"
            claude_skill = home / ".claude" / "skills" / "review"
            claude_skill.mkdir(parents=True)
            (claude_skill / "SKILL.md").write_text(
                '---\ndescription: "Review code | changes"\n---\n',
                encoding="utf-8",
            )
            codex_skill = home / ".agents" / "skills" / "analyze"
            codex_skill.mkdir(parents=True)
            (codex_skill / "SKILL.md").write_text(
                '---\nname: analyze\ndescription: Analyze requirements\n---\n',
                encoding="utf-8",
            )
            omp_skill = home / ".omp" / "agent" / "skills" / "commit"
            omp_skill.mkdir(parents=True)
            (omp_skill / "SKILL.md").write_text(
                '---\nname: commit\ndescription: Commit changes\n---\n',
                encoding="utf-8",
            )
            plugin_skill = home / ".codex" / "plugins" / "cache" / "example" / "skills" / "plugin-review"
            plugin_skill.mkdir(parents=True)
            (plugin_skill / "SKILL.md").write_text(
                '---\nname: plugin-review\ndescription: Review plugin changes\n---\n',
                encoding="utf-8",
            )
            omp_plugin_skill = home / ".omp" / "plugins" / "cache" / "example" / "skills" / "plugin-plan"
            omp_plugin_skill.mkdir(parents=True)
            (omp_plugin_skill / "SKILL.md").write_text(
                '---\nname: plugin-plan\ndescription: Plan plugin changes\n---\n',
                encoding="utf-8",
            )

            roots = user_skill_roots(home, home / ".codex")
            path = create_map(project, roots)
            content = path.read_text(encoding="utf-8")

            self.assertEqual(path, project / ".agents" / "skills" / "skill-map.md")
            self.assertIn("| planning | Plan and explore project work. | project | shared | `./.agents/skills/self/planning` |", content)
            self.assertIn("| release | Prepare releases | project | omp | `./.omp/skills/release` |", content)
            self.assertIn("| review | Review code \\| changes | user | claude |", content)
            self.assertIn("| analyze | Analyze requirements | user | codex |", content)
            self.assertIn("| commit | Commit changes | user | omp |", content)
            self.assertIn("| plugin-review | Review plugin changes | plugin-cache | codex |", content)
            self.assertIn("| plugin-plan | Plan plugin changes | plugin-cache | omp |", content)
            self.assertIn(claude_skill.as_posix(), content)
            self.assertIn(codex_skill.as_posix(), content)
            self.assertIn(omp_skill.as_posix(), content)
            self.assertIn(plugin_skill.as_posix(), content)
            self.assertIn(omp_plugin_skill.as_posix(), content)

            empty_project = base / "empty"
            self.assertTrue(create_map(empty_project, []).is_file())
            self.assertTrue((empty_project / ".agents" / "skills").is_dir())


if __name__ == "__main__":
    unittest.main()
