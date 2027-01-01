package com.demonad112.jarvis

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue

private val END = ByteArray(0)

internal enum class Capture { OFF, STARTING, LISTENING, PROCESSING }

internal class VoiceSession(context: Context, private val onError: (String) -> Unit) {
    private val app = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    private var engine: TextToSpeech? = null
    private var offlineVoices: List<Voice> = emptyList()
    private var recognizer: SpeechRecognizer? = null
    private var utterance by mutableStateOf<String?>(null)
    private var captureTimeout: Runnable? = null
    private var playbackTimeout: Runnable? = null
    private var playback: PcmPlayback? = null

    var capture by mutableStateOf(Capture.OFF)
        private set
    var amplitude by mutableFloatStateOf(0f)
        private set
    var speaking by mutableStateOf(false)
        private set
    var canSpeak by mutableStateOf(false)
        private set
    val playbackPending get() = utterance != null
    var offlineRecognition by mutableStateOf(false)
        private set
    var systemRecognition by mutableStateOf(false)
        private set

    fun refreshRecognition() {
        offlineRecognition = SpeechRecognizer.isOnDeviceRecognitionAvailable(app)
        systemRecognition = SpeechRecognizer.isRecognitionAvailable(app)
    }

    init {
        engine = TextToSpeech(app) { status ->
            main.post {
                val tts = engine ?: return@post
                if (status != TextToSpeech.SUCCESS) return@post
                offlineVoices = tts.voices.orEmpty()
                    .filter {
                        !it.isNetworkConnectionRequired &&
                            TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty()
                    }
                    .sortedByDescending { it.quality }
                val preferred = selectOfflineVoice(null)
                canSpeak = preferred != null && tts.setVoice(preferred) == TextToSpeech.SUCCESS &&
                    tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(id: String) = update(id) {
                            clearPlaybackTimeout()
                            speaking = true
                        }
                        override fun onDone(id: String) = update(id, ::finishPlayback)
                        override fun onStop(id: String, interrupted: Boolean) = update(id, ::finishPlayback)
                        @Suppress("OVERRIDE_DEPRECATION")
                        override fun onError(id: String) = update(id, ::playbackFailed)
                        override fun onError(id: String, errorCode: Int) = update(id, ::playbackFailed)
                    }) == TextToSpeech.SUCCESS
            }
        }
    }

    private fun selectOfflineVoice(preferredLocaleTag: String?): Voice? {
        if (offlineVoices.isEmpty()) return null
        if (!preferredLocaleTag.isNullOrBlank()) {
            val target = Locale.forLanguageTag(preferredLocaleTag)
            val exact = offlineVoices.firstOrNull {
                it.locale.language.equals(target.language, ignoreCase = true) &&
                    it.locale.country.equals(target.country, ignoreCase = true)
            }
            if (exact != null) return exact
            val langOnly = offlineVoices.firstOrNull {
                it.locale.language.equals(target.language, ignoreCase = true)
            }
            if (langOnly != null) return langOnly
        }
        val deviceLang = app.resources.configuration.locales[0].language
        return offlineVoices.firstOrNull { it.locale.language == deviceLang } ?: offlineVoices.firstOrNull()
    }

    private fun update(id: String, action: () -> Unit) {
        main.post { if (utterance == id) action() }
    }

    fun markSynthesisStarting(): String {
        cancelCapture()
        stopPlayback()
        val id = UUID.randomUUID().toString()
        utterance = id
        return id
    }

    fun isPlaybackTokenActive(id: String): Boolean = utterance == id

    fun speakPcm(pcm24kMono: ByteArray, token: String? = null) {
        if (pcm24kMono.isEmpty()) {
            playbackFailed()
            return
        }
        startPcm(token).finish(pcm24kMono)
    }

    /**
     * Plays speech while it is still being made. [generate] runs on its own thread and passes each
     * piece to emit, which returns false once playback was stopped. [onFailed] gets a short reason and
     * whether anything was heard; the token is still active then, so another voice can take over.
     */
    fun speakPieces(
        token: String,
        generate: (emit: (ByteArray) -> Boolean) -> Unit,
        onFailed: (reason: String, heard: Boolean) -> Unit
    ) {
        val current = startPcm(token)
        Thread({
            try {
                if (!current.stopped) generate(current::add)
                current.finish()
            } catch (e: Exception) {
                val heard = current.fail()
                val reason = (e as? ProviderError)?.message ?: "The offline voice failed."
                main.post { if (!current.stopped && utterance == current.id) onFailed(reason, heard) }
            }
        }, "jarvis-voice-maker").apply { isDaemon = true }.start()
    }

    private fun startPcm(token: String?): PcmPlayback {
        val id = if (token != null && utterance == token) {
            token
        } else {
            cancelCapture()
            stopPlayback()
            UUID.randomUUID().toString().also { utterance = it }
        }
        return PcmPlayback(id).also {
            playback = it
            it.start()
        }
    }

    /** One reply on one AudioTrack. Its own stop flag keeps an old reply from continuing in a new one. */
    private inner class PcmPlayback(val id: String) {
        private val pieces = LinkedBlockingQueue<ByteArray>()
        @Volatile var stopped = false
            private set
        @Volatile private var failed = false
        @Volatile private var track: AudioTrack? = null

        fun start() {
            Thread(::play, "jarvis-pcm-tts").apply { isDaemon = true }.start()
        }

        fun add(pcm: ByteArray): Boolean {
            if (pcm.isNotEmpty() && !stopped) pieces.put(pcm)
            return !stopped
        }

        fun finish(last: ByteArray = END) {
            add(last)
            pieces.put(END)
        }

        /** Ends this playback without reporting it as finished. Returns whether anything was heard. */
        fun fail(): Boolean {
            failed = true
            pieces.put(END)
            return track != null
        }

        fun stop() {
            stopped = true
            runCatching {
                track?.pause()
                track?.flush()
            }
            pieces.clear()
            pieces.put(END)
        }

        private fun play() {
            try {
                var piece = pieces.take()
                if (piece !== END && !stopped) {
                    val built = newTrack()
                    track = built
                    built.play()
                    update(id) {
                        if (!stopped) {
                            clearPlaybackTimeout()
                            speaking = true
                        }
                    }
                    var frames = 0
                    while (piece !== END && !stopped) {
                        frames += write(built, piece)
                        piece = pieces.take()
                    }
                    if (!stopped) drain(built, frames)
                }
                if (!stopped && !failed) update(id, ::finishPlayback)
            } catch (_: Exception) {
                if (!stopped && !failed) update(id, ::playbackFailed)
                stopped = true
            } finally {
                runCatching { track?.release() }
            }
        }

        private fun newTrack(): AudioTrack {
            val minBuf = AudioTrack.getMinBufferSize(
                PCM_SAMPLE_RATE,
                AudioFormat.CHANNEL_OUT_MONO,
                AudioFormat.ENCODING_PCM_16BIT
            ).coerceAtLeast(1920)
            return AudioTrack.Builder()
                .setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANT)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build()
                )
                .setAudioFormat(
                    AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(PCM_SAMPLE_RATE)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .build()
                )
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setBufferSizeInBytes(minBuf * 3)
                .build()
        }

        private var smoothed = 0f

        /** Writes one piece in 20 ms chunks (960 bytes), sets the level for the orb and returns the frames. */
        private fun write(track: AudioTrack, pcm: ByteArray): Int {
            var offset = 0
            while (offset < pcm.size && !stopped) {
                val written = track.write(pcm, offset, minOf(960, pcm.size - offset))
                if (written <= 0) {
                    if (stopped) break
                    throw IllegalStateException("AudioTrack write returned $written")
                }
                val rms = computePcm16Rms(pcm, offset, written)
                smoothed = if (rms > smoothed) smoothed * 0.35f + rms * 0.65f
                else smoothed * 0.72f + rms * 0.28f
                val level = smoothed
                main.post { if (utterance == id && speaking && !stopped) amplitude = level }
                offset += written
            }
            return offset / 2
        }

        /** Lets the sound still in the buffer play out, since release() would cut off the last word. */
        private fun drain(track: AudioTrack, frames: Int) {
            // Read first: the position is 0 once the track is stopped.
            val left = (frames - track.playbackHeadPosition).coerceAtLeast(0)
            track.stop()
            val end = SystemClock.elapsedRealtime() + left * 1000L / PCM_SAMPLE_RATE + 60
            while (!stopped && SystemClock.elapsedRealtime() < end) Thread.sleep(20)
        }
    }

    fun speak(text: String, preferredLocaleTag: String? = null, token: String? = null) {
        val tts = engine
        if (!canSpeak || tts == null) {
            if (token != null && utterance == token) finishPlayback()
            onError("Install an offline Android speech voice for this language to play replies.")
            return
        }
        val id = if (token != null && utterance == token) {
            token
        } else {
            cancelCapture()
            stopPlayback()
            UUID.randomUUID().toString().also { utterance = it }
        }
        selectOfflineVoice(preferredLocaleTag)?.let { tts.setVoice(it) }
        if (tts.speak(text.take(TextToSpeech.getMaxSpeechInputLength()), TextToSpeech.QUEUE_FLUSH, null, id)
            != TextToSpeech.SUCCESS) {
            playbackFailed()
            return
        }
        val timeout = Runnable {
            if (utterance == id && !speaking) {
                tts.stop()
                playbackFailed()
            }
        }
        playbackTimeout = timeout
        main.postDelayed(timeout, 12_000)
    }

    private fun playbackFailed() {
        finishPlayback()
        onError("Android could not play this reply. You can read it in Chat.")
    }

    private fun clearPlaybackTimeout() {
        playbackTimeout?.let(main::removeCallbacks)
        playbackTimeout = null
    }

    private fun finishPlayback() {
        clearPlaybackTimeout()
        utterance = null
        speaking = false
        if (capture != Capture.LISTENING) amplitude = 0f
    }

    fun stopPlayback() {
        playback?.stop()
        playback = null
        finishPlayback()
        engine?.stop()
    }

    /** With [silenceMs], the capture ends without a message when nobody starts speaking in that time. */
    fun startCapture(allowSystem: Boolean, silenceMs: Long? = null, onTranscript: (String, InputSource) -> Unit) {
        if (recognizer != null) return
        try {
            refreshRecognition()
            val local = offlineRecognition
            if (!local && (!allowSystem || !systemRecognition)) {
                onError(if (systemRecognition) {
                    "Offline recognition is unavailable. Enable system recognition in Settings or type in Chat."
                } else {
                    "Android speech recognition is unavailable. You can type in Chat."
                })
                return
            }
            stopPlayback()
            val speech = if (local) SpeechRecognizer.createOnDeviceSpeechRecognizer(app)
                else SpeechRecognizer.createSpeechRecognizer(app)
            recognizer = speech
            val silent = Runnable { if (recognizer === speech) cancelCapture() }
            speech.setRecognitionListener(object : RecognitionListener {
                private fun active() = recognizer === speech
                private fun micOn() {
                    if (active() && capture == Capture.STARTING) {
                        capture = Capture.LISTENING
                        if (silenceMs != null) main.postDelayed(silent, silenceMs)
                    }
                }

                override fun onReadyForSpeech(params: Bundle?) = micOn()
                override fun onBeginningOfSpeech() {
                    micOn()
                    main.removeCallbacks(silent)
                }
                override fun onRmsChanged(rmsdB: Float) {
                    if (active() && capture == Capture.LISTENING && rmsdB.isFinite()) {
                        val level = ((rmsdB - 1f) / 9f).coerceIn(0f, 1f)
                        amplitude = amplitude * .52f + level * .48f
                    }
                }
                override fun onEndOfSpeech() {
                    if (!active()) return
                    main.removeCallbacks(silent)
                    capture = Capture.PROCESSING
                    amplitude = 0f
                }
                override fun onError(error: Int) {
                    if (!active()) return
                    cancelCapture()
                    if (silenceMs != null && isSilence(error)) return
                    this@VoiceSession.onError(when (error) {
                        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Allow microphone access to use voice."
                        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
                            "Speech recognition could not reach its service. Try again or type in Chat."
                        SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT ->
                            "No speech was recognized. Try again or type in Chat."
                        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE ->
                            "Android speech recognition is unavailable for this language."
                        else -> "Android could not transcribe this recording. Try again or type in Chat."
                    })
                }
                override fun onResults(results: Bundle?) {
                    if (!active()) return
                    val transcript = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        ?.firstOrNull { it.isNotBlank() }
                    cancelCapture()
                    if (transcript != null) onTranscript(transcript, InputSource.Voice)
                    else if (silenceMs == null) onError("No speech was recognized. Try again or type in Chat.")
                }
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onPartialResults(partialResults: Bundle?) = Unit
                override fun onEvent(eventType: Int, params: Bundle?) = Unit
            })
            capture = Capture.STARTING
            val timeout = Runnable {
                if (recognizer === speech) {
                    cancelCapture()
                    if (silenceMs == null) onError("Speech recognition timed out. Try again or type in Chat.")
                }
            }
            captureTimeout = timeout
            main.postDelayed(timeout, 30_000)
            speech.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM))
        } catch (_: RuntimeException) {
            cancelCapture()
            onError("Android speech recognition is unavailable. You can type in Chat.")
        }
    }

    fun cancelCapture() {
        val speech = recognizer
        recognizer = null
        captureTimeout?.let(main::removeCallbacks)
        captureTimeout = null
        capture = Capture.OFF
        amplitude = 0f
        speech?.destroy()
    }

    fun close() {
        cancelCapture()
        stopPlayback()
        engine?.shutdown()
        engine = null
    }
}
