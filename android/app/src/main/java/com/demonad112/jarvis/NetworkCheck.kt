package com.demonad112.jarvis

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.NetworkCapabilities
import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket

internal enum class LinkKind(val label: String) {
    WiFi("Wi-Fi"), Mobile("mobile data"), Wired("a wired network"), Other("a network")
}

internal data class NetworkDevice(val address: String, val name: String?, val router: Boolean = false)

/** [kind] is null without a connection. [devices] is null when this kind of network is not searched. */
internal data class NetworkReport(
    val kind: LinkKind?,
    val signalDbm: Int? = null,
    val vpn: Boolean = false,
    val routerMs: Int? = null,
    val internetMs: Int? = null,
    val devices: List<NetworkDevice>? = null
)

private const val SPOKEN_NAMES = 5

/** The answer in words, short enough to be read aloud. */
internal fun NetworkReport.summary(): String {
    if (kind == null) return "Your phone has no connection right now."
    val signal = signalDbm?.let {
        " with a ${when { it >= -55 -> "strong"; it >= -67 -> "good"; it >= -75 -> "fair"; else -> "weak" }} signal"
    }.orEmpty()
    val sentences = mutableListOf("You're on ${kind.label}$signal.")
    sentences += if (internetMs == null) "The internet doesn't answer."
    else "The internet answers in $internetMs milliseconds, which is " +
        "${when { internetMs < 60 -> "fast"; internetMs < 150 -> "fine"; else -> "slow" }}."
    if (devices != null) {
        sentences += if (routerMs == null) "The router didn't answer."
        else "The router answers in $routerMs milliseconds."
        val others = devices.filterNot(NetworkDevice::router)
        val named = others.mapNotNull(NetworkDevice::name)
        val spoken = named.take(SPOKEN_NAMES)
        val unnamed = others.size - named.size
        val parts = spoken + listOfNotNull(
            (named.size - spoken.size).takeIf { it > 0 }?.let { "$it more" },
            unnamed.takeIf { it > 0 }?.let { "$it without a name" }
        )
        sentences += when {
            others.isEmpty() -> "I found no other devices."
            named.isEmpty() -> "I found ${count(others.size)}, without ${if (others.size == 1) "a name" else "names"}."
            parts.size == 1 -> "I found ${count(others.size)}: ${parts[0]}."
            else -> "I found ${count(others.size)}: ${parts.dropLast(1).joinToString(", ")} and ${parts.last()}."
        }
    }
    if (vpn) sentences += "A VPN is on, so some devices may be hidden."
    return sentences.joinToString(" ")
}

private fun count(devices: Int) = if (devices == 1) "1 other device" else "$devices other devices"

/** What Gemini gets: the spoken answer, and the addresses for follow-up questions. */
internal fun NetworkReport.toResult(): JSONObject = resultOf(summary()).apply {
    devices?.let { found ->
        put("devices", JSONArray(found.map { "${it.address} ${if (it.router) "router" else it.name ?: "no name"}" }))
    }
}

/** The other addresses in the phone's own local network, never more than the 256 around it. */
internal fun localHosts(phone: ByteArray, prefix: Int): List<ByteArray> {
    if (phone.size != 4 || prefix > 30 || !InetAddress.getByAddress(phone).isSiteLocalAddress) return emptyList()
    val size = 1 shl (32 - maxOf(prefix, 24))
    val own = phone[3].toInt() and 0xFF
    val first = own - own % size
    return (first + 1 until first + size - 1).filter { it != own }
        .map { byteArrayOf(phone[0], phone[1], phone[2], it.toByte()) }
}

/** Device names come from other people's devices: keep a short, plain piece of them. */
internal fun cleanDeviceName(raw: String): String? = raw.substringBefore('.')
    .replace(Regex("[^\\p{L}\\p{N}' ]+"), " ").replace(Regex(" +"), " ").trim().take(32).trim()
    .takeIf { name -> name.any(Char::isLetter) }

/** A DNS question for the name that belongs to an IPv4 address. */
internal fun nameQuestion(id: Int, address: ByteArray): ByteArray = ByteArrayOutputStream().apply {
    fun short(value: Int) { write(value shr 8); write(value and 0xFF) }
    short(id)
    short(0x0100) // recursion desired
    short(1); short(0); short(0); short(0)
    (address.reversed().map { (it.toInt() and 0xFF).toString() } + listOf("in-addr", "arpa")).forEach {
        write(it.length)
        write(it.toByteArray(Charsets.US_ASCII))
    }
    write(0)
    short(12) // PTR
    short(1)
}.toByteArray()

