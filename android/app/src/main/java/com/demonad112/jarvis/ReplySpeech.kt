package com.demonad112.jarvis

/** A reply as sound: complete, or made piece by piece while it plays. */
internal sealed interface Speech {
    class Complete(val pcm: ByteArray) : Speech
    class InPieces(val generate: (emit: (ByteArray) -> Boolean) -> Unit) : Speech
}

/** The voices besides Android's own. [gemini] and [elevenLabs] send the text out; null means it did not work. */
internal class VoiceSources(
    val gemini: suspend (reportErrors: Boolean) -> ByteArray?,
    val elevenLabs: suspend (reportErrors: Boolean) -> ByteArray?,
    val piper: () -> Speech.InPieces,
    val piperDownloaded: suspend () -> Boolean
)

/**
 * Null means that no voice of [sources] speaks; then Android's own may, see [usesAndroidVoice].
 * A [local] reply was made on the phone and is never sent out to be spoken, whichever [engine] is chosen.
 */
internal suspend fun makeSpeech(
    engine: VoiceEngineMode, local: Boolean, androidVoice: Boolean, sources: VoiceSources
): Speech? {
    if (local) {
        val androidChosen = engine == VoiceEngineMode.Offline && androidVoice
        return if (!androidChosen && sources.piperDownloaded()) sources.piper() else null
    }
    return when (engine) {
        VoiceEngineMode.Offline -> null
        VoiceEngineMode.SherpaOffline -> sources.piper()
        VoiceEngineMode.ElevenLabs -> sources.elevenLabs(true)?.let(Speech::Complete)
        VoiceEngineMode.Gemini -> sources.gemini(true)?.let(Speech::Complete)
        VoiceEngineMode.Auto -> (sources.gemini(false) ?: sources.elevenLabs(false))?.let(Speech::Complete)
            ?: if (sources.piperDownloaded()) sources.piper() else null
    }
}

/** Whether Android's own voice speaks when [makeSpeech] gave nothing, or when the Piper voice failed. */
internal fun usesAndroidVoice(engine: VoiceEngineMode, local: Boolean): Boolean =
    local || engine == VoiceEngineMode.Auto || engine == VoiceEngineMode.Offline
