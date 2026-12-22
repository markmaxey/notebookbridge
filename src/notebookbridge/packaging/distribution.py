"""Package distribution matrix and specification file generator."""

from pathlib import Path
from typing import Any


class PackageDistributionMatrix:
    """Inspector and generator for package distribution formats and build spec templates."""

    @staticmethod
    def get_package_matrix() -> dict[str, dict[str, Any]]:
        """Get distribution matrix metadata across packaging targets.

        Returns:
            Dictionary mapping format keys (docker, rpm, deb, pyinstaller, npm)
            to details: target, format, spec_file, build_cmd, and status.
        """
        return {
            "docker": {
                "target": "Docker Container",
                "format": "OCI Container",
                "spec_file": "Dockerfile",
                "build_cmd": "docker build -t notebookbridge:latest .",
                "status": "configured",
            },
            "rpm": {
                "target": "RPM Package",
                "format": "RPM",
                "spec_file": "packaging/notebookbridge.rpm.spec",
                "build_cmd": "rpmbuild -ba packaging/notebookbridge.rpm.spec",
                "status": "configured",
            },
            "deb": {
                "target": "Debian Package",
                "format": "DEB",
                "spec_file": "debian/control",
                "build_cmd": "dpkg-buildpackage -us -uc",
                "status": "configured",
            },
            "pyinstaller": {
                "target": "PyInstaller Binary",
                "format": "Executable",
                "spec_file": "packaging/notebookbridge.spec",
                "build_cmd": "pyinstaller packaging/notebookbridge.spec --noconfirm",
                "status": "ready",
            },
            "npm": {
                "target": "NPM Package",
                "format": "Node / NPM",
                "spec_file": "package.json",
                "build_cmd": "npm pack",
                "status": "configured",
            },
        }

    def validate_package_specs(self, root_dir: Path) -> dict[str, bool]:
        """Validate presence of packaging spec files relative to root_dir.

        Args:
            root_dir: Root directory of repository or worktree.

        Returns:
            Dict mapping target keys to boolean indicating existence.
        """
        root_path = Path(root_dir)
        matrix = self.get_package_matrix()
        results: dict[str, bool] = {}

        for key, info in matrix.items():
            spec_rel = Path(str(info["spec_file"]))
            spec_path = root_path / spec_rel
            results[key] = spec_path.exists()

        return results

    def generate_distribution_specs(self, output_dir: Path) -> dict[str, Path]:
        """Generate template package spec files into output_dir.

        Args:
            output_dir: Target output directory.

        Returns:
            Dict mapping distribution target keys to written spec file Paths.
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

        dockerfile_content = (
            "FROM python:3.11-slim\n"
            "WORKDIR /app\n"
            "COPY . /app\n"
            "RUN pip install --no-cache-dir .\n"
            'ENTRYPOINT ["notebookbridge"]\n'
        )

        rpm_spec_content = (
            "Name:           notebookbridge\n"
            "Version:        1.0.0\n"
            "Release:        1%{?dist}\n"
            "Summary:        NotebookBridge Distribution Package\n"
            "License:        MIT\n"
            "URL:            https://github.com/markmaxey/notebookbridge\n"
            "BuildArch:      noarch\n\n"
            "%description\n"
            "NotebookBridge distribution package.\n\n"
            "%prep\n\n"
            "%build\n\n"
            "%install\n\n"
            "%files\n"
        )

        deb_control_content = (
            "Source: notebookbridge\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Maintainer: NotebookBridge Maintainers <maintainers@notebookbridge.local>\n"
            "Standards-Version: 4.6.0\n\n"
            "Package: notebookbridge\n"
            "Architecture: all\n"
            "Depends: python3 (>= 3.11)\n"
            "Description: NotebookBridge desktop & CLI distribution package\n"
        )

        pyinstaller_spec_content = (
            "# -*- mode: python ; coding: utf-8 -*-\n"
            "block_cipher = None\n"
            "a = Analysis(['src/notebookbridge/cli/__init__.py'], pathex=['src'])\n"
            "pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)\n"
            "exe = EXE(pyz, a.scripts, a.binaries, name='notebookbridge')\n"
        )

        npm_package_content = (
            '{\n  "name": "notebookbridge",\n  "version": "1.0.0",\n'
            '  "description": "NotebookBridge Distribution Package",\n'
            '  "main": "index.js",\n'
            '  "scripts": {\n    "build": "echo \'Building package\'"\n  },\n'
            '  "license": "MIT"\n}\n'
        )

        templates: dict[str, tuple[str, str]] = {
            "docker": ("Dockerfile", dockerfile_content),
            "rpm": ("packaging/notebookbridge.rpm.spec", rpm_spec_content),
            "deb": ("debian/control", deb_control_content),
            "pyinstaller": ("packaging/notebookbridge.spec", pyinstaller_spec_content),
            "npm": ("package.json", npm_package_content),
        }

        generated_files: dict[str, Path] = {}
        for key, (rel_path, content) in templates.items():
            target_path = out / Path(rel_path)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(content, encoding="utf-8")
            generated_files[key] = target_path

        return generated_files
