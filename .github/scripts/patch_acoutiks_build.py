#!/usr/bin/env python3
"""Patch the Acoutiks Android project before building the uploaded source ZIP."""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path


def replace_exact(text: str, old: str, new: str, expected: int, label: str) -> str:
    old_count = text.count(old)
    new_count = text.count(new)
    if old_count == expected:
        return text.replace(old, new)
    if old_count == 0 and new_count == expected:
        return text
    raise RuntimeError(
        f"Patch guard failed for {label}: expected {expected} old or fixed occurrences; "
        f"found old={old_count}, fixed={new_count}."
    )


def patch_project(project: Path) -> None:
    source = project / "app/src/main/java/com/example/importer/AkpArchiveManager.kt"
    if not source.is_file():
        raise FileNotFoundError(f"AkpArchiveManager.kt not found: {source}")
    text = source.read_text(encoding="utf-8")

    text = replace_exact(
        text,
        'readBytesLimited(it, MAX_MAPPING_DEFINITION_BYTES, "A definição SFZ excede 2 MiB.")',
        'readBytesLimited(it, MAX_MAPPING_DEFINITION_BYTES.toLong(), "A definição SFZ excede 2 MiB.")',
        2,
        "SFZ InputStream byte limit",
    )
    text = replace_exact(
        text,
        'readBytesLimited(it, MAX_MAPPING_DEFINITION_BYTES, "Definição do instrumento excede o limite permitido.")',
        'readBytesLimited(it, MAX_MAPPING_DEFINITION_BYTES.toLong(), "Definição do instrumento excede o limite permitido.")',
        1,
        "AKP instrument definition InputStream byte limit",
    )

    lines = text.splitlines(keepends=True)
    declaration = "val instrumentRegions = mutableListOf<AkpManifestRegion>()"
    outer_indices = [
        i for i, line in enumerate(lines)
        if line.strip() == declaration and len(line) - len(line.lstrip()) == 8
    ]
    inner_indices = [
        i for i, line in enumerate(lines)
        if line.strip() == declaration and len(line) - len(line.lstrip()) == 16
    ]
    if len(outer_indices) == 1 and len(inner_indices) == 0:
        pass  # Already patched.
    elif len(outer_indices) == 0 and len(inner_indices) == 1:
        anchor_indices = [
            i for i, line in enumerate(lines)
            if line.strip() == "val manifestZones = mutableListOf<AkpManifestZone>()"
            and len(line) - len(line.lstrip()) == 8
        ]
        if len(anchor_indices) != 1:
            raise RuntimeError("packageCandidatesToAkp scope anchor not found uniquely.")
        lines.insert(anchor_indices[0] + 1, "        " + declaration + "\n")
        lines.pop(inner_indices[0] + 1)
    else:
        raise RuntimeError("instrumentRegions has an unexpected declaration or scope.")
    text = "".join(lines)
    source.write_text(text, encoding="utf-8")

    # Print the exact archive-reading call sites in CI so compile failures can be
    # fixed against the real extracted source instead of guessed line numbers.
    print("=== AKP ARCHIVE MANAGER ZIP READ CALL SITES ===")
    source_lines = text.splitlines()
    shown = set()
    for line_number, line in enumerate(source_lines, start=1):
        if "readBytesLimited(" in line or "ZipInputStream" in line:
            first = max(1, line_number - 3)
            last = min(len(source_lines), line_number + 3)
            if any(number in shown for number in range(first, last + 1)):
                continue
            print(f"--- Kotlin lines {first}-{last} ---")
            for number in range(first, last + 1):
                print(f"{number}: {source_lines[number - 1]}")
                shown.add(number)
    print("=== END ZIP READ CALL SITES ===")

    gradle = project / "app/build.gradle.kts"
    gradle_text = gradle.read_text(encoding="utf-8")
    old_version = 'versionCode = 9\n    versionName = "0.9.0"'
    new_version = 'versionCode = 10\n    versionName = "0.9.1"'
    if old_version in gradle_text:
        gradle_text = gradle_text.replace(old_version, new_version, 1)
    elif new_version not in gradle_text:
        raise RuntimeError("Unexpected app version; refusing to overwrite it.")
    gradle.write_text(gradle_text, encoding="utf-8")

    readme = project / "README.md"
    if readme.is_file():
        readme_text = readme.read_text(encoding="utf-8")
        readme_text = readme_text.replace(
            'Versão do projeto: **0.9.0** (polifonia, carregamento de samples e correções do conversor SoundFont 2).',
            'Versão do projeto: **0.9.1** (correção de build no importador de bibliotecas e preservação do mapeamento SFZ).',
        )
        readme.write_text(readme_text, encoding="utf-8")

    report = project / "RELATORIO_ACOUTIKS_0_9_1_CORRECAO_BUILD.md"
    if not report.exists():
        report.write_text(
            "# Acoutiks Mobile 0.9.1 — Correção de build\n\n"
            "- Corrigida a conversão de Int para Long nos limites de leitura SFZ para InputStream.\n"
            "- Corrigida a conversão de Int para Long ao validar definições de instrumentos em arquivos AKP.\n"
            "- Movida a lista instrumentRegions para o escopo da função de empacotamento, "
            "mantendo-a disponível após o fechamento do ZIP writer.\n"
            "- Incrementado versionCode para 10 e versionName para 0.9.1.\n"
            "- O formato AKP, os samples originais e as regras de mapeamento SFZ não foram alterados.\n",
            encoding="utf-8",
        )


def package_project(project: Path, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(project.rglob("*")):
            if not path.is_file():
                continue
            if path.is_symlink():
                raise RuntimeError(f"Symlink is not allowed in source package: {path}")
            zf.write(path, arcname=path.relative_to(project).as_posix())


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: patch_acoutiks_build.py PROJECT_DIR OUTPUT_ZIP", file=sys.stderr)
        return 2
    project = Path(sys.argv[1]).resolve()
    archive = Path(sys.argv[2]).resolve()
    if not project.is_dir():
        raise NotADirectoryError(project)
    patch_project(project)
    package_project(project, archive)
    print(f"Applied Acoutiks 0.9.1 build fix in {project}")
    print(f"Created corrected source ZIP: {archive} ({archive.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
