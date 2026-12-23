"""Runtime/platform claims stay synchronized with their CI evidence."""

import importlib.util
import pathlib
import re


ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
SUPPORT = (ROOT / "docs/support-matrix.md").read_text(encoding="utf-8")
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def _job(name):
    marker = f"  {name}:\n"
    start = WORKFLOW.index(marker) + len(marker)
    next_job = re.search(r"(?m)^  [a-z][a-z0-9-]*:\n", WORKFLOW[start:])
    end = start + next_job.start() if next_job else len(WORKFLOW)
    return WORKFLOW[start:end]


#: The published support claim is the single source of truth. Deriving the
#: version list from it means adding a runtime is a doc + CI edit, and this
#: guard then enforces that pyproject, the CI matrix and the cold-install
#: edges all agree. Hardcoding the list here is what let 3.14 drift (#72).
def supported_pythons():
    rows = re.findall(r"(?m)^\| Python (3\.\d+) \| Supported[^|]*\|", SUPPORT)
    versions = sorted({v for v in rows}, key=lambda v: int(v.split(".")[1]))
    assert versions, "support matrix declares no supported Python runtimes"
    return versions


def test_supported_python_range_is_parsed_not_assumed():
    """Guard the guard: a silent parse failure here would make every
    version assertion below vacuously true."""
    versions = supported_pythons()
    assert len(versions) >= 4, versions
    assert versions[0] == "3.10", versions
    assert "Unsupported" in SUPPORT  # the 3.9-and-older row must not be caught
    assert "3.9" not in versions


