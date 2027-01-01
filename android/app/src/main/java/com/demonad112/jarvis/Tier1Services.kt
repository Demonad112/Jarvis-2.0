package com.demonad112.jarvis

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.provider.MediaStore
import android.provider.Settings
import android.view.KeyEvent
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import org.json.JSONObject
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.abs
import kotlin.math.roundToInt

internal class WeatherClient(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .callTimeout(20, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)
        .build()
) {
    suspend fun forecast(location: String): String = today(location).report()

    suspend fun today(location: String): DayWeather {
        val query = location.trim()
        if (query.isEmpty()) throw ProviderError("Provide a city or place name for weather.")

        val geoUrl = HttpUrl.Builder()
            .scheme("https")
            .host("geocoding-api.open-meteo.com")
            .addPathSegments("v1/search")
            .addQueryParameter("name", query)
            .addQueryParameter("count", "1")
            .addQueryParameter("language", "en")
            .addQueryParameter("format", "json")
            .build()
        val geoJson = getJson(geoUrl)
        val place = geoJson.optJSONArray("results")?.optJSONObject(0)
            ?: throw ProviderError("No location found matching \"$query\".")

        val name = place.optString("name", query)
        val admin = place.optString("admin1").takeIf(String::isNotBlank)
        val country = place.optString("country").takeIf(String::isNotBlank)
        val displayPlace = listOfNotNull(name, admin, country).distinct().joinToString(", ")
        val lat = place.optDouble("latitude", Double.NaN)
        val lon = place.optDouble("longitude", Double.NaN)
        if (!lat.isFinite() || !lon.isFinite()) throw ProviderError("Location coordinates were unavailable for \"$query\".")

        val forecastUrl = HttpUrl.Builder()
            .scheme("https")
            .host("api.open-meteo.com")
            .addPathSegments("v1/forecast")
            .addQueryParameter("latitude", String.format(Locale.US, "%.4f", lat))
            .addQueryParameter("longitude", String.format(Locale.US, "%.4f", lon))
            .addQueryParameter(
                "current",
                "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code"
            )
            .addQueryParameter(
                "daily",
                "temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            )
            .addQueryParameter("forecast_days", "1")
            .addQueryParameter("timezone", "auto")
            .build()

        val weather = getJson(forecastUrl)
        val current = weather.optJSONObject("current")
            ?: throw ProviderError("Weather forecast data was unavailable for $displayPlace.")
        val daily = weather.optJSONObject("daily")
        fun degrees(value: Double?) = value?.takeIf(Double::isFinite)?.roundToInt()
        fun today(name: String) = degrees(daily?.optJSONArray(name)?.optDouble(0, Double.NaN))
        return DayWeather(
            place = displayPlace,
            city = name,
            code = current.optInt("weather_code", -1),
            temperature = degrees(current.optDouble("temperature_2m", Double.NaN)),
            feelsLike = degrees(current.optDouble("apparent_temperature", Double.NaN)),
            high = today("temperature_2m_max"),
            low = today("temperature_2m_min"),
            humidity = current.optInt("relative_humidity_2m", -1).takeIf { it >= 0 },
            wind = degrees(current.optDouble("wind_speed_10m", Double.NaN)),
            rainChance = daily?.optJSONArray("precipitation_probability_max")?.optInt(0, -1)?.takeIf { it >= 0 }
        )
    }

    private suspend fun getJson(url: HttpUrl): JSONObject {
        val request = Request.Builder().url(url).get().build()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(ProviderError("Weather service is unreachable."))
                }
                override fun onResponse(call: Call, response: Response) {
                    val parsed = runCatching {
                        response.use {
                            if (!it.isSuccessful) throw ProviderError("Weather service returned HTTP ${it.code}.")
                            JSONObject(it.body?.string().orEmpty())
                        }
                    }
                    parsed.fold(continuation::resume) {
                        continuation.resumeWithException(
                            it as? ProviderError ?: ProviderError("Weather response could not be parsed.")
                        )
                    }
                }
            })
        }
    }
}

