#!/usr/bin/env python3
"""Patch the Acoutiks Android project before building the uploaded source ZIP."""
from __future__ import annotations

import re
import shutil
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
    final_text = "".join(lines)
    if final_text != source.read_text(encoding="utf-8"):
        source.write_text(final_text, encoding="utf-8")


def patch_audio(project: Path) -> None:
    path = project / "app/src/main/java/com/example/audio/PianoAudioEngine.kt"
    text = path.read_text(encoding="utf-8")
    original_text = text

    text = replace_exact(
        text,
        "    private var effectsProcessor = InstrumentEffectsProcessor(SAMPLE_RATE)\n\n    @Volatile private var running = false\n",
        "    private var effectsProcessor = InstrumentEffectsProcessor(SAMPLE_RATE)\n"
        "    // Render-thread-owned meters and limiter state: no per-buffer result objects or allocations.\n"
        "    private var lastChunkActiveCount = 0\n"
        "    private var lastChunkPeak = 0f\n"
        "    private var limiterGain = 1f\n\n"
        "    @Volatile private var running = false\n",
        1,
        "audio render telemetry fields",
    )
    text = replace_exact(text, "                    val stats = renderChunk()\n", "                    renderChunk()\n", 1, "chunk stats allocation removal")
    text = replace_exact(
        text,
        "                        val db = if (stats.peak > 0.0001f) 20f * log10(stats.peak) else -60f\n"
        "                        _telemetry.update {\n"
        "                            it.copy(\n"
        "                                activeVoices = stats.activeCount,\n"
        "                                peakNormalized = stats.peak,\n",
        "                        val peak = lastChunkPeak\n"
        "                        val db = if (peak > 0.0001f) 20f * log10(peak) else -60f\n"
        "                        _telemetry.update {\n"
        "                            it.copy(\n"
        "                                activeVoices = lastChunkActiveCount,\n"
        "                                peakNormalized = peak,\n",
        1,
        "audio telemetry snapshot",
    )
    text = replace_exact(
        text,
        "        voices.firstOrNull { it.stage == EnvelopeStage.IDLE }?.let { return it }\n",
        "        for (voice in voices) {\n"
        "            if (voice.stage == EnvelopeStage.IDLE) return voice\n"
        "        }\n",
        1,
        "real-time voice allocation",
    )
    text = replace_exact(
        text,
        "    private fun processAudioCommands() {\n"
        "        while (true) {\n"
        "            when (val command = audioCommands.poll() ?: break) {\n"
        "                is AudioCommand.StartNote -> startVoice(command.note, command.velocity, command.zone, command.converter, command.stackSameNote)\n"
        "                is AudioCommand.StopNote -> stopVoice(command.note)\n"
        "                is AudioCommand.Sustain -> applySustain(command.down)\n"
        "                AudioCommand.StopAll -> stopAllVoices()\n"
        "                AudioCommand.ResetVoices -> resetVoicesOnRenderThread()\n"
        "            }\n"
        "        }\n"
        "    }\n",
        "    private fun processAudioCommands() {\n"
        "        var activeNotesChanged = false\n"
        "        while (true) {\n"
        "            when (val command = audioCommands.poll() ?: break) {\n"
        "                is AudioCommand.StartNote -> {\n"
        "                    startVoice(command.note, command.velocity, command.zone, command.converter, command.stackSameNote)\n"
        "                    activeNotesChanged = true\n"
        "                }\n"
        "                is AudioCommand.StopNote -> {\n"
        "                    stopVoice(command.note)\n"
        "                    activeNotesChanged = true\n"
        "                }\n"
        "                is AudioCommand.Sustain -> applySustain(command.down)\n"
        "                AudioCommand.StopAll -> {\n"
        "                    stopAllVoices()\n"
        "                    activeNotesChanged = true\n"
        "                }\n"
        "                AudioCommand.ResetVoices -> resetVoicesOnRenderThread()\n"
        "            }\n"
        "        }\n"
        "        // Publish once after the command batch, not once per note/layer on the audio thread.\n"
        "        if (activeNotesChanged) updateActiveNotesSnapshot()\n"
        "    }\n",
        1,
        "batched active-note state publication",
    )
    text = replace_exact(
        text,
        "        val existingSameNote = if (stackSameNote) null else voices.firstOrNull {\n"
        "            it.stage != EnvelopeStage.IDLE && it.midiNote == midiNote && it.heldByKey\n"
        "        }\n",
        "        var existingSameNote: Voice? = null\n"
        "        if (!stackSameNote) {\n"
        "            for (candidate in voices) {\n"
        "                if (candidate.stage != EnvelopeStage.IDLE && candidate.midiNote == midiNote && candidate.heldByKey) {\n"
        "                    existingSameNote = candidate\n"
        "                    break\n"
        "                }\n"
        "            }\n"
        "        }\n",
        1,
        "same-note voice lookup",
    )
    text = replace_exact(
        text,
        "        voice.velocityNorm = if (zone != null) 1.0f else curvedVelocity\n",
        "        // Imported samples must keep MIDI/touch dynamics instead of forcing every voice to unity.\n"
        "        voice.velocityNorm = curvedVelocity\n",
        1,
        "imported sample velocity",
    )
    snapshot_call = "        updateActiveNotesSnapshot()\n"
    if text.count(snapshot_call) == 3:
        text = text.replace(snapshot_call, "")
    elif text.count(snapshot_call) == 0 and "if (activeNotesChanged) updateActiveNotesSnapshot()" in text:
        pass
    else:
        raise RuntimeError("Unexpected active-note snapshot publication call count.")
    text = replace_exact(
        text,
        "        sustainPedalDown = false\n"
        "        _activeNotes.value = emptySet()\n"
        "    }\n\n"
        "    private data class ChunkStats(val activeCount: Int, val peak: Float)\n\n"
        "    private fun renderChunk(): ChunkStats {\n",
        "        sustainPedalDown = false\n"
        "        limiterGain = 1f\n"
        "        lastChunkActiveCount = 0\n"
        "        lastChunkPeak = 0f\n"
        "        _activeNotes.value = emptySet()\n"
        "    }\n\n"
        "    private fun renderChunk() {\n",
        1,
        "render buffer stats allocation",
    )
    unscaled_sample_mix = (
        "                        mixL[i] += sL\n"
        "                        mixR[i] += sR\n"
    )
    scaled_sample_mix = (
        "                        val sampleGain = voice.velocityNorm\n"
        "                        mixL[i] += sL * sampleGain\n"
        "                        mixR[i] += sR * sampleGain\n"
    )
    releasing_sample_mix = (
        "                        val sampleGain = voice.velocityNorm * voice.envLevel\n"
        "                        mixL[i] += sL * sampleGain\n"
        "                        mixR[i] += sR * sampleGain\n"
    )
    if text.count(unscaled_sample_mix) == 1:
        text = text.replace(unscaled_sample_mix, scaled_sample_mix)
    elif text.count(scaled_sample_mix) == 1 or text.count(releasing_sample_mix) == 1:
        pass
    else:
        raise RuntimeError(
            "Patch guard failed for imported sample velocity: expected one unscaled mix "
            "or a recognized velocity-scaled mix."
        )
    text = replace_exact(
        text,
        "        var peak = 0f\n"
        "        val vol = masterVolume\n"
        "        for (i in 0 until CHUNK_FRAMES) {\n"
        "            val left = mixL[i] * vol\n"
        "            val right = mixR[i] * vol\n",
        "        // Limit the summed signal before AudioTrack output to prevent chord/layer clipping.\n"
        "        var blockPeak = 0f\n"
        "        for (i in 0 until CHUNK_FRAMES) {\n"
        "            blockPeak = maxOf(blockPeak, abs(mixL[i]), abs(mixR[i]))\n"
        "        }\n"
        "        val targetLimiterGain = if (blockPeak > 0.95f) 0.95f / blockPeak else 1f\n"
        "        limiterGain = if (targetLimiterGain < limiterGain) targetLimiterGain else minOf(1f, limiterGain + 0.01f)\n"
        "\n"
        "        var peak = 0f\n"
        "        val outputGain = masterVolume * limiterGain\n"
        "        for (i in 0 until CHUNK_FRAMES) {\n"
        "            val left = mixL[i] * outputGain\n"
        "            val right = mixR[i] * outputGain\n",
        1,
        "polyphonic mix limiter",
    )
    text = replace_exact(
        text,
        "        return ChunkStats(activeVoicesCount, peak)\n",
        "        lastChunkActiveCount = activeVoicesCount\n"
        "        lastChunkPeak = peak\n",
        1,
        "chunk telemetry assignment",
    )
    if text != original_text:
        path.write_text(text, encoding="utf-8")


