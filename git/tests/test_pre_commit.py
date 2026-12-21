#!/usr/bin/env python3
"""Tests for git/templates/hooks/pre-commit.

The hook ships via init.templateDir into every repo created on this machine, so a
regression here is silent and repo-wide. Each test runs a real commit in a throwaway
repo with the global and system git config neutralised, so the developer's own config
and hooks can never influence a result.
"""

import atexit
import os
import random
import shutil
import string
import subprocess
import tempfile
import unittest
from functools import cache
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "templates" / "hooks" / "pre-commit"

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
ENV.pop("SKIP_HOOKS", None)


@cache
def template():
    """Build, once, an initialised repo with the hook installed.

    :return: path to the template repository, which callers copy rather than modify
    """
    path = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, path, ignore_errors=True)
    for args in (
        ("init", "--template=", "-q", "."),
        ("config", "user.name", "test"),
        ("config", "user.email", "test@example.com"),
    ):
        subprocess.run(["git", *args], cwd=path, env=ENV, capture_output=True, check=True)
    hooks = path / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    target = hooks / "pre-commit"
    target.write_text(HOOK.read_text(encoding="utf-8"), encoding="utf-8")
    target.chmod(0o755)
    return path


class HookTestCase(unittest.TestCase):
    """Base case providing a throwaway repo with the hook installed."""

    def setUp(self):
        """Copy the prebuilt repo, hook and all, into a directory of this test's own."""
        self.repo = Path(tempfile.mkdtemp()) / "repo"
        self.addCleanup(shutil.rmtree, self.repo.parent, ignore_errors=True)
        self.env = ENV
        shutil.copytree(template(), self.repo)

    def git(self, *args, env=None):
        """Run a git command in the throwaway repo and return its CompletedProcess."""
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=env or self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def stage(self, path, content="x\n"):
        """Write a file at a repo-relative path and stage it."""
        full = self.repo / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")
        self.git("add", path)

    def commit(self, env=None):
        """Attempt a commit and return (exit code, stderr)."""
        result = self.git("commit", "-m", "test", env=env)
        return result.returncode, result.stderr