/** Temperatures in °C, wind in km/h, chances in percent; null when the service did not say. */
internal data class DayWeather(
    val place: String,
    val city: String,
    val code: Int,
    val temperature: Int? = null,
    val feelsLike: Int? = null,
    val high: Int? = null,
    val low: Int? = null,
    val humidity: Int? = null,
    val wind: Int? = null,
    val rainChance: Int? = null
) {
    /** Null for a code without a name. */
    val condition: String? get() = wmoWeatherDescription(code).takeUnless { it.startsWith("Weather code") }

    fun report(): String = listOfNotNull(
        "$place: ${wmoWeatherDescription(code)}",
        temperature?.let { "$it°C" + feelsLike?.let { feels -> " (feels like $feels°C)" }.orEmpty() },
        if (high != null && low != null) "High $high°C / Low $low°C" else null,
        humidity?.let { "Humidity $it%" },
        wind?.let { "Wind $it km/h" },
        rainChance?.let { "Precip chance $it%" }
    ).joinToString(". ") + "."
}

internal fun wmoWeatherDescription(code: Int): String = when (code) {
    0 -> "Clear sky"
    1 -> "Mainly clear"
    2 -> "Partly cloudy"
    3 -> "Overcast"
    45, 48 -> "Fog"
    51, 53, 55 -> "Drizzle"
    56, 57 -> "Freezing drizzle"
    61, 63, 65 -> "Rain"
    66, 67 -> "Freezing rain"
    71, 73, 75 -> "Snowfall"
    77 -> "Snow grains"
    80, 81, 82 -> "Rain showers"
    85, 86 -> "Snow showers"
    95 -> "Thunderstorm"
    96, 99 -> "Thunderstorm with hail"
    else -> "Weather code $code"
}

internal fun parseCountdownEpochMs(dateIso: String, zone: ZoneId = ZoneId.systemDefault()): Long? {
    val clean = dateIso.trim()
    if (clean.isEmpty()) return null
    runCatching { return Instant.parse(clean).toEpochMilli() }
    runCatching {
        return LocalDateTime.parse(clean, DateTimeFormatter.ISO_LOCAL_DATE_TIME)
            .atZone(zone).toInstant().toEpochMilli()
    }
    runCatching {
        return LocalDate.parse(clean, DateTimeFormatter.ISO_LOCAL_DATE)
            .atStartOfDay(zone).toInstant().toEpochMilli()
    }
    return null
}

internal fun formatCountdownRemaining(
    targetEpochMs: Long,
    nowEpochMs: Long = System.currentTimeMillis()
): String {
    val diffMs = targetEpochMs - nowEpochMs
    val absHours = abs(diffMs) / 3_600_000L
    val days = absHours / 24L
    val hours = absHours % 24L
    val span = when {
        days > 0L && hours > 0L -> "${days}d ${hours}h"
        days > 0L -> "${days}d"
        hours > 0L -> "${hours}h"
        else -> {
            val mins = (abs(diffMs) / 60_000L).coerceAtLeast(1L)
            "${mins}m"
        }
    }
    return if (diffMs >= 0L) "in $span" else "$span ago"
}

internal fun networkSummary(context: Context): String {
    val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
        ?: return "Network unavailable"
    val network = cm.activeNetwork ?: return "Offline"
    val caps = cm.getNetworkCapabilities(network) ?: return "Offline"
    val transport = when {
        caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Wi-Fi"
        caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Cellular"
        caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "Ethernet"
        caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> "VPN"
        else -> "Connected"
    }
    val validated = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
    return if (validated) "$transport (online)" else "$transport (no internet)"
}

internal fun formatDeviceTelemetryReport(context: Context): String {
    val telemetry = readDeviceTelemetry(context, batteryStatus(context))
    val batteryText = telemetry.battery.percent?.let {
        "Battery $it% (${telemetry.battery.condition.lowercase()})"
    } ?: "Battery unavailable"
    val netText = "Network: ${networkSummary(context)}"
    val storageFree = (telemetry.storageTotalGb - telemetry.storageUsedGb).coerceAtLeast(0f)
    val storageText = String.format(
        Locale.US,
        "Storage: %.1f GB free of %.1f GB (%d%% used)",
        storageFree,
        telemetry.storageTotalGb,
        telemetry.storagePercent
    )
    val ramText = String.format(
        Locale.US,
        "RAM: %.1f / %.1f GB (%d%%)",
        telemetry.ramUsedGb,
        telemetry.ramTotalGb,
        telemetry.ramPercent
    )
    return "$batteryText. $netText. $storageText. $ramText."
}

