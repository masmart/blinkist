package app.varaq.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import app.varaq.BuildConfig
import app.varaq.R
import app.varaq.app.Centered
import app.varaq.app.Confirm
import app.varaq.app.VaraqApp
import app.varaq.app.Labeled
import app.varaq.app.LocalApp
import app.varaq.app.LocalPage
import app.varaq.app.MainButton
import app.varaq.app.Reminder
import app.varaq.app.Route
import app.varaq.app.Screen
import app.varaq.app.SecondButton
import app.varaq.app.Sheet
import app.varaq.app.Symbol
import app.varaq.app.Type
import app.varaq.app.colors
import app.varaq.app.fa
import app.varaq.app.rememberWork
import app.varaq.app.sizeName
import app.varaq.server.ServerError
import app.varaq.server.SocialLink
import app.varaq.server.User

/** A page of rows, at a comfortable width. */
@Composable
private fun Form(content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Centered(640.dp) { Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), Arrangement.spacedBy(4.dp)) { content() } }
    }
}

@Composable
private fun Group(title: String) {
    HorizontalDivider(Modifier.padding(top = 10.dp))
    Text(title, Modifier.padding(top = 14.dp, bottom = 2.dp).semantics { heading() }, style = Type.small, color = colors.accent)
}

@Composable
private fun Fact(title: String, value: String) {
    Row(Modifier.fillMaxWidth().heightIn(min = 44.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
        Text(title)
        Text(value, Modifier.weight(1f), color = colors.quiet, textAlign = TextAlign.End)
    }
}

@Composable
private fun Item(title: String, icon: Int, isDanger: Boolean = false, tag: String = "", open: () -> Unit) {
    Labeled(
        title, icon, Modifier.fillMaxWidth().clickable(role = Role.Button, onClick = open).testTag(tag).heightIn(min = 50.dp),
        color = if (isDanger) colors.danger else colors.text, tint = if (isDanger) colors.danger else colors.ink, gap = 14.dp,
    )
}

@Composable
fun AccountPage() {
    val app = LocalApp.current
    val open = LocalUriHandler.current
    val work = rememberWork()
    var links by remember { mutableStateOf(emptyList<SocialLink>()) }
    LaunchedEffect(Unit) {
        app.session.refresh()
        links = try {
            app.server.get("links")
        } catch (_: ServerError) {
            emptyList()
        }
    }
    Screen("حساب") {
        Form {
            val user = app.session.user
            if (user == null) Guest(app) else Member(app, user)
            Group("ورق")
            Row(Modifier.fillMaxWidth().heightIn(min = 50.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
                Symbol(R.drawable.ic_notifications, tint = colors.ink, size = 22.dp)
                Text("یادآوری کتاب رایگان، هر روز ساعت ۹", Modifier.weight(1f))
                Switch(app.reminder.isOn, { on ->
                    if (on) work.run { if (!app.reminder.turnOn()) work.problem = Reminder.REFUSED } else app.reminder.turnOff()
                })
            }
            Row(Modifier.fillMaxWidth().heightIn(min = 50.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
                Symbol(R.drawable.ic_bar_chart, tint = colors.ink, size = 22.dp)
                Column(Modifier.weight(1f)) {
                    Text("آمار استفاده")
                    Text("با ابزارهای گوگل می‌بینیم کدام صفحه‌های اپ باز می‌شوند تا بهترشان کنیم.", style = Type.tiny, color = colors.quiet)
                }
                Switch(app.usage.isOn, app.usage::turn)
            }
            Item("قوانین استفاده", R.drawable.ic_description) { open.openUri("${app.server.site}/terms") }
            Item("حریم خصوصی", R.drawable.ic_front_hand) { open.openUri("${app.server.site}/privacy") }
            Item("تماس با ما", R.drawable.ic_mail) { open.openUri("${app.server.site}/contact") }
            for (link in links) Item(link.name, R.drawable.ic_link) { open.openUri(link.url) }
            Fact("نسخه", BuildConfig.VERSION_NAME)
        }
    }
}

@Composable
private fun Guest(app: VaraqApp) {
    Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
        Symbol(R.drawable.ic_account, size = 56.dp, tint = colors.quiet)
        Text("جای مطالعه و هایلایت‌هایتان را روی همهٔ دستگاه‌ها داشته باشید.", color = colors.quiet, textAlign = TextAlign.Center)
        MainButton("ورود یا ثبت‌نام", tag = "open-sign-in") { app.router.sheet = Sheet.SIGN_IN }
    }
}

@Composable
private fun Member(app: VaraqApp, user: User) {
    val work = rememberWork()
    val focus = LocalFocusManager.current
    var name by remember(user.email) { mutableStateOf(user.name) }
    var asksToSignOut by remember { mutableStateOf(false) }
    var asksToClear by remember { mutableStateOf(false) }
    if (user.needsVerification) VerifyCard(user)
    Fact("ایمیل", user.email)
    OutlinedTextField(
        name, { name = it }, Modifier.fillMaxWidth(), label = { Text("نام شما") }, singleLine = true,
        trailingIcon = if (name.trim() == user.name) null else {
            {
                TextButton({
                    focus.clearFocus()
                    work.run { app.session.update(app.server.send("PUT", "me/name", "name" to name.trim())) }
                }) { Text("ذخیره") }
            }
        },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done), keyboardActions = KeyboardActions { focus.clearFocus() },
    )
    Item("علاقه‌مندی‌ها", R.drawable.ic_favorite) { app.router.sheet = Sheet.INTERESTS }
    Item("تغییر رمز عبور", R.drawable.ic_key) { app.router.open(Route.Password) }
    if (user.subscriptionRequired) {
        Group("اشتراک")
        val end = user.accessUntil
        if (end != null) {
            Fact("فعال تا", end.fa)
        } else {
            Text(if (user.canReadAll) "دسترسی کامل دارید." else "اشتراک فعالی ندارید. کتاب رایگان هر روز برایتان باز است.", Modifier.padding(vertical = 8.dp), color = colors.quiet)
            if (user.trialDays > 0 && !user.needsVerification) TrialButton(user.trialDays)
        }
    }
    Group("دانلودها")
    val copies = app.shelf.copies
    Fact("فضای استفاده‌شده", remember(copies.size) { if (copies.isEmpty()) "هیچ" else sizeName(app.shelf.size) })
    if (copies.isNotEmpty()) Item("حذف همهٔ دانلودها", R.drawable.ic_delete, isDanger = true) { asksToClear = true }
    Group("حساب")
    Item("خروج از حساب", R.drawable.ic_logout, tag = "sign-out") { asksToSignOut = true }
    Item("حذف حساب", R.drawable.ic_delete, isDanger = true) { app.router.open(Route.CloseAccount) }
    if (asksToClear) {
        Confirm("همهٔ کتاب‌های دانلودشده از این دستگاه حذف شوند؟", "حذف", { asksToClear = false }) { copies.keys.toList().forEach(app.shelf::remove) }
    }
    if (asksToSignOut) {
        Confirm("از حساب خارج می‌شوید؟ کتاب‌های دانلودشده هم از این دستگاه پاک می‌شوند.", "خروج", { asksToSignOut = false }) { app.session.signOut() }
    }
}

/** Asks for the confirmation email again, to a corrected address if needed. */
@Composable
fun VerifyCard(user: User) {
    val app = LocalApp.current
    val work = rememberWork(isShown = false)
    var email by remember(user.email) { mutableStateOf(user.email) }
    var isSent by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().padding(vertical = 8.dp), Arrangement.spacedBy(10.dp)) {
        Labeled("ایمیل خود را تأیید کنید", R.drawable.ic_mail, style = Type.strong, color = colors.ink)
        Text(
            "پیوند تأیید را در صندوق ایمیلتان باز کنید و به اپ برگردید. اگر نرسیده، پوشهٔ هرزنامه را هم ببینید.",
            style = Type.small, color = colors.quiet,
        )
        EmailField(email) { email = it }
        val answer = work.problem ?: if (isSent) "فرستاده شد." else null
        if (answer != null) Text(answer, style = Type.small)
        SecondButton("فرستادن دوباره", enabled = !work.isBusy) {
            work.problem = null
            work.run {
                app.session.update(app.server.send("POST", "verify", "email" to email.trim()))
                isSent = true
            }
        }
    }
}

