from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ReleaseWorkflowTests(unittest.TestCase):
    def test_version_is_semantic(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_ci_runs_checks_and_does_not_publish_to_docker_hub(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertIn("run: npm run check", workflow)
        self.assertIn("VERSION must be increased before merging to main", workflow)
        self.assertNotIn("DOCKERHUB", workflow)
        self.assertNotIn("docker/build-push-action", workflow)

    def test_documentation_only_changes_skip_version_bump(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertIn("id: docker-image-changes", workflow)
        self.assertIn("Dockerfile|.dockerignore|VERSION|agent/*|games/*|scripts/*", workflow)
        self.assertIn("steps.docker-image-changes.outputs.changed == 'true'", workflow)

    def test_deploy_script_authenticates_with_bearer_token(self):
        workflow = (ROOT / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8")

        self.assertIn('"Bearer " + os.environ["API_TOKEN"]', workflow)
        self.assertNotIn("DASHBOARD_PASSWORD", workflow)
        self.assertNotIn("Basic", workflow)

    def test_deploy_runs_per_game_targets_and_uses_image_tag(self):
        workflow = (ROOT / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8")

        self.assertIn("ghcr.io/jose-ps/proton-game-server", workflow)
        self.assertRegex(workflow, r'DEPLOY_TARGETS: "[^":\s]+:[^":\s]+( [^":\s]+:[^":\s]+)*"')
        self.assertIn("for target in $DEPLOY_TARGETS", workflow)
        self.assertIn("IMAGE_TAG=${IMAGE_TAG}", workflow)
        self.assertNotIn("ZINO_IMAGE_TAG", workflow)

    def test_deploy_keeps_going_after_a_failed_target_and_fails_the_job(self):
        workflow = (ROOT / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8")

        self.assertIn('(set -e; deploy_target "$folder" "$service")', workflow)
        self.assertIn('[ "$failed" = 0 ] || exit 1', workflow)
        self.assertIn("test -f docker-compose.override.yml || test -f docker-compose.yml", workflow)

    def test_compose_files_keep_the_simple_latest_default(self):
        expected = "image: ghcr.io/jose-ps/proton-game-server:latest"
        for name in ("docker-compose.yml", "docker-compose-race.yml", "docker-compose.winvol.yml"):
            with self.subTest(name=name):
                self.assertIn(expected, (ROOT / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