/** The id and the name in an answer to [nameQuestion]; null if there is none or the packet is broken. */
internal fun nameAnswer(packet: ByteArray, length: Int): Pair<Int, String>? = try {
    fun byte(at: Int): Int = if (at in 0 until length) packet[at].toInt() and 0xFF else throw IndexOutOfBoundsException()
    fun short(at: Int) = (byte(at) shl 8) or byte(at + 1)
    fun skipName(start: Int): Int {
        var at = start
        while (true) {
            val size = byte(at)
            when {
                size == 0 -> return at + 1
                size >= 0xC0 -> return at + 2
                else -> at += size + 1
            }
        }
    }
    fun readName(start: Int): String {
        val labels = mutableListOf<String>()
        var at = start
        var jumps = 0
        while (byte(at) != 0) {
            val size = byte(at)
            if (size >= 0xC0) {
                if (++jumps > 10) throw IndexOutOfBoundsException()
                at = ((size and 0x3F) shl 8) or byte(at + 1)
            } else {
                byte(at + size)
                labels += String(packet, at + 1, size, Charsets.UTF_8)
                if (labels.size > 30) throw IndexOutOfBoundsException()
                at += size + 1
            }
        }
        return labels.joinToString(".")
    }

    var at = 12
    repeat(short(4)) { at = skipName(at) + 4 }
    var found: String? = null
    for (answer in 0 until short(6)) {
        at = skipName(at)
        if (short(at) == 12) {
            found = readName(at + 10)
            break
        }
        at += 10 + short(at + 8)
    }
    if (short(2) and 0x8000 == 0) null else found?.takeIf(String::isNotBlank)?.let { short(0) to it }
} catch (_: IndexOutOfBoundsException) {
    null
}

/**
 * Looks at the phone's own connection. It only reads: no device is changed and no traffic is captured.
 * From targetSdk 37, Android asks the person before an app may reach other devices on the local network.
 */
internal class NetworkMonitor(context: Context) {
    private val connectivity = context.getSystemService(ConnectivityManager::class.java)
    private val background = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val one = Mutex()

    var report by mutableStateOf<NetworkReport?>(null)
        private set
    var checking by mutableStateOf(false)
        private set

    suspend fun check(): NetworkReport = one.withLock {
        checking = true
        try {
            withContext(Dispatchers.IO) { look() }.also { report = it }
        } finally {
            checking = false
        }
    }