@Composable
fun PasswordPage() {
    val app = LocalApp.current
    val page = LocalPage.current
    val work = rememberWork()
    var old by remember { mutableStateOf("") }
    var new by remember { mutableStateOf("") }
    Screen("تغییر رمز عبور") {
        Form {
            PasswordField("رمز فعلی", old) { old = it }
            PasswordField("رمز تازه", new, isNew = true) { new = it }
            Text("حداقل ۸ نویسه. با تغییر رمز، دستگاه‌های دیگر از حساب خارج می‌شوند.", Modifier.padding(vertical = 8.dp), style = Type.small, color = colors.quiet)
            MainButton("تغییر رمز", enabled = old.isNotEmpty() && new.length >= 8, isBusy = work.isBusy) {
                work.run {
                    app.session.changePassword(old, new)
                    app.router.close(page)
                }
            }
        }
    }
}

@Composable
fun CloseAccountPage() {
    val app = LocalApp.current
    val page = LocalPage.current
    val work = rememberWork()
    var password by remember { mutableStateOf("") }
    var isSure by remember { mutableStateOf(false) }
    Screen("حذف حساب") {
        Form {
            Text("با حذف حساب، نام، ایمیل، کتابخانه، هایلایت‌ها و سابقهٔ مطالعهٔ شما پاک می‌شود و برنمی‌گردد. اگر اشتراک فعالی دارید، آن هم تمام می‌شود.")
            PasswordField("رمز عبور", password) { password = it }
            TextButton({ isSure = true }, enabled = password.isNotEmpty() && !work.isBusy) {
                Text("حذف همیشگی حساب", color = if (password.isEmpty()) colors.resting else colors.danger)
            }
        }
    }
    if (isSure) {
        Confirm("حساب برای همیشه حذف شود؟", "حذف حساب", { isSure = false }) {
            work.run {
                app.session.close(password)
                app.router.close(page)
            }
        }
    }
}
