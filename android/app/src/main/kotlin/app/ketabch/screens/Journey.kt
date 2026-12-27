package app.ketabch.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.Centered
import app.ketabch.app.IconAction
import app.ketabch.app.Labeled
import app.ketabch.app.Leaf
import app.ketabch.app.LocalApp
import app.ketabch.app.MainButton
import app.ketabch.app.Sheet
import app.ketabch.app.Type
import app.ketabch.app.bold
import app.ketabch.app.colors
import app.ketabch.app.fa
import app.ketabch.server.Home
import app.ketabch.server.ServerError

private val points = listOf(
    "چکیدهٔ کتاب‌های غیرداستانی به فارسی", "خواندن یا شنیدن هر کتاب در چند دقیقه",
    "دانلود برای وقتی که اینترنت ندارید", "پیشنهاد کتاب از روی علاقه‌های شما",
)

/**
 * What an account opens. Nothing is sold here: the stores allow that only
 * through their own payments, so there is no price and no link to one.
 */
@Composable
fun Journey(days: Int, signUp: () -> Unit, close: () -> Unit) {
    val user = LocalApp.current.session.user
    Column(Modifier.fillMaxSize().safeDrawingPadding(), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), Alignment.CenterEnd) {
            Box(Modifier.size(48.dp).background(colors.card, CircleShape), Alignment.Center) { IconAction(R.drawable.ic_close, "بستن", tag = "close-journey", onClick = close) }
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            Centered(560.dp) {
                Column(Modifier.padding(horizontal = 24.dp, vertical = 12.dp), Arrangement.spacedBy(28.dp)) {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("مسیر رشد شما از اینجا شروع می‌شود", Modifier.semantics { heading() }, style = Type.title, color = colors.ink)
                        Box(Modifier.size(54.dp, 4.dp).background(Leaf, CircleShape))
                    }
                    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        for (point in points) Labeled(point, R.drawable.ic_check, tint = colors.ink, gap = 14.dp)
                    }
                    if (days > 0) Gift(days)
                }
            }
        }
        HorizontalDivider()
        Centered(560.dp) {
            Column(Modifier.padding(20.dp), Arrangement.spacedBy(12.dp), Alignment.CenterHorizontally) {
                when {
                    user == null -> MainButton("ساختن حساب رایگان", tag = "journey-sign-up", onClick = signUp)
                    user.needsVerification -> VerifyCard(user)
                    user.trialDays > 0 -> TrialButton(user.trialDays)
                    else -> {
                        Text(
                            if (user.canReadAll) "دسترسی کامل دارید." else "این حساب اشتراک فعالی ندارد. کتاب رایگان هر روز برایتان باز است.",
                            textAlign = TextAlign.Center,
                        )
                        MainButton("باشه", onClick = close)
                    }
                }
                Terms()
            }
        }
    }
}

@Composable
private fun Gift(days: Int) {
    Box {
        Column(Modifier.fillMaxWidth().border(2.dp, colors.accent, RoundedCornerShape(6.dp)).padding(18.dp), Arrangement.spacedBy(4.dp)) {
            Text("${days.fa} روز رایگان", style = Type.section, color = colors.ink)
            Text("همهٔ کتاب‌ها باز می‌شوند. کارت بانکی نمی‌خواهد و خودش تمام می‌شود.", style = Type.small, color = colors.quiet)
        }
        Text(
            "هدیهٔ شما",
            Modifier.align(Alignment.TopEnd).offset(x = (-16).dp, y = (-14).dp).background(colors.accent, RoundedCornerShape(4.dp)).padding(horizontal = 10.dp, vertical = 4.dp),
            style = Type.tiny.bold, color = colors.page,
        )
    }
}

/** The same page over the app, for a guest or a member without access. */
@Composable
fun JourneySheet() {
    val app = LocalApp.current
    val user = app.session.user
    val days by produceState(0, user == null) {
        value = try {
            if (user == null) app.server.get<Home>("home").trialDays else 0
        } catch (_: ServerError) {
            0
        }
    }
    Journey(user?.trialDays ?: days, { app.router.sheet = Sheet.SIGN_UP }) { app.router.sheet = null }
    // The trial has started: everything is open now.
    val isOpen = user?.canReadAll == true
    LaunchedEffect(isOpen) { if (isOpen) app.router.sheet = null }
}
