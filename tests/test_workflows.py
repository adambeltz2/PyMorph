"""Tests for the CI and release workflow files."""

from __future__ import annotations

import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML comes with the dev/test extra
    yaml = None

from tests.support import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
RELEASE = WORKFLOWS / "release.yml"


def load_workflow(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def workflow_on(data: dict):
    # PyYAML treats the bare key "on" as the boolean True.
    if "on" in data:
        return data["on"]
    return data.get(True)


@unittest.skipUnless(yaml is not None, "PyYAML is not installed")
class CiWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = CI.read_text(encoding="utf-8")
        cls.data = load_workflow(CI)
        cls.jobs = cls.data["jobs"]

    def test_existing_test_matrix_is_preserved(self):
        test = self.jobs["test"]
        matrix = test["strategy"]["matrix"]
        self.assertEqual(matrix["os"], ["ubuntu-latest", "windows-latest", "macos-15-intel"])
        self.assertEqual(matrix["python-version"], ["3.10", "3.11", "3.12", "3.13"])
        steps = test["steps"]
        runs = "\n".join(str(step.get("run", "")) for step in steps)
        for token in (
            "pymorph --version",
            "pymorph --check --port 3987",
            "pymorph verify",
            "node --check static/app.js",
            "bash -n start-pymorph.sh start-pymorph.command",
            "pymorph test",
            "boto3 paramiko",
            'moto[server]',
            "playwright install",
        ):
            self.assertIn(token, runs)
        uses = [step.get("uses", "") for step in steps]
        self.assertIn("actions/checkout@v7", uses)
        self.assertIn("actions/setup-python@v7", uses)

    def test_live_database_job_has_services_and_driver(self):
        live = self.jobs["live-databases"]
        self.assertEqual(live["runs-on"], "ubuntu-latest")
        services = live["services"]
        self.assertIn("mysql", services)
        self.assertIn("mssql", services)
        self.assertEqual(services["mysql"]["image"], "mysql:8.4")
        self.assertEqual(services["mysql"]["env"]["MYSQL_DATABASE"], "shop")
        self.assertEqual(services["mysql"]["env"]["MYSQL_USER"], "pymorph")
        self.assertIn("3306:3306", services["mysql"]["ports"])
        self.assertIn("health-cmd", services["mysql"]["options"])
        self.assertIn("mcr.microsoft.com/mssql/server", services["mssql"]["image"])
        self.assertEqual(services["mssql"]["env"]["ACCEPT_EULA"], "Y")
        self.assertIn("1433:1433", services["mssql"]["ports"])
        runs = "\n".join(str(step.get("run", "")) for step in live["steps"])
        for token in ("pymysql", "pyodbc", "msodbcsql18", "unixodbc-dev", "tests.test_live_services"):
            self.assertIn(token, runs)
        envs = {}
        for step in live["steps"]:
            envs.update(step.get("env", {}))
        for name in (
            "PYMORPH_TEST_MYSQL_HOST",
            "PYMORPH_TEST_MYSQL_PORT",
            "PYMORPH_TEST_MYSQL_DATABASE",
            "PYMORPH_TEST_MYSQL_USER",
            "PYMORPH_TEST_MYSQL_PASSWORD",
            "PYMORPH_TEST_SQLSERVER_HOST",
            "PYMORPH_TEST_SQLSERVER_PORT",
            "PYMORPH_TEST_SQLSERVER_DATABASE",
            "PYMORPH_TEST_SQLSERVER_USER",
            "PYMORPH_TEST_SQLSERVER_PASSWORD",
        ):
            self.assertIn(name, envs, f"The live database job is missing {name}")
        self.assertEqual(envs["PYMORPH_TEST_MYSQL_HOST"], "127.0.0.1")
        self.assertEqual(envs["PYMORPH_TEST_SQLSERVER_HOST"], "127.0.0.1")
        self.assertEqual(envs["PYMORPH_TEST_SQLSERVER_DATABASE"], "master")
        self.assertIn("skipped", runs)
        self.assertEqual(workflow_on(self.data), {"push": None, "pull_request": None})

    def test_browser_and_performance_jobs(self):
        browser = self.jobs["browser"]
        self.assertEqual(browser["runs-on"], "ubuntu-latest")
        browser_runs = "\n".join(str(step.get("run", "")) for step in browser["steps"])
        for token in (
            "playwright",
            "playwright install --with-deps chromium",
            "tests.test_browser_ui",
            "tests.test_browser_followups",
            "skipped",
        ):
            self.assertIn(token, browser_runs)
        performance = self.jobs["performance"]
        self.assertEqual(performance["runs-on"], "ubuntu-latest")
        performance_runs = "\n".join(str(step.get("run", "")) for step in performance["steps"])
        self.assertIn("tests.test_performance", performance_runs)


@unittest.skipUnless(yaml is not None, "PyYAML is not installed")
class ReleaseWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = RELEASE.read_text(encoding="utf-8")
        cls.data = load_workflow(RELEASE)
        cls.jobs = cls.data["jobs"]

    def test_triggers_and_permissions(self):
        trigger = workflow_on(self.data)
        self.assertIn("push", trigger)
        self.assertEqual(trigger["push"]["tags"], ["v*"])
        self.assertIn("workflow_dispatch", trigger)
        self.assertEqual(self.data["permissions"]["contents"], "write")
        self.assertEqual(self.data["permissions"]["packages"], "write")
        self.assertIn("concurrency", self.data)

    def test_bundle_matrix_and_build_steps(self):
        build = self.jobs["build-bundles"]
        items = build["strategy"]["matrix"]["include"]
        systems = {item["os"] for item in items}
        self.assertEqual(systems, {"ubuntu-latest", "windows-latest", "macos-15-intel"})
        step_text = "\n".join(str(step) for step in build["steps"])
        self.assertIn("actions/checkout@v7", step_text)
        self.assertIn("actions/setup-python@v7", step_text)
        self.assertIn("pyinstaller", step_text)
        self.assertIn("packaging/build_executable.py --clean", step_text)
        self.assertIn("actions/upload-artifact@v7", step_text)
        for token in ("pymorph-studio-linux.tar.gz", "pymorph-studio-windows.zip", "pymorph-studio-macos.zip"):
            self.assertIn(token, self.text)
        self.assertIn("Compress-Archive", self.text)
        self.assertIn("ditto -c -k --keepParent", self.text)

    def test_bundle_and_docker_verify_steps(self):
        build = self.jobs["build-bundles"]
        steps = {step.get("name"): step for step in build["steps"]}
        for name, condition, token in (
            ("Check the bundle (Linux)", "runner.os == 'Linux'", "./verify-bundle/pymorph-studio/pymorph-studio verify"),
            ("Check the bundle (Windows)", "runner.os == 'Windows'", "pymorph-studio.exe verify"),
            ("Check the bundle (macOS)", "runner.os == 'macOS'", "./verify-bundle/pymorph-studio/pymorph-studio verify"),
        ):
            step = steps.get(name)
            self.assertIsNotNone(step, f"The release build is missing: {name}")
            self.assertEqual(step.get("if"), condition)
            self.assertIn(token, str(step.get("run", "")))
            self.assertIn("verify-bundle", str(step.get("run", "")))
        upload_index = next(
            index for index, step in enumerate(build["steps"]) if step.get("uses") == "actions/upload-artifact@v7"
        )
        for name in ("Check the bundle (Linux)", "Check the bundle (Windows)", "Check the bundle (macOS)"):
            check_index = next(
                index for index, step in enumerate(build["steps"]) if step.get("name") == name
            )
            self.assertLess(check_index, upload_index, f"{name} must run before the bundle upload")
        docker = self.jobs["docker"]
        docker_steps = {step.get("name"): step for step in docker["steps"]}
        build_step = docker_steps.get("Build the image for a local check")
        self.assertIsNotNone(build_step)
        self.assertEqual(build_step["run"], "docker build -t pymorph-studio-verify .")
        check_step = docker_steps.get("Check the Docker image")
        self.assertIsNotNone(check_step)
        check_run = check_step["run"]
        self.assertIn("docker run --rm pymorph-studio-verify pymorph verify", check_run)
        self.assertIn("http://127.0.0.1:3990/api/health", check_run)
        self.assertIn("docker rm -f pymorph-verify", check_run)

    def test_optional_signing_is_secret_gated(self):
        build = self.jobs["build-bundles"]
        env = build["env"]
        self.assertIn("secrets.WINDOWS_CERT_PFX_BASE64", env["WINDOWS_CERT_PFX_BASE64"])
        self.assertIn("secrets.MACOS_CERT_P12_BASE64", env["MACOS_CERT_P12_BASE64"])
        signing_steps = [step for step in build["steps"] if "optional" in str(step.get("name", "")).lower()]
        names = {str(step["name"]) for step in signing_steps}
        self.assertIn("Sign the Windows app (optional)", names)
        self.assertIn("Sign and notarize the macOS app (optional)", names)
        for step in signing_steps:
            self.assertIn("if", step, "Optional signing steps must be conditional")
            self.assertIn("env.", step["if"], "Optional signing steps must check the secret env var")
        self.assertIn("signtool", self.text)
        self.assertIn("codesign", self.text)
        self.assertIn("notarytool", self.text)

    def test_docker_and_release_jobs(self):
        docker = self.jobs["docker"]
        docker_text = "\n".join(str(step) for step in docker["steps"])
        for token in (
            "docker/setup-buildx-action@v4",
            "docker/login-action@v4",
            "docker/metadata-action@v6",
            "docker/build-push-action@v7",
            "ghcr.io",
            "secrets.GITHUB_TOKEN",
            "github.event_name == 'push'",
        ):
            self.assertIn(token, docker_text)
        push_step = next(step for step in docker["steps"] if step.get("uses") == "docker/build-push-action@v7")
        self.assertIn("push", push_step["with"])
        self.assertEqual(push_step["with"]["context"], ".")
        self.assertIn("cache-from", push_step["with"])
        self.assertIn("ghcr.io/${{ github.repository }}", docker_text)
        live = self.jobs["live-databases"]
        live_services = live["services"]
        self.assertIn("mysql", live_services)
        self.assertIn("mssql", live_services)
        live_runs = "\n".join(str(step.get("run", "")) for step in live["steps"])
        for token in ("pymysql", "pyodbc", "msodbcsql18", "tests.test_live_services", "skipped"):
            self.assertIn(token, live_runs)
        release = self.jobs["release"]
        self.assertEqual(release["needs"], ["build-bundles", "docker", "live-databases"])
        self.assertIn("refs/tags/v", release["if"])
        release_text = "\n".join(str(step) for step in release["steps"])
        self.assertIn("actions/download-artifact@v8", release_text)
        download = next(step for step in release["steps"] if step.get("uses") == "actions/download-artifact@v8")
        self.assertEqual(
            download["with"]["pattern"],
            "pymorph-studio-*",
            "the release job must skip the Docker build cache artifact",
        )
        self.assertIn("softprops/action-gh-release@v3", release_text)
        publish = next(step for step in release["steps"] if step.get("uses") == "softprops/action-gh-release@v3")
        self.assertIs(publish["with"]["generate_release_notes"], True)
        self.assertEqual(publish["with"]["files"], "release-assets/*")
        self.assertIn("ghcr.io", publish["with"]["body"])
        image_step = next((step for step in release["steps"] if step.get("id") == "image"), None)
        self.assertIsNotNone(image_step, "the release job sets the Docker image tag")
        self.assertIn("GITHUB_REF_NAME#v", image_step["run"])
        self.assertIn(
            "ghcr.io/${{ github.repository }}:${{ steps.image.outputs.tag }}",
            publish["with"]["body"],
        )
        self.assertIn("Live MySQL and SQL Server tests", publish["with"]["body"])
        self.assertIn("live-databases", publish["with"]["body"])
        self.assertNotIn("github.repository }}:${{ github.ref_name", publish["with"]["body"])


class WorkflowTextTests(unittest.TestCase):
    def test_no_legacy_action_versions(self):
        for path in (CI, RELEASE):
            text = path.read_text(encoding="utf-8")
            for old in (
                "actions/checkout@v3",
                "actions/checkout@v4",
                "actions/setup-python@v5",
                "actions/upload-artifact@v3",
                "actions/upload-artifact@v4",
                "actions/download-artifact@v3",
                "actions/download-artifact@v4",
                "docker/setup-buildx-action@v3",
                "docker/login-action@v3",
                "docker/metadata-action@v5",
                "docker/build-push-action@v6",
                "softprops/action-gh-release@v2",
            ):
                self.assertNotIn(old, text, f"{path.name} uses an old action: {old}")


if __name__ == "__main__":
    unittest.main()