def patch_sf2_writer(project: Path) -> None:
    path = project / "app/src/main/java/com/example/codec/SoundFont2Writer.kt"
    text = path.read_text(encoding="utf-8")
    current_writer_markers = (
        "result += ordinary.sortedBy { it.operator }",
        "zone.volumeDb.coerceAtMost(0f)",
        "writePcm16(out, pcm.left, start, end, pcmGain)",
        "gain: Float = 1f",
    )
    if all(marker in text for marker in current_writer_markers):
        return
    original_text = text
    text = replace_exact(
        text,
        "import kotlin.math.ln\nimport kotlin.math.roundToInt\n",
        "import kotlin.math.ln\nimport kotlin.math.pow\nimport kotlin.math.roundToInt\n",
        1,
        "positive SFZ gain math",
    )
    text = replace_exact(
        text,
        "                    writePcm16(out, pcm.left, start, end)\n"
        "                    writeZeros(out, GUARD_SAMPLES)\n"
        "                    if (plan.metadata.channels == 2) {\n"
        "                        val right = pcm.right ?: error(\"Sample estéreo sem canal direito: ${plan.metadata.sampleName}\")\n"
        "                        writePcm16(out, right, start, end)\n",
        "                    val pcmGain = if (plan.metadata.volumeDb > 0f) {\n"
        "                        10.0.pow(plan.metadata.volumeDb / 20.0).toFloat()\n"
        "                    } else 1f\n"
        "                    writePcm16(out, pcm.left, start, end, pcmGain)\n"
        "                    writeZeros(out, GUARD_SAMPLES)\n"
        "                    if (plan.metadata.channels == 2) {\n"
        "                        val right = pcm.right ?: error(\"Sample estéreo sem canal direito: ${plan.metadata.sampleName}\")\n"
        "                        writePcm16(out, right, start, end, pcmGain)\n",
        1,
        "positive SFZ volume PCM gain",
    )

    old_function = '''    private fun zoneGeneratorList(zone: SoundFontZoneMetadata, keyRange: KeyRange): List<Generator> {
        val result = ArrayList<Generator>(12)
        result += Generator(43, packRange(keyRange.low, keyRange.high)) // keyRange
        result += Generator(44, packRange(zone.lowVelocity, zone.highVelocity)) // velRange

        val panAmount = (zone.pan * 5f).roundToInt().coerceIn(-500, 500)
        if (panAmount != 0) result += Generator(17, panAmount) // pan
        val attenuation = (-zone.volumeDb * 10f).roundToInt().coerceIn(-120, 1440)
        if (attenuation != 0) result += Generator(48, attenuation) // initialAttenuation
        zone.attackSeconds?.let { result += Generator(34, toTimecents(it)) }
        zone.decaySeconds?.let { result += Generator(36, toTimecents(it)) }
        zone.sustainLevel?.let { level ->
            val centibels = if (level <= 0f) 1440 else (-200.0 * kotlin.math.log10(level.toDouble())).roundToInt()
            result += Generator(37, centibels.coerceIn(0, 1440))
        }
        zone.releaseSeconds?.let { result += Generator(38, toTimecents(it)) }

        val coarseTune = zone.tuneCents / 100
        val fineTune = zone.tuneCents - coarseTune * 100
        if (coarseTune != 0) result += Generator(51, coarseTune)
        if (fineTune != 0) result += Generator(52, fineTune)
        result += Generator(54, zone.sampleMode) // sampleModes; explicit one-shot when no loop
        result += Generator(53, 0) // sampleID placeholder, replaced per planned zone and must be last
        return result
    }
'''
    new_function = '''    private fun zoneGeneratorList(zone: SoundFontZoneMetadata, keyRange: KeyRange): List<Generator> {
        val result = ArrayList<Generator>(12)
        // Strict readers expect key/velocity ranges first, ordered normal generators, and sampleID last.
        result += Generator(43, packRange(keyRange.low, keyRange.high))
        result += Generator(44, packRange(zone.lowVelocity, zone.highVelocity))

        val ordinary = ArrayList<Generator>(10)
        val panAmount = (zone.pan * 5f).roundToInt().coerceIn(-500, 500)
        if (panAmount != 0) ordinary += Generator(17, panAmount)

        // SF2 initialAttenuation is non-negative. Positive gain is baked into the sample PCM.
        val attenuation = (-zone.volumeDb.coerceAtMost(0f) * 10f).roundToInt().coerceIn(0, 1440)
        if (attenuation != 0) ordinary += Generator(48, attenuation)
        zone.attackSeconds?.let { ordinary += Generator(34, toTimecents(it)) }
        zone.decaySeconds?.let { ordinary += Generator(36, toTimecents(it)) }
        zone.sustainLevel?.let { level ->
            val centibels = if (level <= 0f) 1440 else (-200.0 * kotlin.math.log10(level.toDouble())).roundToInt()
            ordinary += Generator(37, centibels.coerceIn(0, 1440))
        }
        zone.releaseSeconds?.let { ordinary += Generator(38, toTimecents(it)) }

        val coarseTune = zone.tuneCents / 100
        val fineTune = zone.tuneCents - coarseTune * 100
        if (coarseTune != 0) ordinary += Generator(51, coarseTune)
        if (fineTune != 0) ordinary += Generator(52, fineTune)
        ordinary += Generator(54, zone.sampleMode)
        result += ordinary.sortedBy { it.operator }
        result += Generator(53, 0)
        return result
    }
'''
    text = replace_exact(text, old_function, new_function, 1, "canonical SF2 generator order")

    old_write = '''    private fun writePcm16(out: LittleEndianOutput, samples: FloatArray, start: Int, end: Int) {
        for (index in start until end) {
            val value = samples[index]
            val safe = if (value.isFinite()) value.coerceIn(-1f, 1f) else 0f
'''
    new_write = '''    private fun writePcm16(
        out: LittleEndianOutput,
        samples: FloatArray,
        start: Int,
        end: Int,
        gain: Float = 1f
    ) {
        for (index in start until end) {
            val value = samples[index] * gain
            val safe = if (value.isFinite()) value.coerceIn(-1f, 1f) else 0f
'''
    text = replace_exact(text, old_write, new_write, 1, "SF2 PCM gain")
    if text != original_text:
        path.write_text(text, encoding="utf-8")