def _cold_smoke_module():
    path = ROOT / "scripts/cold_artifact_smoke.py"
    spec = importlib.util.spec_from_file_location("cold_artifact_smoke", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ubuntu_full_suite_covers_every_supported_python():
    full = _job("test")
    assert "runs-on: ubuntu-latest" in full
    assert "windows-latest" not in full and "macos-latest" not in full
    for version in supported_pythons():
        assert f'"{version}"' in full, f"CI test matrix omits {version}"
        assert f'Programming Language :: Python :: {version}' in PYPROJECT, (
            f"pyproject declares no classifier for {version}")
    assert 'requires-python = ">=3.10"' in PYPROJECT


def test_minimum_runtime_lane_matches_declared_build_floor():
    minimum = _job("minimum-runtime")
    assert 'python-version: "3.10"' in minimum
    assert 'setuptools==83.0.0' in minimum
    assert 'requires = ["setuptools>=83.0.0"]' in PYPROJECT
    assert "--no-deps --no-build-isolation" in minimum
    assert "python scripts/cold_artifact_smoke.py dist" in minimum
    assert "no required third-party runtime packages" in SUPPORT
    assert "setuptools==83.0.0" in SUPPORT
    assert "setuptools==77" not in SUPPORT


def test_platform_smoke_is_representative_not_full_matrix():
    platform = _job("platform-smoke")
    assert "windows-latest" in platform
    assert "macos-latest" in platform
    assert 'python-version: ["3.12"]' in platform
    assert "python -m build --outdir dist" in platform
    assert "python scripts/cold_artifact_smoke.py dist" in platform
    assert "representative smoke lanes, not claims of" in SUPPORT
    assert "full Python-by-OS matrix parity" in SUPPORT


def test_both_distribution_types_are_exercised_at_runtime_edges():
    cold = _job("cold-install")
    versions = supported_pythons()
    edges = f'python-version: ["{versions[0]}", "{versions[-1]}"]'
    assert edges in cold, f"cold-install must run the declared edges: {edges}"
    assert "Build wheel and source distribution" in cold
    assert "python -m build --outdir dist" in cold
    assert "python scripts/cold_artifact_smoke.py dist" in cold
    assert "both wheel and source" in SUPPORT


def test_public_docs_link_to_the_support_contract():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    release = (ROOT / "docs/RELEASE.md").read_text(encoding="utf-8")
    assert "[support matrix](docs/support-matrix.md)" in readme
    assert "[support matrix](docs/support-matrix.md)" in contributing
    assert "[support contract](support-matrix.md)" in release
    for job in ("minimum-runtime", "platform-smoke", "cold-install"):
        assert f"`{job}`" in release
    for platform in ("Ubuntu", "Windows", "macOS"):
        assert f"| {platform} |" in SUPPORT
    for version in ("3.10", "3.11", "3.12", "3.13"):
        assert f"| Python {version} | Supported" in SUPPORT
    assert "CLI" in SUPPORT and "MCP stdio" in SUPPORT
    assert "`srdcheck` console entry" in SUPPORT
    assert "`srdcheck-mcp`" in SUPPORT
    assert "spaces and Unicode" in SUPPORT
    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "include docs/support-matrix.md" in manifest


def test_artifact_directory_discovery_is_shell_independent(tmp_path):
    module = _cold_smoke_module()

    dist = tmp_path / "artifacts with spaces Ω"
    dist.mkdir()
    wheel = dist / "srdcheck-0-py3-none-any.whl"
    sdist = dist / "srdcheck-0.tar.gz"
    wheel.touch()
    sdist.touch()
    (dist / "SHA256SUMS").touch()

    assert module.discover_artifacts([dist]) == [wheel.resolve(), sdist.resolve()]


def test_console_entrypoint_paths_are_platform_specific(tmp_path):
    module = _cold_smoke_module()

    posix_dir = tmp_path / "posix/bin"
    posix_dir.mkdir(parents=True)
    for name in ("srdcheck", "srdcheck-mcp"):
        (posix_dir / name).touch()
    assert module.console_entrypoints(tmp_path / "posix", "posix") == (
        posix_dir / "srdcheck", posix_dir / "srdcheck-mcp")

    windows_scripts = tmp_path / "windows-preferred/Scripts"
    windows_scripts.mkdir(parents=True)
    for name in ("srdcheck.exe", "srdcheck-mcp.exe"):
        (windows_scripts / name).touch()
    assert module.console_entrypoints(tmp_path / "windows-preferred", "nt") == (
        windows_scripts / "srdcheck.exe",
        windows_scripts / "srdcheck-mcp.exe")

    # Hosted Windows exposed this alternate home-scheme layout.
    windows_bin = tmp_path / "windows-home/bin"
    windows_bin.mkdir(parents=True)
    for name in ("srdcheck.exe", "srdcheck-mcp.exe"):
        (windows_bin / name).touch()
    assert module.console_entrypoints(tmp_path / "windows-home", "nt") == (
        windows_bin / "srdcheck.exe", windows_bin / "srdcheck-mcp.exe")


def test_console_entrypoint_discovery_fails_closed(tmp_path):
    module = _cold_smoke_module()
    try:
        module.console_entrypoints(tmp_path, "nt")
    except AssertionError as exc:
        assert "installed srdcheck entry point is missing" in str(exc)
        assert "Scripts" in str(exc) and "bin" in str(exc)
    else:
        raise AssertionError("missing console entry points were accepted")


#: Every workflow that cold-tests a built or published artifact carries its own
#: runtime-edge matrix. ci.yml's cold-install was guarded while release and
#: registry smoke were not, so they kept cold-testing 3.13 after 3.14 became
#: the declared upper edge -- a release could have shipped untested on the
#: runtime the support matrix promised (follow-up to #72).
#:
#: Rule: a multi-version matrix is either the full supported set or exactly the
#: declared edges. Single-version pins are exempt, because those lanes are
#: deliberate representatives (platform-smoke on 3.12) or the build floor
#: (minimum-runtime on 3.10), not edge claims.
def _workflow_version_matrices():
    found = []
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"(?m)^\s*python-version: \[([^\]]*)\]", text):
            versions = re.findall(r'"(3\.\d+)"', match.group(1))
            line = text[: match.start()].count("\n") + 1
            found.append((path.name, line, versions))
    return found


def test_every_workflow_matrix_matches_the_declared_runtime_claim():
    supported = supported_pythons()
    edges = [supported[0], supported[-1]]
    matrices = _workflow_version_matrices()
    assert len(matrices) >= 5, f"version-matrix scan went blind: {matrices}"

    for name, line, versions in matrices:
        if len(versions) == 1:
            continue  # representative or floor lane, not an edge claim
        assert versions in (supported, edges), (
            f"{name}:{line} pins {versions}, which is neither the full "
            f"supported set {supported} nor the declared edges {edges}"
        )


def test_release_and_registry_lanes_cold_test_the_declared_edges():
    """The gates that decide what ships, and what is live, must exercise the
    upper edge the support matrix promises."""
    edges = supported_pythons()
    expected = f'python-version: ["{edges[0]}", "{edges[-1]}"]'
    for workflow in ("release-artifacts.yml", "registry-smoke.yml"):
        text = (ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
        assert expected in text, f"{workflow} must cold-test {expected}"
