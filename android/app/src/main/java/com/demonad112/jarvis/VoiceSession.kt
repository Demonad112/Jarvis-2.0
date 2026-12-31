package com.demonad112.jarvis

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.UUID

internal enum class Capture { OFF, STARTING, LISTENING, PROCESSING }

internal class VoiceSession(context: Context, private val onError: (String) -> Unit) {
    private val app = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    private var engine: TextToSpeech? = null
    private var recognizer: SpeechRecognizer? = null
    private var utterance by mutableStateOf<String?>(null)
    private var captureTimeout: Runnable? = null
    private var playbackTimeout: Runnable? = null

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
                val voice = tts.voices?.firstOrNull {
                    !it.isNetworkConnectionRequired && it.locale.language == app.resources.configuration.locales[0].language
                }
                canSpeak = voice != null && tts.setVoice(voice) == TextToSpeech.SUCCESS &&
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

    private fun update(id: String, action: () -> Unit) {
        main.post { if (utterance == id) action() }
    }

    fun speak(text: String) {
        val tts = engine
        if (!canSpeak || tts == null) {
            onError("Install an offline Android speech voice for this language to play replies.")
            return
        }
        cancelCapture()
        stopPlayback()
        val id = UUID.randomUUID().toString()
        utterance = id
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
    }

    fun stopPlayback() {
        finishPlayback()
        engine?.stop()
    }

    fun startCapture(allowSystem: Boolean, onTranscript: (String) -> Unit) {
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
            speech.setRecognitionListener(object : RecognitionListener {
                private fun active() = recognizer === speech
                private fun micOn() {
                    if (active() && capture == Capture.STARTING) capture = Capture.LISTENING
                }

                override fun onReadyForSpeech(params: Bundle?) = micOn()
                override fun onBeginningOfSpeech() = micOn()
                override fun onRmsChanged(rmsdB: Float) {
                    if (active() && capture == Capture.LISTENING && rmsdB.isFinite()) {
                        val level = ((rmsdB - 1f) / 9f).coerceIn(0f, 1f)
                        amplitude = amplitude * .52f + level * .48f
                    }
                }
                override fun onEndOfSpeech() {
                    if (!active()) return
                    capture = Capture.PROCESSING
                    amplitude = 0f
                }
                override fun onError(error: Int) {
                    if (!active()) return
                    cancelCapture()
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
                    if (transcript == null) onError("No speech was recognized. Try again or type in Chat.")
                    else onTranscript(transcript)
                }
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onPartialResults(partialResults: Bundle?) = Unit
                override fun onEvent(eventType: Int, params: Bundle?) = Unit
            })
            capture = Capture.STARTING
            val timeout = Runnable {
                if (recognizer === speech) {
                    cancelCapture()
                    onError("Speech recognition timed out. Try again or type in Chat.")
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