def patch_sf2_validator(project: Path) -> None:
    path = project / "app/src/main/java/com/example/codec/SoundFont2Validator.kt"
    text = path.read_text(encoding="utf-8")
    if "ordinaryOperators == ordinaryOperators.sorted()" in text:
        return
    original_text = text
    text = replace_exact(
        text,
        "                var sampleId: Int? = null\n"
        "                var sampleModes: Int? = null\n"
        "                for (generatorIndex in bagStart until bagEnd) {\n",
        "                var sampleId: Int? = null\n"
        "                var sampleModes: Int? = null\n"
        "                val operators = ArrayList<Int>(bagEnd - bagStart)\n"
        "                val amounts = HashMap<Int, Int>()\n"
        "                for (generatorIndex in bagStart until bagEnd) {\n",
        1,
        "SF2 generator validator data",
    )
    text = replace_exact(
        text,
        "                    val amount = readU16(input, offset + 2L)\n"
        "                    if (operator == 53) {\n",
        "                    val amount = readU16(input, offset + 2L)\n"
        "                    operators += operator\n"
        "                    amounts[operator] = amount\n"
        "                    if (operator == 53) {\n",
        1,
        "SF2 generator validator records",
    )
    text = replace_exact(
        text,
        "                require(sampleId != null && sampleId in 0 until sampleCount) {\n",
        "                require(operators.distinct().size == operators.size) {\n"
        "                    \"A zona $zoneIndex contém geradores SF2 duplicados.\"\n"
        "                }\n"
        "                val keyRangePosition = operators.indexOf(43)\n"
        "                val velocityRangePosition = operators.indexOf(44)\n"
        "                require(keyRangePosition == -1 || keyRangePosition == 0) {\n"
        "                    \"keyRange precisa ser o primeiro gerador da zona $zoneIndex.\"\n"
        "                }\n"
        "                require(velocityRangePosition == -1 || velocityRangePosition == if (keyRangePosition >= 0) 1 else 0) {\n"
        "                    \"velRange precisa vir logo depois de keyRange na zona $zoneIndex.\"\n"
        "                }\n"
        "                val ordinaryOperators = operators.filterNot { it == 43 || it == 44 || it == 53 }\n"
        "                require(ordinaryOperators == ordinaryOperators.sorted()) {\n"
        "                    \"Os geradores de parâmetros da zona $zoneIndex não estão na ordem canônica SF2.\"\n"
        "                }\n"
        "                for (rangeOperator in intArrayOf(43, 44)) {\n"
        "                    val packed = amounts[rangeOperator] ?: continue\n"
        "                    val low = packed and 0xFF\n"
        "                    val high = (packed ushr 8) and 0xFF\n"
        "                    require(low in 0..127 && high in low..127) {\n"
        "                        \"Faixa key/velocity inválida na zona $zoneIndex.\"\n"
        "                    }\n"
        "                }\n"
        "                require(sampleId != null && sampleId in 0 until sampleCount) {\n",
        1,
        "SF2 generator canonical validation",
    )
    if text != original_text:
        path.write_text(text, encoding="utf-8")