internal fun executeDeviceControl(
    context: Context,
    action: Action.DeviceControl,
    launch: (Intent) -> Boolean
): String {
    return when (action.target) {
        DeviceControlTarget.Flashlight -> {
            val cm = context.getSystemService(Context.CAMERA_SERVICE) as? CameraManager
                ?: return "Camera service is unavailable."
            val cameraId = runCatching {
                cm.cameraIdList.firstOrNull { id ->
                    val chars = cm.getCameraCharacteristics(id)
                    chars.get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true &&
                        chars.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
                } ?: cm.cameraIdList.firstOrNull { id ->
                    cm.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
                }
            }.getOrNull() ?: return "No flashlight hardware found on this device."
            val turnOn = action.value.equals("on", ignoreCase = true)
            runCatching {
                cm.setTorchMode(cameraId, turnOn)
                if (turnOn) "Flashlight turned on." else "Flashlight turned off."
            }.getOrElse { "Could not toggle flashlight on this device." }
        }

        DeviceControlTarget.Volume -> {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
                ?: return "Audio service is unavailable."
            val stream = AudioManager.STREAM_MUSIC
            val max = am.getStreamMaxVolume(stream).coerceAtLeast(1)
            val pct = action.value.toIntOrNull()
            when {
                pct != null -> {
                    val targetIdx = ((pct.coerceIn(0, 100) / 100f) * max).roundToInt().coerceIn(0, max)
                    am.setStreamVolume(stream, targetIdx, AudioManager.FLAG_SHOW_UI)
                    "Media volume set to ${pct.coerceIn(0, 100)}%."
                }
                action.value.equals("up", ignoreCase = true) -> {
                    am.adjustStreamVolume(stream, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
                    "Media volume increased."
                }
                action.value.equals("down", ignoreCase = true) -> {
                    am.adjustStreamVolume(stream, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
                    "Media volume decreased."
                }
                action.value.equals("mute", ignoreCase = true) -> {
                    am.adjustStreamVolume(stream, AudioManager.ADJUST_MUTE, AudioManager.FLAG_SHOW_UI)
                    "Media volume muted."
                }
                else -> {
                    am.adjustStreamVolume(stream, AudioManager.ADJUST_UNMUTE, AudioManager.FLAG_SHOW_UI)
                    "Media volume unmuted."
                }
            }
        }

        DeviceControlTarget.Dnd -> {
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
                ?: return "Notification service is unavailable."
            if (!nm.isNotificationPolicyAccessGranted) {
                val opened = launch(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
                return if (opened) {
                    "Opened Do Not Disturb access settings. Grant access to let JARVIS toggle DND."
                } else {
                    "Do Not Disturb access is not granted."
                }
            }
            val enable = action.value.equals("on", ignoreCase = true)
            val filter = if (enable) NotificationManager.INTERRUPTION_FILTER_PRIORITY
            else NotificationManager.INTERRUPTION_FILTER_ALL
            nm.setInterruptionFilter(filter)
            if (enable) "Do Not Disturb turned on." else "Do Not Disturb turned off."
        }

        DeviceControlTarget.Brightness -> {
            val pct = when (action.value) {
                "up" -> brightnessPercent(context)?.plus(20)
                "down" -> brightnessPercent(context)?.minus(20)
                else -> action.value.toIntOrNull()
            }?.coerceIn(5, 100)
            if (pct != null && Settings.System.canWrite(context)) {
                val level = ((pct / 100f) * 255f).roundToInt().coerceIn(1, 255)
                runCatching {
                    Settings.System.putInt(
                        context.contentResolver,
                        Settings.System.SCREEN_BRIGHTNESS_MODE,
                        Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL
                    )
                    Settings.System.putInt(
                        context.contentResolver,
                        Settings.System.SCREEN_BRIGHTNESS,
                        level
                    )
                    "Screen brightness set to $pct%."
                }.getOrElse {
                    launch(Intent(Settings.ACTION_DISPLAY_SETTINGS))
                    "Opened Display settings to adjust brightness."
                }
            } else {
                val opened = launch(writeSettingsIntent(context))
                if (opened) "Allow JARVIS to modify system settings, then ask again."
                else "Brightness access is not granted."
            }
        }
    }
}

private fun brightnessPercent(context: Context): Int? = runCatching {
    (Settings.System.getInt(context.contentResolver, Settings.System.SCREEN_BRIGHTNESS) / 255f * 100).roundToInt()
}.getOrNull()

internal fun writeSettingsIntent(context: Context): Intent =
    Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.fromParts("package", context.packageName, null))

internal fun resolveAppLaunchIntent(context: Context, appName: String): Intent? {
    val clean = appName.trim()
    if (clean.isEmpty()) return null
    val pm = context.packageManager

    // 1. Direct package name match
    if (clean.contains('.')) {
        pm.getLaunchIntentForPackage(clean)?.let { return it }
    }

    // 2. Common alias lookup
    val lower = clean.lowercase(Locale.US)
    val knownPackages = mapOf(
        "youtube" to "com.google.android.youtube",
        "spotify" to "com.spotify.music",
        "whatsapp" to "com.whatsapp",
        "chrome" to "com.android.chrome",
        "gmail" to "com.google.android.gm",
        "maps" to "com.google.android.apps.maps",
        "google maps" to "com.google.android.apps.maps",
        "calendar" to "com.google.android.calendar",
        "clock" to "com.google.android.deskclock",
        "calculator" to "com.google.android.calculator"
    )
    knownPackages[lower]?.let { pkg ->
        pm.getLaunchIntentForPackage(pkg)?.let { return it }
    }

    // 3. Query visible launcher activities by app label
    val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
    val resolved = pm.queryIntentActivities(launcher, 0)
    val match = resolved.firstOrNull { info ->
        info.loadLabel(pm).toString().equals(clean, ignoreCase = true)
    } ?: resolved.firstOrNull { info ->
        info.loadLabel(pm).toString().contains(clean, ignoreCase = true)
    }
    return match?.activityInfo?.packageName?.let { pm.getLaunchIntentForPackage(it) }
}

internal fun executeMediaControl(
    context: Context,
    action: Action.MediaControl,
    launch: (Intent) -> Boolean
): String {
    when (action.command) {
        MediaCommand.Pause, MediaCommand.Next, MediaCommand.Previous -> {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
                ?: return "Audio service is unavailable."
            val keyCode = when (action.command) {
                MediaCommand.Pause -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
                MediaCommand.Next -> KeyEvent.KEYCODE_MEDIA_NEXT
                MediaCommand.Previous -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
                else -> return "Unsupported media command."
            }
            am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, keyCode))
            am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, keyCode))
            return when (action.command) {
                MediaCommand.Pause -> "Sent play/pause command to active media."
                MediaCommand.Next -> "Skipped to next media track."
                MediaCommand.Previous -> "Skipped to previous media track."
                else -> "Media command sent."
            }
        }
        MediaCommand.Search, MediaCommand.Play -> {
            val query = action.query.orEmpty().trim()
            val intent = when (action.service) {
                MediaService.YouTube -> {
                    val uri = if (query.isNotEmpty()) {
                        Uri.parse("https://www.youtube.com/results?search_query=" + Uri.encode(query))
                    } else {
                        Uri.parse("https://www.youtube.com")
                    }
                    Intent(Intent.ACTION_VIEW, uri).apply {
                        if (context.packageManager.getLaunchIntentForPackage("com.google.android.youtube") != null) {
                            setPackage("com.google.android.youtube")
                        }
                    }
                }
                MediaService.Spotify -> {
                    val uri = if (query.isNotEmpty()) {
                        Uri.parse("spotify:search:" + Uri.encode(query))
                    } else {
                        Uri.parse("spotify:home")
                    }
                    Intent(Intent.ACTION_VIEW, uri).apply {
                        setPackage("com.spotify.music")
                    }
                }
                MediaService.Media -> {
                    Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).apply {
                        putExtra(android.app.SearchManager.QUERY, query)
                    }
                }
            }
            val opened = launch(intent) || (action.service == MediaService.Spotify && query.isNotEmpty() &&
                launch(Intent(Intent.ACTION_VIEW, Uri.parse("https://open.spotify.com/search/" + Uri.encode(query)))))
            return if (opened) {
                if (query.isNotEmpty()) "Opened ${action.service.label} for \"$query\"."
                else "Opened ${action.service.label}."
            } else {
                "No media app handled the ${action.service.label} request."
            }
        }
    }
}
