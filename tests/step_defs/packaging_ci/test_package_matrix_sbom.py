import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.packaging.distribution import PackageDistributionMatrix
from notebookbridge.packaging.sbom import SPDXSBOMGenerator

scenarios("../../features/packaging_ci/package_matrix_sbom.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Given steps
@given("an SPDXSBOMGenerator instance")
def given_spdx_sbom_generator(context: dict[str, Any]) -> None:
    context["generator"] = SPDXSBOMGenerator()


@given("a PackageDistributionMatrix instance")
def given_package_distribution_matrix(context: dict[str, Any]) -> None:
    context["matrix_obj"] = PackageDistributionMatrix()


# When steps
@when(
    parsers.parse('generating an SPDX SBOM for project "{project_name}" with version "{version}"')
)
def when_generating_spdx_sbom(context: dict[str, Any], project_name: str, version: str) -> None:
    gen: SPDXSBOMGenerator = context["generator"]
    context["sbom"] = gen.generate_spdx_sbom(project_name=project_name, version=version)


@when(
    parsers.parse(
        'exporting an SPDX SBOM JSON file to a temporary path for project "{project_name}"'
    )
)
def when_exporting_spdx_sbom_json(
    context: dict[str, Any], tmp_path: Path, project_name: str
) -> None:
    gen: SPDXSBOMGenerator = context["generator"]
    output_path = tmp_path / "sbom.spdx.json"
    result_path = gen.export_sbom_json(output_path=output_path, project_name=project_name)
    context["exported_path"] = result_path


@when("querying the package distribution matrix")
def when_querying_package_matrix(context: dict[str, Any]) -> None:
    matrix_obj: PackageDistributionMatrix = context["matrix_obj"]
    context["matrix"] = matrix_obj.get_package_matrix()


@when("generating distribution spec templates in a temporary directory")
def when_generating_distribution_specs(context: dict[str, Any], tmp_path: Path) -> None:
    matrix_obj: PackageDistributionMatrix = context["matrix_obj"]
    spec_dir = tmp_path / "specs"
    generated = matrix_obj.generate_distribution_specs(spec_dir)
    context["spec_dir"] = spec_dir
    context["generated_specs"] = generated


# Then steps
@then(parsers.parse('the SBOM dictionary should contain key "{key}" with value "{value}"'))
def then_sbom_contains_key_value(context: dict[str, Any], key: str, value: str) -> None:
    sbom: dict[str, Any] = context["sbom"]
    assert sbom.get(key) == value


@then(
    parsers.parse(
        'the SBOM packages list should include root package "{pkg_name}" with version "{version}"'
    )
)
def then_sbom_packages_include_root(context: dict[str, Any], pkg_name: str, version: str) -> None:
    sbom: dict[str, Any] = context["sbom"]
    packages = sbom.get("packages", [])
    root_pkg = next((p for p in packages if p.get("name") == pkg_name), None)
    assert root_pkg is not None
    assert root_pkg.get("versionInfo") == version


@then(parsers.parse('the SBOM relationships list should contain a "{rel_type}" relationship'))
def then_sbom_relationships_contain(context: dict[str, Any], rel_type: str) -> None:
    sbom: dict[str, Any] = context["sbom"]
    relationships = sbom.get("relationships", [])
    rel = next(
        (r for r in relationships if r.get("relationshipType") == rel_type),
        None,
    )
    assert rel is not None


@then("the exported file should exist")
def then_exported_file_exists(context: dict[str, Any]) -> None:
    path: Path = context["exported_path"]
    assert path.exists()


@then("the exported file should contain valid JSON formatted with indent")
def then_exported_file_valid_json(context: dict[str, Any]) -> None:
    path: Path = context["exported_path"]
    content = path.read_text(encoding="utf-8")
    parsed = json.loads(content)
    assert isinstance(parsed, dict)
    assert "\n" in content
    assert "  " in content


@then(parsers.parse('the matrix should contain targets "{t1}", "{t2}", "{t3}", "{t4}", and "{t5}"'))
def then_matrix_contains_targets(
    context: dict[str, Any], t1: str, t2: str, t3: str, t4: str, t5: str
) -> None:
    matrix: dict[str, dict[str, Any]] = context["matrix"]
    for t in [t1, t2, t3, t4, t5]:
        assert t in matrix


@then(
    parsers.parse(
        'each target in the matrix should specify "{k1}", "{k2}", "{k3}", "{k4}", and "{k5}"'
    )
)
def then_matrix_targets_specify_keys(
    context: dict[str, Any], k1: str, k2: str, k3: str, k4: str, k5: str
) -> None:
    matrix: dict[str, dict[str, Any]] = context["matrix"]
    required_keys = [k1, k2, k3, k4, k5]
    for info in matrix.values():
        for req_key in required_keys:
            assert req_key in info


@then(
    parsers.parse('template files for "{t1}", "{t2}", "{t3}", "{t4}", and "{t5}" should be created')
)
def then_templates_created(
    context: dict[str, Any], t1: str, t2: str, t3: str, t4: str, t5: str
) -> None:
    generated_specs: dict[str, Path] = context["generated_specs"]
    for t in [t1, t2, t3, t4, t5]:
        assert t in generated_specs
        assert generated_specs[t].exists()


@then("validating package specs against the temporary directory should return True for all targets")
def then_validating_specs_all_true(context: dict[str, Any]) -> None:
    matrix_obj: PackageDistributionMatrix = context["matrix_obj"]
    spec_dir: Path = context["spec_dir"]
    validation = matrix_obj.validate_package_specs(spec_dir)
    assert all(validation.values())