def patch_sf2_tests(project: Path) -> None:
    path = project / "app/src/test/java/com/example/SoundFont2WriterTest.kt"
    text = path.read_text(encoding="utf-8")
    if (
        "fun generatorsUseCanonicalOrderForStrictMobileSoundFontReaders()" in text
        and "fun positiveSfzVolumeIsBakedIntoPcmInsteadOfWritingNegativeAttenuation()" in text
    ):
        return
    text = replace_exact(text, 'assertEquals(3 * 12, chunkSize(bytes, pdta, "igen"))', 'assertEquals(4 * 12, chunkSize(bytes, pdta, "igen"))', 1, "SF2 canonical generator record count")
    text = replace_exact(text, 'listOf(zone("unmapped", 0, 1, 127, 44_100, 32, 1))', 'listOf(zone("unmapped", -1, 1, 127, 44_100, 32, 1))', 1, "unmapped-note fixture")

    marker = "    @Test\n    fun exportedBankPassesStructuralValidator() {"
    tests = '''    @Test
    fun generatorsUseCanonicalOrderForStrictMobileSoundFontReaders() {
        val zone = SoundFontZoneMetadata(
            sampleName = "Violin_C4", rootNote = 60, lowVelocity = 1, highVelocity = 127,
            sampleRate = 44100, frameCount = 256, channels = 1,
            pan = -25f, volumeDb = -3f, attackSeconds = 0.01f, decaySeconds = 0.2f,
            sustainLevel = 0.8f, releaseSeconds = 0.3f, tuneCents = 125, sampleMode = 1,
            loopStartFrame = 16, loopEndFrame = 220
        )
        val output = ByteArrayOutputStream()
        SoundFont2Writer.write(output, "Strict Mobile Reader", listOf(zone), loadPcm = {
            SoundFontPcm(FloatArray(256) { 0.1f })
        })
        val bytes = output.toByteArray()
        val pdta = findList(bytes, "pdta")
        val igenOffset = findChunk(bytes, pdta.first, pdta.second, "igen") + 8
        val operators = (0 until chunkSize(bytes, pdta, "igen") / 4).map { index ->
            u16(bytes, igenOffset + index * 4)
        }
        assertEquals(listOf(43, 44, 17, 34, 36, 37, 38, 48, 51, 52, 54, 53), operators)
    }

    @Test
    fun positiveSfzVolumeIsBakedIntoPcmInsteadOfWritingNegativeAttenuation() {
        val zone = SoundFontZoneMetadata(
            sampleName = "Bright_C4", rootNote = 60, lowVelocity = 1, highVelocity = 127,
            sampleRate = 44100, frameCount = 32, channels = 1, volumeDb = 6f
        )
        val output = ByteArrayOutputStream()
        SoundFont2Writer.write(output, "Positive Gain", listOf(zone), loadPcm = {
            SoundFontPcm(FloatArray(32) { 0.25f })
        })
        val bytes = output.toByteArray()
        val pdta = findList(bytes, "pdta")
        val igenOffset = findChunk(bytes, pdta.first, pdta.second, "igen") + 8
        val generatorCount = chunkSize(bytes, pdta, "igen") / 4
        val attenuationGenerators = (0 until generatorCount).count { index ->
            u16(bytes, igenOffset + index * 4) == 48
        }
        assertEquals(0, attenuationGenerators)
        val sdta = findList(bytes, "sdta")
        val smplOffset = findChunk(bytes, sdta.first, sdta.second, "smpl") + 8
        val pcmValue = ByteBuffer.wrap(bytes, smplOffset, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt()
        assertTrue("positive SFZ volume must be reflected in the stored PCM", pcmValue in 16300..16450)
    }

'''
    has_order_test = "fun generatorsUseCanonicalOrderForStrictMobileSoundFontReaders()" in text
    has_gain_test = "fun positiveSfzVolumeIsBakedIntoPcmInsteadOfWritingNegativeAttenuation()" in text
    if not has_order_test and not has_gain_test and marker in text:
        text = text.replace(marker, tests + marker, 1)
    elif not (has_order_test and has_gain_test):
        raise RuntimeError("SF2 compatibility tests are only partially present.")
    if text != path.read_text(encoding="utf-8"):
        path.write_text(text, encoding="utf-8")


