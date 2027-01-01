package com.demonad112.jarvis

import kotlin.math.roundToInt
import kotlin.math.sqrt

internal const val DEFAULT_GEMINI_VOICE = "Charon"
internal const val DEFAULT_TTS_MODEL = "gemini-3.8-flash-lite-tts"
internal const val PCM_SAMPLE_RATE = 24_000

// ElevenLabs parity with Windows providers/tts_elevenlabs.py
internal const val ELEVENLABS_DEFAULT_VOICE = "x8syuETaTA9JYwAbE2JM"
internal const val ELEVENLABS_DEFAULT_MODEL = "eleven_flash_v2_5"

// Full 30-voice Gemini Live / Gemini TTS prebuilt catalog — kept in sync with
// Windows memory/config_manager.py::AVAILABLE_VOICES.
internal val GEMINI_VOICES = listOf(
    "Charon", "Puck", "Kore", "Fenrir", "Aoede",
    "Orus", "Zephyr", "Leda", "Iapetus", "Sulafat",
    "Algieba", "Alnilam", "Rasalgethi", "Sadaltager", "Schedar",
    "Achird", "Umbriel", "Sadachbia", "Algenib", "Enceladus",
    "Zubenelgenubi", "Erinome", "Gacrux", "Despina", "Vindemiatrix",
    "Achernar", "Callirrhoe", "Autonoe", "Laomedeia", "Pulcherrima"
)

internal enum class VoiceEngineMode(val id: String, val label: String) {
    Auto("auto", "Auto"),
    Gemini("gemini", "Gemini"),
    ElevenLabs("elevenlabs", "ElevenLabs"),
    SherpaOffline("sherpa", "Offline Neural"),
    Offline("offline", "System Offline");

    companion object {
        fun fromId(id: String?): VoiceEngineMode = entries.firstOrNull { it.id == id } ?: Auto
    }
}

// Commercial-safe Piper IDs synced with Windows providers/tts_piper.py::PIPER_VOICE_PRESETS.
// Never includes en_GB-alan (license changed to All Rights Reserved Dec 1, 2026).
internal enum class VoicePreset(
    val id: String,
    val label: String,
    val geminiVoice: String,
    val piperVoiceId: String,
    val piperLicense: String,
    val localeTag: String
) {
    ClassicJarvis(
        id = "classic_jarvis",
        label = "Classic JARVIS",
        geminiVoice = "Charon",
        piperVoiceId = "en_GB-northern_english_male-medium",
        piperLicense = "CC-BY-SA 4.0",
        localeTag = "en-GB"
    ),
    DeepAnalytical(
        id = "deep_analytical",
        label = "Deep Analytical",
        geminiVoice = "Orus",
        piperVoiceId = "en_GB-aru-medium",
        piperLicense = "CC BY 4.0",
        localeTag = "en-GB"
    ),
    CrispExecutive(
        id = "crisp_executive",
        label = "Crisp Executive",
        geminiVoice = "Kore",
        piperVoiceId = "en_GB-cori-medium",
        piperLicense = "CC BY 4.0",
        localeTag = "en-GB"
    ),
    WarmConversational(
        id = "warm_conversational",
        label = "Warm Conversational",
        geminiVoice = "Sulafat",
        piperVoiceId = "en_GB-alba-medium",
        piperLicense = "CC BY 4.0",
        localeTag = "en-GB"
    ),
    FastTactical(
        id = "fast_tactical",
        label = "Fast Tactical",
        geminiVoice = "Iapetus",
        piperVoiceId = "en_US-joe-medium",
        piperLicense = "CC0",
        localeTag = "en-US"
    );

    companion object {
        fun fromId(id: String?): VoicePreset = entries.firstOrNull { it.id == id } ?: ClassicJarvis
    }
}

internal val PIPER_VOICE_IDS: List<String> = VoicePreset.entries.map { it.piperVoiceId }

/**
 * Extracts raw 16-bit little-endian PCM bytes from either a complete RIFF/WAVE
 * payload (stripping both the leading header and any trailing metadata chunks
 * that can otherwise play as a static burst) or passes raw PCM bytes through.
 */