    private suspend fun look(): NetworkReport = coroutineScope {
        val active = connectivity.activeNetwork ?: return@coroutineScope NetworkReport(null)
        val activeCaps = connectivity.getNetworkCapabilities(active) ?: return@coroutineScope NetworkReport(null)
        val vpn = activeCaps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
        // A VPN has its own addresses, so look at the Wi-Fi below it.
        @Suppress("DEPRECATION")
        val network = if (!vpn) active else connectivity.allNetworks.firstOrNull { other ->
            connectivity.getNetworkCapabilities(other)?.let {
                !it.hasTransport(NetworkCapabilities.TRANSPORT_VPN) &&
                    (it.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ||
                        it.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
            } == true
        } ?: active
        val caps = connectivity.getNetworkCapabilities(network) ?: activeCaps
        val kind = when {
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> LinkKind.WiFi
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> LinkKind.Wired
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> LinkKind.Mobile
            else -> LinkKind.Other
        }
        val link = if (kind == LinkKind.WiFi || kind == LinkKind.Wired) connectivity.getLinkProperties(network) else null
        val internet = async { internetMs() }
        val router = link?.router()
        val routerMs = router?.let { routerMs(it) }
        NetworkReport(
            kind = kind,
            signalDbm = caps.signalStrength.takeIf { kind == LinkKind.WiFi && it in -120..-1 },
            vpn = vpn,
            routerMs = routerMs,
            internetMs = internet.await(),
            devices = link?.let { devices(it, router) }
        )
    }

    private fun LinkProperties.router(): Inet4Address? =
        routes.firstOrNull { it.isDefaultRoute && it.gateway is Inet4Address }?.gateway as? Inet4Address

    /** Blocking network calls cannot be cancelled, so this stops waiting for them instead. */
    private suspend fun <T> atMost(ms: Long, work: () -> T?): T? {
        val running = background.async { runCatching(work).getOrNull() }
        return withTimeoutOrNull(ms) { running.await() }
    }

    private inline fun millis(work: () -> Boolean): Int? {
        val start = SystemClock.elapsedRealtimeNanos()
        return if (work()) ((SystemClock.elapsedRealtimeNanos() - start) / 1_000_000).toInt().coerceAtLeast(1) else null
    }

    private suspend fun routerMs(router: Inet4Address): Int? = atMost(3_000) {
        (1..3).mapNotNull { millis { router.isReachable(450) } }.minOrNull()
    }

    /** The time to open a connection to the server the app talks to anyway. */
    private suspend fun internetMs(): Int? = atMost(5_000) {
        InetAddress.getAllByName("generativelanguage.googleapis.com").take(2).firstNotNullOfOrNull { address ->
            millis {
                try {
                    Socket().use { it.connect(InetSocketAddress(address, 443), 2_000) }
                    true
                } catch (_: IOException) {
                    false
                }
            }
        }
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    private suspend fun devices(link: LinkProperties, router: Inet4Address?): List<NetworkDevice> = coroutineScope {
        val own = link.linkAddresses.firstOrNull { it.address is Inet4Address } ?: return@coroutineScope emptyList()
        val hosts = localHosts(own.address.address, own.prefixLength)
        val end = SystemClock.elapsedRealtime() + 6_000
        val many = Dispatchers.IO.limitedParallelism(64)
        val found = hosts.map { host ->
            async(many) {
                // Android sends a ping, then tries a connection; each takes 350 ms at most.
                host.takeIf {
                    SystemClock.elapsedRealtime() < end &&
                        runCatching { InetAddress.getByAddress(it).isReachable(350) }.getOrDefault(false)
                }
            }
        }.awaitAll().filterNotNull()
        val names = atMost(2_500) { askNames(found, router) }.orEmpty()
        found.mapIndexed { index, host ->
            val address = InetAddress.getByAddress(host)
            NetworkDevice(address.hostAddress.orEmpty(), names[index], address == router)
        }.sortedWith(compareBy<NetworkDevice>({ !it.router }, { it.name == null }))
    }

    /** Asks the router and each device for the device's name, and collects what comes back in time. */
    private fun askNames(hosts: List<ByteArray>, router: Inet4Address?): Map<Int, String> {
        val names = mutableMapOf<Int, String>()
        DatagramSocket().use { socket ->
            hosts.forEachIndexed { index, host ->
                val question = nameQuestion(index, host)
                listOfNotNull(
                    router?.let { InetSocketAddress(it, 53) },
                    InetSocketAddress(InetAddress.getByAddress(host), 5353)
                ).forEach { target ->
                    runCatching { socket.send(DatagramPacket(question, question.size, target)) }
                }
            }
            val end = SystemClock.elapsedRealtime() + 1_500
            val packet = DatagramPacket(ByteArray(1_500), 1_500)
            while (names.size < hosts.size) {
                val left = end - SystemClock.elapsedRealtime()
                if (left <= 0) break
                socket.soTimeout = left.toInt()
                packet.length = 1_500
                try {
                    socket.receive(packet)
                } catch (_: IOException) {
                    break
                }
                val (index, raw) = nameAnswer(packet.data, packet.length) ?: continue
                val host = hosts.getOrNull(index)?.let { InetAddress.getByAddress(it) } ?: continue
                if (packet.address != host && packet.address != router) continue
                cleanDeviceName(raw)?.let { names.putIfAbsent(index, it) }
            }
        }
        return names
    }
}

@Composable
internal fun NetworkCard(monitor: NetworkMonitor, check: () -> Unit, read: (String) -> Unit) {
    val report = monitor.report
    Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Network", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
        Text(
            report?.summary() ?: "See your connection and the devices on your Wi-Fi.",
            style = MaterialTheme.typography.bodySmall,
            color = F2Secondary
        )
        report?.devices?.forEach { device ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(
                    device.name ?: if (device.router) "Router" else "No name",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (device.name != null || device.router) F2Text else Quiet
                )
                Text(device.address, style = MaterialTheme.typography.bodySmall, color = Quiet)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(
                enabled = !monitor.checking,
                onClick = check,
                shape = RoundedCornerShape(9.dp),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Amber)
            ) { Text(if (monitor.checking) "Checking…" else "Check network", fontWeight = FontWeight.SemiBold) }
            if (report != null) TextButton(onClick = { read(report.summary()) }) { Text("Read aloud", color = Ice) }
        }
    }
}