def patch_selector_test_order(project: Path) -> None:
    path = project / "app/src/test/java/com/example/SampleZoneSelectorTest.kt"
    text = path.read_text(encoding="utf-8")
    text = replace_exact(
        text,
        'assertEquals(listOf("violin-soft", "violin-body-layer"), index.selectAll(62, 50).map { it.zone.entryName }.sorted())',
        'assertEquals(listOf("violin-body-layer", "violin-soft"), index.selectAll(62, 50).map { it.zone.entryName }.sorted())',
        1,
        "sorted explicit SFZ layer expectation",
    )
    if text != path.read_text(encoding="utf-8"):
        path.write_text(text, encoding="utf-8")


AUDIO_TEST = '''package com.example

import com.example.audio.PianoAudioEngine
import com.example.audio.SampleBuffer
import com.example.model.SampleZoneSpec
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(manifest = Config.NONE)
class PianoAudioEnginePolyphonyTest {
    private fun fullRangeZone() = SampleZoneSpec(
        libraryId = "polyphony-test",
        entryName = "full-range",
        rootNote = 60,
        lowNote = 48,
        highNote = 72,
        lowVelocity = 1,
        highVelocity = 127,
        sampleRate = 44_100,
        channels = 2,
        frameCount = 4096,
        explicitKeyRange = true
    )

    private fun render(engine: PianoAudioEngine) {
        PianoAudioEngine::class.java.getDeclaredMethod("renderChunk").apply {
            isAccessible = true
            invoke(engine)
        }
    }

    private fun activeVoices(engine: PianoAudioEngine): Int {
        val voices = PianoAudioEngine::class.java.getDeclaredField("voices").apply {
            isAccessible = true
        }.get(engine) as Array<*>
        return voices.count { voice ->
            val stage = voice!!::class.java.getDeclaredField("stage").apply {
                isAccessible = true
            }.get(voice)
            stage.toString() != "IDLE"
        }
    }

    private fun output(engine: PianoAudioEngine): FloatArray =
        PianoAudioEngine::class.java.getDeclaredField("pcmFloatOut").apply {
            isAccessible = true
        }.get(engine) as FloatArray

    @Test
    fun eightSimultaneousImportedNotesAreMixedWithoutClipping() {
        val zone = fullRangeZone()
        val engine = PianoAudioEngine()
        engine.setActiveLibrary("polyphony-test", "Test", "/polyphony.akp", listOf(zone))
        val pcm = FloatArray(4096) { 0.25f }
        engine.sampleCache.putBuffer("/polyphony.akp", zone.entryName, SampleBuffer(44_100, 2, pcm, pcm))

        for (note in 48..55) engine.noteOn(note, 127)
        render(engine)

        assertEquals(8, activeVoices(engine))
        val peak = output(engine).maxOf { kotlin.math.abs(it) }
        assertTrue("summed sample output exceeded limiter ceiling: $peak", peak <= 0.951f)
        assertTrue("chord output unexpectedly silent", peak > 0.5f)
    }

    @Test
    fun importedSamplePlaybackRespectsTouchVelocity() {
        val zone = fullRangeZone()
        val engine = PianoAudioEngine()
        engine.setActiveLibrary("polyphony-test", "Test", "/velocity.akp", listOf(zone))
        val pcm = FloatArray(4096) { 0.25f }
        engine.sampleCache.putBuffer("/velocity.akp", zone.entryName, SampleBuffer(44_100, 2, pcm, pcm))

        engine.noteOn(60, 32)
        render(engine)
        val softPeak = output(engine).maxOf { kotlin.math.abs(it) }

        PianoAudioEngine::class.java.getDeclaredMethod("resetVoicesOnRenderThread").apply {
            isAccessible = true
            invoke(engine)
        }
        engine.noteOn(60, 127)
        render(engine)
        val loudPeak = output(engine).maxOf { kotlin.math.abs(it) }

        assertTrue("sample velocity was ignored: soft=$softPeak loud=$loudPeak", loudPeak > softPeak * 2.5f)
    }
}
'''