internal fun extractPcm16FromAudio(bytes: ByteArray): ByteArray {
    if (bytes.size < 12) return bytes
    val isRiff = bytes[0] == 'R'.code.toByte() && bytes[1] == 'I'.code.toByte() &&
        bytes[2] == 'F'.code.toByte() && bytes[3] == 'F'.code.toByte()
    val isWave = bytes[8] == 'W'.code.toByte() && bytes[9] == 'A'.code.toByte() &&
        bytes[10] == 'V'.code.toByte() && bytes[11] == 'E'.code.toByte()
    if (!isRiff || !isWave) return bytes

    var pos = 12
    while (pos + 8 <= bytes.size) {
        val isData = bytes[pos] == 'd'.code.toByte() && bytes[pos + 1] == 'a'.code.toByte() &&
            bytes[pos + 2] == 't'.code.toByte() && bytes[pos + 3] == 'a'.code.toByte()
        val chunkSize = (bytes[pos + 4].toInt() and 0xFF) or
            ((bytes[pos + 5].toInt() and 0xFF) shl 8) or
            ((bytes[pos + 6].toInt() and 0xFF) shl 16) or
            ((bytes[pos + 7].toInt() and 0xFF) shl 24)
        if (chunkSize < 0) break
        val dataStart = pos + 8
        if (isData) {
            val dataEnd = minOf(dataStart + chunkSize, bytes.size)
            return if (dataEnd > dataStart) bytes.copyOfRange(dataStart, dataEnd) else ByteArray(0)
        }
        val padded = chunkSize + (chunkSize and 1)
        pos = dataStart + padded
    }
    return bytes
}

/**
 * Converts normalized [-1f, 1f] float audio samples from a local neural TTS
 * model (such as Piper 22.05 kHz via sherpa-onnx) into 24 kHz 16-bit signed
 * little-endian mono PCM for direct playback and live amplitude metering.
 */
internal fun floatSamplesToPcm16(
    samples: FloatArray,
    srcSampleRate: Int,
    dstSampleRate: Int = PCM_SAMPLE_RATE
): ByteArray {
    if (samples.isEmpty() || srcSampleRate <= 0 || dstSampleRate <= 0) return ByteArray(0)
    val outCount = if (srcSampleRate == dstSampleRate) {
        samples.size
    } else {
        ((samples.size.toLong() * dstSampleRate) / srcSampleRate).toInt().coerceAtLeast(1)
    }
    val out = ByteArray(outCount * 2)
    val ratio = srcSampleRate.toDouble() / dstSampleRate.toDouble()
    for (i in 0 until outCount) {
        val sample = if (srcSampleRate == dstSampleRate) {
            samples[i]
        } else {
            val pos = i * ratio
            val idx = pos.toInt().coerceIn(0, samples.lastIndex)
            val next = (idx + 1).coerceAtMost(samples.lastIndex)
            val frac = (pos - idx).toFloat()
            samples[idx] + (samples[next] - samples[idx]) * frac
        }
        val s16 = (sample.coerceIn(-1f, 1f) * 32767f).roundToInt().coerceIn(-32768, 32767)
        out[i * 2] = (s16 and 0xFF).toByte()
        out[i * 2 + 1] = ((s16 shr 8) and 0xFF).toByte()
    }
    return out
}

/**
 * Computes a perceptually scaled RMS amplitude in [0f, 1f] for a slice of
 * 16-bit signed little-endian PCM bytes so the F2 orb ring and 83-bar waveform
 * react directly to real speech playback levels.
 */
internal fun computePcm16Rms(pcm: ByteArray, offset: Int = 0, length: Int = pcm.size - offset): Float {
    val safeOffset = offset.coerceIn(0, pcm.size)
    val safeEnd = (safeOffset + length).coerceIn(safeOffset, pcm.size)
    val sampleCount = (safeEnd - safeOffset) / 2
    if (sampleCount <= 0) return 0f
    var sumSquares = 0.0
    var i = safeOffset
    while (i + 1 < safeEnd) {
        val lo = pcm[i].toInt() and 0xFF
        val hi = pcm[i + 1].toInt()
        val sample = (hi shl 8) or lo
        val norm = sample / 32768.0
        sumSquares += norm * norm
        i += 2
    }
    val rms = sqrt(sumSquares / sampleCount).toFloat()
    return sqrt((rms * 2.2f).coerceIn(0f, 1f))
}