class ManifestNotices(HookTestCase):
    """A staged dependency manifest prompts the matching audit command."""

    def test_package_json_prompts_npm_audit(self):
        """A staged package.json names npm audit."""
        self.stage("package.json", '{"name":"x"}\n')
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("npm audit", err)

    def test_lockfile_prompts_npm_audit(self):
        """A staged package-lock.json also counts as a manifest."""
        self.stage("package-lock.json", "{}\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("npm audit", err)

    def test_requirements_prompts_pip_audit(self):
        """A staged requirements file names pip-audit."""
        self.stage("requirements.txt", "requests\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("pip-audit", err)

    def test_suffixed_requirements_prompts_pip_audit(self):
        """requirements-dev.txt is matched as well as the bare name."""
        self.stage("requirements-dev.txt", "pytest\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("pip-audit", err)

    def test_csproj_prompts_dotnet_audit(self):
        """A staged project file names the dotnet vulnerability listing."""
        self.stage("App.csproj", "<Project/>\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("--vulnerable", err)

    def test_central_package_management_prompts_dotnet_audit(self):
        """Directory.Packages.props is a manifest under central package management."""
        self.stage("Directory.Packages.props", "<Project/>\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("--vulnerable", err)

    def test_nested_manifest_is_matched(self):
        """A manifest below the repo root is matched, not just one at the top."""
        self.stage("services/api/package.json", '{"name":"api"}\n')
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("npm audit", err)


class PyprojectGuard(HookTestCase):
    """pyproject.toml counts only when it actually declares dependencies."""

    def test_config_only_pyproject_is_silent(self):
        """A tool-config-only pyproject.toml raises no notice (this repo's own case)."""
        self.stage("pyproject.toml", "[tool.black]\nline-length = 100\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertNotIn("pip-audit", err)

    def test_pep621_dependencies_prompt_pip_audit(self):
        """A pyproject.toml with a dependencies key is a real manifest."""
        self.stage("pyproject.toml", '[project]\ndependencies = ["requests"]\n')
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("pip-audit", err)

    def test_setuptools_install_requires_prompts_pip_audit(self):
        """The setuptools spelling counts too."""
        self.stage("pyproject.toml", "[options]\ninstall_requires = ['requests']\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("pip-audit", err)


class NoFalsePositives(HookTestCase):
    """Files that merely resemble a manifest must stay silent."""

    def test_unrelated_file_is_silent(self):
        """An ordinary file triggers nothing."""
        self.stage("README.md", "hello\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertNotIn("dependencies changed", err)

    def test_similarly_named_file_is_silent(self):
        """mypackage.json is not package.json: the pattern is anchored."""
        self.stage("mypackage.json", "{}\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertNotIn("npm audit", err)

    def test_deleted_manifest_is_silent(self):
        """Deleting a manifest adds no dependencies, so it raises no notice."""
        self.stage("package.json", '{"name":"x"}\n')
        self.commit()
        self.git("rm", "-q", "package.json")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertNotIn("npm audit", err)


class NoticesNeverBlock(HookTestCase):
    """Notices are advisory: they must not turn into gates."""

    def test_multiple_notices_still_exit_zero(self):
        """Several manifests at once still produce a passing commit."""
        self.stage("package.json", '{"name":"x"}\n')
        self.stage("requirements.txt", "requests\n")
        self.stage("App.csproj", "<Project/>\n")
        code, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("npm audit", err)
        self.assertIn("pip-audit", err)
        self.assertIn("--vulnerable", err)

    def test_notice_does_not_print_the_bypass_hint(self):
        """The 'fix, or SKIP_HOOKS=1' line belongs to real failures only."""
        self.stage("package.json", '{"name":"x"}\n')
        _, err = self.commit()
        self.assertNotIn("SKIP_HOOKS=1 git commit", err)


class EnforcementStillBlocks(HookTestCase):
    """What must stay broken: real violations still fail the commit."""

    def test_trailing_whitespace_blocks(self):
        """The whitespace gate still rejects a bad diff."""
        self.stage("bad.py", "x = 1   \n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("trailing whitespace", err)

    def test_blocked_commit_creates_no_commit(self):
        """A rejected commit leaves no history behind."""
        self.stage("bad.py", "x = 1   \n")
        self.commit()
        self.assertNotEqual(self.git("rev-parse", "HEAD").returncode, 0)

    def test_skip_hooks_bypasses_enforcement(self):
        """SKIP_HOOKS=1 is the documented escape hatch and must keep working."""
        self.stage("bad.py", "x = 1   \n")
        code, err = self.commit(env={**self.env, "SKIP_HOOKS": "1"})
        self.assertEqual(code, 0)
        self.assertNotIn("trailing whitespace", err)

    def test_skip_hooks_also_suppresses_notices(self):
        """A bypassed hook runs nothing at all, notices included."""
        self.stage("package.json", '{"name":"x"}\n')
        _, err = self.commit(env={**self.env, "SKIP_HOOKS": "1"})
        self.assertNotIn("npm audit", err)


@unittest.skipUnless(shutil.which("shellcheck"), "shellcheck not installed")
class ShellcheckReachesExtensionlessScripts(HookTestCase):
    """Scripts named without a .sh suffix are found by shebang, not by extension."""

    BAD = '#!/bin/bash\nif [ $1 = "x" ]; then echo hi; fi\n'
    GOOD = '#!/bin/bash\necho "clean"\n'

    def test_extensionless_bash_script_blocks(self):
        """A bin/-style script with findings fails the commit."""
        self.stage("bin/tool", self.BAD)
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("shellcheck", err)

    def test_clean_extensionless_script_passes(self):
        """A script with no findings commits normally."""
        self.stage("bin/tool", self.GOOD)
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_suffixed_script_still_blocks(self):
        """The original .sh path keeps working."""
        self.stage("tool.sh", self.BAD)
        self.assertEqual(self.commit()[0], 1)

    def test_env_shebang_is_matched(self):
        """#!/usr/bin/env bash is as much a shell script as #!/bin/bash."""
        self.stage("bin/tool", self.BAD.replace("#!/bin/bash", "#!/usr/bin/env bash"))
        self.assertEqual(self.commit()[0], 1)


@unittest.skipUnless(shutil.which("shellcheck"), "shellcheck not installed")
class ShellcheckSkipsWhatItCannotParse(HookTestCase):
    """Widening the net must not drag in files shellcheck would choke on."""

    def test_zsh_script_is_skipped(self):
        """shellcheck cannot parse zsh, so a zsh shebang is left alone."""
        self.stage("bin/tool", '#!/bin/zsh\nif [ $1 = "x" ]; then echo hi; fi\n')
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_non_shell_script_is_skipped(self):
        """An extensionless file with a python shebang is not a shell script."""
        self.stage("bin/tool", "#!/usr/bin/env python3\nx = 1\n")
        self.assertEqual(self.commit()[0], 0)

    def test_extensionless_non_script_is_skipped(self):
        """A plain extensionless file has no shebang and is ignored."""
        self.stage("LICENSE", "All rights reserved.\n")
        self.assertEqual(self.commit()[0], 0)

    def test_dotted_path_is_not_treated_as_extensionless(self):
        """A file with a real extension is matched by the glob, not the shebang scan."""
        self.stage("notes.md", "# hi\n")
        self.assertEqual(self.commit()[0], 0)


@unittest.skipUnless(shutil.which("selene"), "selene not installed")
class SeleneGate(HookTestCase):
    """Lua linting is opt-in per repo and blocks on real findings."""

    def test_clean_lua_passes(self):
        """Lua with no findings commits normally."""
        self.stage("selene.toml", 'std = "lua51"\n')
        self.stage("ok.lua", "local x = 1\nreturn x\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_undefined_global_blocks(self):
        """A selene finding fails the commit."""
        self.stage("selene.toml", 'std = "lua51"\n')
        self.stage("bad.lua", "local x = undefined_thing()\nreturn x\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("selene", err)

    def test_without_config_is_silent(self):
        """A repo that has not opted into selene is left alone."""
        self.stage("bad.lua", "local x = undefined_thing()\nreturn x\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("selene", err)

    def test_topic_folder_config_is_found(self):
        """This repo keeps the config in selene/, not at the root."""
        self.stage("selene/selene.toml", 'std = "lua51"\n')
        self.stage("bad.lua", "local x = undefined_thing()\nreturn x\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("selene", err)

    def test_root_config_wins_over_topic_folder(self):
        """A root selene.toml is selene's own convention and is preferred."""
        self.stage("selene.toml", '[lints]\nundefined_variable = "allow"\n')
        self.stage("selene/selene.toml", 'std = "lua51"\n')
        self.stage("bad.lua", "local x = undefined_thing()\nreturn x\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)


@unittest.skipUnless(shutil.which("csharpier"), "csharpier not installed")
class CsharpierGate(HookTestCase):
    """C# formatting is checked by the same tool that formats it on save."""

    def test_formatted_cs_passes(self):
        """Already-formatted C# commits normally."""
        self.stage(".editorconfig", "root = true\n[*]\nindent_size = 4\n")
        self.stage("Good.cs", "class A\n{\n    void B()\n    {\n        int x = 1;\n    }\n}\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_unformatted_cs_blocks(self):
        """Unformatted C# fails the commit."""
        self.stage(".editorconfig", "root = true\n[*]\nindent_size = 4\n")
        self.stage("Bad.cs", "class A{void B(){int x=1;}}\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("csharpier", err)

    def test_without_editorconfig_is_silent(self):
        """A repo with no shared formatting config is left alone."""
        self.stage("Bad.cs", "class A{void B(){int x=1;}}\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("csharpier", err)


@unittest.skipUnless(shutil.which("hadolint"), "hadolint not installed")
class HadolintGate(HookTestCase):
    """Dockerfiles are linted wherever they appear in the tree."""

    def test_clean_dockerfile_passes(self):
        """A Dockerfile with no findings commits normally."""
        self.stage("Dockerfile", 'FROM debian:12\nCMD ["true"]\n')
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_unpinned_base_image_blocks(self):
        """A latest-tagged base image is a hadolint error."""
        self.stage("Dockerfile", "FROM debian:latest\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("hadolint", err)

    def test_suffixed_dockerfile_is_matched(self):
        """Dockerfile.dev is as much a Dockerfile as Dockerfile."""
        self.stage("Dockerfile.dev", "FROM debian:latest\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("hadolint", err)


@unittest.skipUnless(shutil.which("yamllint"), "yamllint not installed")
class YamllintGate(HookTestCase):
    """YAML linting is opt-in per repo."""

    def test_without_config_is_silent(self):
        """A repo that has not opted into yamllint is left alone."""
        self.stage("bad.yml", "a: 1\na: 2\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("yamllint", err)

    def test_duplicate_key_blocks(self):
        """A duplicate mapping key fails the commit."""
        self.stage(".yamllint", "extends: default\n")
        self.stage("bad.yml", "a: 1\na: 2\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("yamllint", err)


@unittest.skipUnless(shutil.which("markdownlint-cli2"), "markdownlint-cli2 not installed")
class MarkdownlintGate(HookTestCase):
    """Markdown linting is opt-in per repo."""

    def test_without_config_is_silent(self):
        """A repo that has not opted into markdownlint is left alone."""
        self.stage("doc.md", "## skipped heading level\n")
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("markdownlint", err)

    def test_violation_blocks(self):
        """A markdownlint finding fails the commit."""
        self.stage(".markdownlint.json", '{"default": true}\n')
        self.stage("doc.md", "### skipped heading level\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("markdownlint", err)


@unittest.skipUnless(shutil.which("jscpd"), "jscpd not installed")
class JscpdGate(HookTestCase):
    """Duplicated code is opt-in per repo, judged against the repo's own threshold."""

    CLONE = "".join(
        f"export function f{i}(a: number, b: number): number {{\n"
        f"  const c = a * {i} + b;\n"
        f"  return c - {i};\n"
        "}\n"
        for i in range(12)
    )

    def stage_clones(self):
        """Stage two files with identical bodies, one clone of the whole file."""
        self.stage("src/a.ts", self.CLONE)
        self.stage("src/b.ts", self.CLONE)

    def test_without_config_is_silent(self):
        """A repo that has not opted into jscpd commits duplicated code unchecked."""
        self.stage_clones()
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("jscpd", err)

    def test_under_threshold_passes(self):
        """Duplication within the repo's threshold commits normally."""
        self.stage(".jscpd.json", '{"threshold": 100}\n')
        self.stage_clones()
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_above_threshold_blocks(self):
        """Duplication above the repo's threshold fails the commit."""
        self.stage(".jscpd.json", '{"threshold": 1}\n')
        self.stage_clones()
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("jscpd", err)

    def test_skip_hooks_bypasses(self):
        """SKIP_HOOKS=1 lets duplication above the threshold through."""
        self.stage(".jscpd.json", '{"threshold": 1}\n')
        self.stage_clones()
        code, err = self.commit(env={**self.env, "SKIP_HOOKS": "1"})
        self.assertEqual(code, 0, err)


@unittest.skipUnless(shutil.which("zsh"), "zsh not installed")
class ZshSyntaxGate(HookTestCase):
    """zsh has no linter that can parse it, so syntax is the only available gate."""

    def test_valid_zsh_passes(self):
        """Well-formed zsh commits normally."""
        self.stage("aliases.zsh", 'alias l="ls -lAh"\n')
        code, err = self.commit()
        self.assertEqual(code, 0, err)

    def test_syntax_error_blocks(self):
        """An unterminated block fails the commit."""
        self.stage("aliases.zsh", "if true; then\n  echo hi\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("zsh", err)

    def test_extensionless_zshrc_is_matched(self):
        """zsh/zshrc carries no .zsh suffix but is still sourced by every shell."""
        self.stage("zsh/zshrc", "if true; then\n  echo hi\n")
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("zsh", err)

    def test_shellcheck_does_not_claim_zsh(self):
        """A zsh syntax error is reported by zsh, not shellcheck."""
        self.stage("aliases.zsh", "if true; then\n  echo hi\n")
        _, err = self.commit()
        self.assertNotIn("shellcheck", err)


@unittest.skipUnless(shutil.which("betterleaks"), "betterleaks not installed")
class SecretsNeverCommit(HookTestCase):
    """What must stay broken: a staged credential never reaches a commit."""

    # Generated rather than written literally: betterleaks scans this file too, so a
    # credential-shaped literal here would block its own commit. The seed keeps it
    # deterministic, and the entropy is what the github-pat rule actually matches on,
    # a low-entropy stand-in like "ghp_AAA..." is not detected and would test nothing.
    FAKE_TOKEN = "ghp_" + "".join(
        random.Random(0).choices(string.ascii_letters + string.digits, k=36)
    )

    def test_staged_secret_blocks(self):
        """A credential in staged content fails the commit."""
        self.stage("config.py", f'GITHUB_TOKEN = "{self.FAKE_TOKEN}"\n')
        code, err = self.commit()
        self.assertEqual(code, 1)
        self.assertIn("betterleaks", err)

    def test_blocked_secret_creates_no_commit(self):
        """The secret must not reach history even as a rejected attempt."""
        self.stage("config.py", f'GITHUB_TOKEN = "{self.FAKE_TOKEN}"\n')
        self.commit()
        self.assertNotEqual(self.git("rev-parse", "HEAD").returncode, 0)

    def test_ordinary_content_is_silent(self):
        """Code that merely mentions a token name is not a leak."""
        self.stage("config.py", 'GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]\n')
        code, err = self.commit()
        self.assertEqual(code, 0, err)
        self.assertNotIn("betterleaks", err)

    def test_needs_no_project_config(self):
        """Unlike every other gate, secret scanning is not opt-in per repo."""
        self.stage("config.py", f'GITHUB_TOKEN = "{self.FAKE_TOKEN}"\n')
        code, _ = self.commit()
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
