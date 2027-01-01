package com.demonad112.jarvis

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.AssetManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.KeywordSpotter
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineStream
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.abs

private const val TAG = "JarvisWakeWord"
internal const val WAKE_SAMPLE_RATE = 16_000
private const val MIC_RETRY_SECONDS = 3L

/** When the app may listen for "Hey JARVIS". Everything else that uses sound goes first. */
internal fun shouldListenForWakeWord(
    switchedOn: Boolean,
    micAllowed: Boolean,
    inFront: Boolean,
    onHud: Boolean,
    listening: Boolean,
    thinking: Boolean,
    speaking: Boolean
): Boolean = switchedOn && micAllowed && inFront && onHud && !listening && !thinking && !speaking

/** Brings quiet speech to the level the model knows. A phone at arm's length records very softly. */
internal class LevelBoost {
    private var peak = 0f

    /** Expects pieces of about 100 ms, and changes them in place. */
    fun apply(samples: FloatArray) {
        peak = maxOf(peak * 0.98f, samples.maxOfOrNull { abs(it) } ?: 0f)
        if (peak == 0f) return
        val gain = minOf(0.5f / peak, 30f)
        for (i in samples.indices) samples[i] *= gain
    }
}

/** Finds "Hey JARVIS" in sound. The phrase and its threshold are in assets/kws/keywords.txt. */
internal class WakeSpotter(assets: AssetManager) {
    private val spotter: KeywordSpotter
    private var stream: OnlineStream
    private var boost = LevelBoost()

    init {
        // The library ends the whole process when a model file is missing.
        val missing = FILES - assets.list("kws").orEmpty().toSet()
        check(missing.isEmpty()) { "Run scripts/fetch_sherpa_onnx.sh and build again. Missing: $missing" }
        spotter = KeywordSpotter(
            assetManager = assets,
            config = KeywordSpotterConfig(
                featConfig = FeatureConfig(sampleRate = WAKE_SAMPLE_RATE, featureDim = 80),
                modelConfig = OnlineModelConfig(
                    transducer = OnlineTransducerModelConfig(
                        encoder = "kws/$ENCODER",
                        decoder = "kws/$DECODER",
                        joiner = "kws/$JOINER"
                    ),
                    tokens = "kws/$TOKENS",
                    numThreads = 1,
                    provider = "cpu"
                ),
                keywordsFile = "kws/$KEYWORDS",
                numTrailingBlanks = 1 // as in the test that chose the threshold; the default is 2
            )
        )
        stream = spotter.createStream()
    }

    /** Forgets the sound so far. */
    fun restart() {
        stream.release()
        stream = spotter.createStream()
        boost = LevelBoost()
    }

    /** Takes the next piece of sound, about 100 ms, and returns whether the phrase just ended. */
    fun heard(samples: FloatArray, sampleRate: Int = WAKE_SAMPLE_RATE): Boolean {
        boost.apply(samples)
        stream.acceptWaveform(samples, sampleRate)
        var found = false
        while (spotter.isReady(stream)) {
            spotter.decode(stream)
            if (spotter.getResult(stream).keyword.isNotEmpty()) {
                found = true
                spotter.reset(stream)
            }
        }
        return found
    }

    fun release() {
        stream.release()
        spotter.release()
    }

    private companion object {
        const val ENCODER = "encoder.int8.onnx"
        const val DECODER = "decoder.onnx"
        const val JOINER = "joiner.int8.onnx"
        const val TOKENS = "tokens.txt"
        const val KEYWORDS = "keywords.txt"
        val FILES = setOf(ENCODER, DECODER, JOINER, TOKENS, KEYWORDS)
    }
}

/**
 * Listens on the microphone for "Hey JARVIS". The sound stays in memory and is never saved or sent.
 * Call [start], [stop] and [close] on the main thread; the callbacks come there too.
 */
internal class WakeWord(
    context: Context,
    private val onHeard: () -> Unit,
    private val onUnavailable: (String) -> Unit
) {
    private val assets = context.applicationContext.assets
    private val main = Handler(Looper.getMainLooper())
    // One thread, so a new round waits until the last one has let go of the model.
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "jarvis-wake-word").apply { isDaemon = true } }
    private var spotter: WakeSpotter? = null // only used on the worker
    private var round: Round? = null
    private var broken = false

    fun start() {
        if (round != null || broken || worker.isShutdown) return
        round = Round().also(worker::execute)
    }

    /** The microphone is free for speech recognition when this returns. */
    fun stop() {
        round?.end()
        round = null
    }

    fun close() {
        stop()
        if (worker.isShutdown) return
        worker.execute {
            spotter?.release()
            spotter = null
        }
        worker.shutdown()
    }

    /** From one [start] to its [stop], or until the phrase is heard. */
    private inner class Round : Runnable {
        private val ended = CountDownLatch(1)
        private val micLock = Any()
        private var mic: AudioRecord? = null

        fun end() {
            ended.countDown()
            releaseMic()
        }

        private fun releaseMic() = synchronized(micLock) {
            mic?.release() // Also stops it, which ends a waiting read.
            mic = null
        }

        override fun run() {
            try {
                if (ended.count == 0L) return
                val ears = spotter ?: WakeSpotter(assets).also { spotter = it }
                while (ended.count > 0L) {
                    val heard = try {
                        listen(ears)
                    } finally {
                        releaseMic()
                    }
                    if (heard) {
                        report(onHeard)
                        return
                    }
                    // Another app has the microphone: try again quietly.
                    ended.await(MIC_RETRY_SECONDS, TimeUnit.SECONDS)
                }
            } catch (e: LinkageError) {
                fail(e)
            } catch (e: Exception) {
                fail(e)
            }
        }

        private fun fail(e: Throwable) {
            Log.e(TAG, "Listening for the phrase failed", e)
            report {
                broken = true
                onUnavailable("\"Hey JARVIS\" cannot run on this phone. Use the microphone button.")
            }
        }

        private fun report(callback: () -> Unit) {
            main.post {
                if (round === this) {
                    round = null
                    callback()
                }
            }
        }

        /** Returns true when the phrase was heard, false when the microphone is unavailable or was taken. */
        private fun listen(ears: WakeSpotter): Boolean {
            val record = synchronized(micLock) {
                if (ended.count == 0L) return false
                openMic()?.also { mic = it }
            } ?: return false
            ears.restart()
            val piece = ShortArray(WAKE_SAMPLE_RATE / 10)
            while (ended.count > 0L) {
                val count = record.read(piece, 0, piece.size)
                if (count <= 0) return false
                if (ears.heard(FloatArray(count) { piece[it] / 32768f }) && ended.count > 0L) return true
            }
            return false
        }

        @SuppressLint("MissingPermission") // start() is only called with the microphone allowed.
        private fun openMic(): AudioRecord? {
            var record: AudioRecord? = null
            try {
                val minimum = AudioRecord.getMinBufferSize(
                    WAKE_SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
                )
                record = AudioRecord(
                    MediaRecorder.AudioSource.VOICE_RECOGNITION,
                    WAKE_SAMPLE_RATE,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    maxOf(minimum, WAKE_SAMPLE_RATE * 2) // one second
                )
                record.startRecording()
                if (record.recordingState == AudioRecord.RECORDSTATE_RECORDING) {
                    Log.i(TAG, "Listening")
                    return record
                }
            } catch (e: RuntimeException) {
                Log.i(TAG, "The microphone is not available now: ${e.message}")
            }
            record?.release()
            return null
        }
    }
}
