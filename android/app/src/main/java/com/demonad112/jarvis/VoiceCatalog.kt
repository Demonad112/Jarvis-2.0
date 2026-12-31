package com.demonad112.jarvis

import kotlin.math.sqrt

internal const val DEFAULT_GEMINI_VOICE = "Charon"
internal const val DEFAULT_TTS_MODEL = "gemini-3.8-flash-lite-tts"
internal const val PCM_SAMPLE_RATE = 24_000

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
    Offline("offline", "Offline");

    companion object {
        fun fromId(id: String?): VoiceEngineMode = entries.firstOrNull { it.id == id } ?: Auto
    }
}

internal enum class VoicePreset(
    val id: String,
    val label: String,
    val geminiVoice: String,
    val localeTag: String
) {
    ClassicJarvis("classic_jarvis", "Classic JARVIS", "Charon", "en-GB"),
    DeepAnalytical("deep_analytical", "Deep Analytical", "Orus", "en-GB"),
    CrispExecutive("crisp_executive", "Crisp Executive", "Kore", "en-GB"),
    WarmConversational("warm_conversational", "Warm Conversational", "Sulafat", "en-GB"),
    FastTactical("fast_tactical", "Fast Tactical", "Iapetus", "en-US");

    companion object {
        fun fromId(id: String?): VoicePreset = entries.firstOrNull { it.id == id } ?: ClassicJarvis
    }
}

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
