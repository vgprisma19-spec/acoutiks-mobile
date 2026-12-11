#!/usr/bin/env python3
"""Patch the Acoutiks Android project before building the uploaded source ZIP."""
from __future__ import annotations

import base64
import gzip
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

AUDIO_SF2_PATCH_GZIP_B64 = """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"""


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


def patch_build_fixes(project: Path) -> None:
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
        "AKP manifest mapping byte limit",
    )
    if 'readBytesLimited(it, MAX_MAPPING_DEFINITION_BYTES, "Definição do instrumento excede o limite permitido.")' in text:
        raise RuntimeError("AKP mapping byte limit is still Int; expected an explicit Long conversion.")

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
        pass
    elif len(outer_indices) == 0 and len(inner_indices) == 1:
        anchor_indices = [
            i for i, line in enumerate(lines)
            if line.strip() == "val manifestZones = mutableListOf<AkpManifestZone>()"
            and len(line) - len(line.lstrip()) == 8
        ]
        if len(anchor_indices) != 1:
            raise RuntimeError("packageCandidatesToAkp scope anchor not found uniquely.")
        lines.insert(anchor_indices[0] + 1, "        " + declaration + "\n")
        inner_index = next(
            i for i, line in enumerate(lines)
            if line.strip() == declaration and len(line) - len(line.lstrip()) == 16
        )
        lines.pop(inner_index)
    else:
        raise RuntimeError("instrumentRegions has an unexpected declaration or scope.")
    source.write_text("".join(lines), encoding="utf-8")
    print("Validated build-fix types and AKP manifest scope.")

def patch_audio_and_sf2(project: Path) -> None:
    audio = project / "app/src/main/java/com/example/audio/PianoAudioEngine.kt"
    writer = project / "app/src/main/java/com/example/codec/SoundFont2Writer.kt"
    validator = project / "app/src/main/java/com/example/codec/SoundFont2Validator.kt"
    audio_test = project / "app/src/test/java/com/example/PianoAudioEnginePolyphonyTest.kt"

    already_patched = (
        audio.is_file() and "private var limiterGain = 1f" in audio.read_text(encoding="utf-8")
        and writer.is_file() and "ordinary.sortedBy { it.operator }" in writer.read_text(encoding="utf-8")
        and validator.is_file() and "ordinaryOperators == ordinaryOperators.sorted()" in validator.read_text(encoding="utf-8")
        and audio_test.is_file()
    )
    if already_patched:
        print("Audio/polyphony/SF2 patch already present; skipping duplicate application.")
        return

    patch_file = project / ".acoutiks_0_9_2.patch"
    try:
        patch_file.write_bytes(gzip.decompress(base64.b64decode(AUDIO_SF2_PATCH_GZIP_B64)))
        result = subprocess.run(
            ["patch", "-p1", "--batch", "--forward", "-i", str(patch_file)],
            cwd=project, text=True, capture_output=True
        )
        if result.returncode != 0:
            raise RuntimeError("Could not apply Acoutiks 0.9.2 patch.\n" + result.stdout + result.stderr)
        print(result.stdout.strip())
    finally:
        patch_file.unlink(missing_ok=True)


def set_project_version(project: Path) -> None:
    gradle = project / "app/build.gradle.kts"
    gradle_text = gradle.read_text(encoding="utf-8")
    pattern = re.compile(r'(versionCode\s*=\s*)(\d+)(\s+versionName\s*=\s*)"([^"]+)"')
    matches = list(pattern.finditer(gradle_text))
    if len(matches) != 1:
        raise RuntimeError("Could not uniquely locate Android versionCode/versionName.")
    match = matches[0]
    current = (int(match.group(2)), match.group(4))
    if current not in {(9, "0.9.0"), (10, "0.9.1"), (11, "0.9.2")}:
        raise RuntimeError(f"Unexpected app version {current}; refusing to overwrite it.")
    gradle_text = (
        gradle_text[:match.start()]
        + f'{match.group(1)}11{match.group(3)}"0.9.2"'
        + gradle_text[match.end():]
    )
    gradle.write_text(gradle_text, encoding="utf-8")

    readme = project / "README.md"
    if readme.is_file():
        readme_text = readme.read_text(encoding="utf-8")
        readme_text = re.sub(
            r'Versão do projeto: \*\*0\.9\.[01]\*\*.*',
            'Versão do projeto: **0.9.2** (polifonia otimizada, dinâmica de velocity, limiter de mix e compatibilidade SF2 mais estrita).',
            readme_text,
            count=1,
        )
        readme.write_text(readme_text, encoding="utf-8")

    report = project / "RELATORIO_ACOUTIKS_0_9_2_POLIFONIA_SF2.md"
    report.write_text(
        "# Acoutiks Mobile 0.9.2 — áudio polifônico e exportação SF2\n\n"
        "## Engine de áudio\n"
        "- Publicação das notas ativas uma vez por lote de comandos, em vez de uma vez por voz.\n"
        "- Remoção de alocações de estatísticas por bloco e redução de trabalho na thread de áudio.\n"
        "- Samples importados respeitam a velocity MIDI/toque.\n"
        "- Limitador de pico no mix stereo protege acordes e camadas contra clipping.\n\n"
        "## SoundFont 2\n"
        "- Geradores de zona em ordem canônica, com keyRange/velRange no início e sampleID no final.\n"
        "- initialAttenuation nunca recebe valor negativo; ganhos SFZ positivos são aplicados ao PCM.\n"
        "- Validador verifica duplicatas, ordem de geradores e intervalos MIDI/velocity.\n"
        "- Testes de estrutura SF2, ganho positivo, polifonia, velocity e clipping adicionados.\n\n"
        "A build e os testes automatizados não substituem a validação final no SoundFont Player do FL Studio Mobile em aparelho real.\n",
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
    patch_build_fixes(project)
    patch_audio_and_sf2(project)
    set_project_version(project)
    package_project(project, archive)
    print(f"Applied Acoutiks 0.9.2 audio/SF2 patch in {project}")
    print(f"Created corrected source ZIP: {archive} ({archive.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