def patch_audio_tests(project: Path) -> None:
    path = project / "app/src/test/java/com/example/PianoAudioEnginePolyphonyTest.kt"
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if "eightSimultaneousImportedNotesAreMixedWithoutClipping" in existing and "importedSamplePlaybackRespectsTouchVelocity" in existing:
            return
        raise RuntimeError("PianoAudioEnginePolyphonyTest.kt exists but does not match the expected tests.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(AUDIO_TEST, encoding="utf-8")


def set_project_version(project: Path) -> None:
    gradle = project / "app/build.gradle.kts"
    gradle_text = gradle.read_text(encoding="utf-8")
    pattern = re.compile(r'(versionCode\s*=\s*)(\d+)(\s+versionName\s*=\s*)"([^"]+)"')
    matches = list(pattern.finditer(gradle_text))
    if len(matches) != 1:
        raise RuntimeError("Could not uniquely locate Android versionCode/versionName.")
    match = matches[0]
    current_code = int(match.group(2))
    current_name = match.group(4)
    version_match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", current_name)
    if not version_match or current_code < 1:
        raise RuntimeError(
            f"Unexpected Android version metadata: code={current_code}, name={current_name!r}."
        )
    current_version = tuple(map(int, version_match.groups()))
    needs_092_upgrade = current_version < (0, 9, 2)
    if needs_092_upgrade:
        gradle_text = (
            gradle_text[:match.start()]
            + f'{match.group(1)}{max(current_code + 1, 11)}{match.group(3)}"0.9.2"'
            + gradle_text[match.end():]
        )
        gradle.write_text(gradle_text, encoding="utf-8")

    readme = project / "README.md"
    if needs_092_upgrade and readme.is_file():
        readme_text = readme.read_text(encoding="utf-8")
        readme_text = re.sub(
            r'Versão do projeto: \*\*0\.9\.[01]\*\*.*',
            'Versão do projeto: **0.9.2** (polifonia otimizada, dinâmica de velocity, limiter de mix e compatibilidade SF2 mais estrita).',
            readme_text,
            count=1,
        )
        if readme_text != readme.read_text(encoding="utf-8"):
            readme.write_text(readme_text, encoding="utf-8")

    if current_version > (0, 9, 2):
        return

    report = project / "RELATORIO_ACOUTIKS_0_9_2_POLIFONIA_SF2.md"
    report_content = (
        "# Acoutiks Mobile 0.9.2 — áudio polifônico e exportação SF2\n\n"
        "## Engine de áudio\n"
        "- Publicação de notas ativas uma vez por lote de comandos, não uma vez por voz.\n"
        "- Remoção de alocações de estatísticas por bloco e redução do trabalho na thread de áudio.\n"
        "- Samples importados respeitam a velocity MIDI/toque.\n"
        "- Limitador de pico no mix stereo protege acordes e camadas contra clipping.\n\n"
        "## SoundFont 2\n"
        "- Geradores de zona em ordem canônica, keyRange/velRange no início e sampleID no final.\n"
        "- initialAttenuation nunca recebe valor negativo; ganhos SFZ positivos são aplicados ao PCM.\n"
        "- Validador verifica geradores duplicados, ordenação e intervalos MIDI/velocity.\n"
        "- Testes de compatibilidade SF2, polifonia, velocity e clipping adicionados.\n\n"
        "A build e os testes automatizados não substituem validação final no SoundFont Player do FL Studio Mobile em aparelho real.\n"
    )
    if not report.is_file():
        report.write_text(report_content, encoding="utf-8")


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
    patch_audio(project)
    patch_sf2_writer(project)
    patch_sf2_validator(project)
    patch_sf2_tests(project)
    patch_selector_test_order(project)
    patch_audio_tests(project)
    set_project_version(project)
    package_project(project, archive)
    print(f"Applied Acoutiks compatibility fixes in {project}")
    print(f"Created corrected source ZIP: {archive} ({archive.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
