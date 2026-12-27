package app.ketabch.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.autofill.ContentType
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentType
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.Centered
import app.ketabch.app.Chip
import app.ketabch.app.IconAction
import app.ketabch.app.Labeled
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.MainButton
import app.ketabch.app.Type
import app.ketabch.app.colors
import app.ketabch.app.rememberWork
import app.ketabch.app.toggled
import app.ketabch.server.Interests

/** Addresses and passwords read from left to right. */
private val latin @Composable get() = Type.body.copy(textDirection = TextDirection.Ltr, textAlign = TextAlign.Left)

@Composable
fun EmailField(text: String, modifier: Modifier = Modifier, change: (String) -> Unit) {
    OutlinedTextField(
        text, change, modifier.fillMaxWidth().testTag("email").semantics { contentType = ContentType.Username + ContentType.EmailAddress },
        textStyle = latin, label = { Text("ایمیل") }, singleLine = true,
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
    )
}

@Composable
fun PasswordField(title: String, text: String, isNew: Boolean = false, send: (() -> Unit)? = null, change: (String) -> Unit) {
    var isShown by remember { mutableStateOf(false) }
    OutlinedTextField(
        text, change, Modifier.fillMaxWidth().testTag("password").semantics { contentType = if (isNew) ContentType.NewPassword else ContentType.Password },
        textStyle = latin, label = { Text(title) }, singleLine = true,
        trailingIcon = { IconAction(if (isShown) R.drawable.ic_visibility_off else R.drawable.ic_visibility, if (isShown) "پنهان کردن" else "نشان دادن") { isShown = !isShown } },
        visualTransformation = if (isShown) VisualTransformation.None else PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password, imeAction = if (send == null) ImeAction.Next else ImeAction.Go),
        keyboardActions = if (send == null) KeyboardActions.Default else KeyboardActions { send() },
    )
}

@Composable
fun SignInPage(startsNew: Boolean, close: () -> Unit) {
    var asksInterests by remember { mutableStateOf(false) }
    if (asksInterests) InterestsPage(true, close) else SignInForm(startsNew, close) { asksInterests = true }
}

@Composable
private fun SignInForm(startsNew: Boolean, close: () -> Unit, askInterests: () -> Unit) {
    val app = LocalApp.current
    val work = rememberWork(isShown = false)
    var isNew by remember { mutableStateOf(startsNew) }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var asksReset by remember { mutableStateOf(false) }
    val isReady = "@" in email && password.length >= if (isNew) 8 else 1

    fun send() {
        if (!isReady || work.isBusy) return
        work.problem = null
        work.run {
            if (isNew) {
                app.session.register(email.trim(), password)
                // Whoever answered the welcome's questions is not asked twice.
                if (app.tastes.isEmpty) askInterests() else close()
            } else {
                app.session.signIn(email.trim(), password)
                close()
            }
        }
    }

    Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState())) {
        IconAction(R.drawable.ic_close, "بستن", tag = "close-sign-in", onClick = close)
        Centered(480.dp) {
            Column(Modifier.padding(horizontal = 24.dp, vertical = 8.dp), Arrangement.spacedBy(16.dp)) {
                Text(if (isNew) "حساب خود را بسازید" else "ورود", Modifier.semantics { heading() }, style = Type.title, color = colors.ink)
                if (isNew) Text("با حساب کتابچ، جای خواندن و شنیدنتان هیچ‌وقت گم نمی‌شود.")
                EmailField(email) { email = it }
                PasswordField(if (isNew) "رمز عبور، حداقل ۸ نویسه" else "رمز عبور", password, isNew, ::send) { password = it }
                work.problem?.let { Labeled(it, R.drawable.ic_error, style = Type.small, color = colors.danger) }
                MainButton(if (isNew) "ساختن حساب" else "ورود با ایمیل", enabled = isReady, isBusy = work.isBusy, tag = "send", onClick = ::send)
                Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    if (isNew) {
                        Terms("با ساختن حساب، ", " را می‌پذیرید.")
                    } else {
                        TextButton({ asksReset = true }) { Text("رمز را فراموش کرده‌اید؟", color = colors.ink) }
                    }
                    TextButton({
                        isNew = !isNew
                        work.problem = null
                    }, Modifier.testTag("switch")) { Text(if (isNew) "حساب دارید؟ وارد شوید" else "حساب ندارید؟ ثبت‌نام کنید") }
                }
            }
        }
    }
    if (asksReset) ResetDialog(email) { asksReset = false }
}

/** The two pages of the site that everyone agrees to. */
@Composable
fun Terms(before: String = "", after: String = "") {
    val site = LocalApp.current.server.site
    val look = TextLinkStyles(SpanStyle(color = colors.accent))
    Text(
        buildAnnotatedString {
            append(before)
            withLink(LinkAnnotation.Url("$site/terms", look)) { append("قوانین استفاده") }
            append(" و ")
            withLink(LinkAnnotation.Url("$site/privacy", look)) { append("حریم خصوصی") }
            append(after)
        },
        style = Type.tiny, color = colors.quiet, textAlign = TextAlign.Center,
    )
}

@Composable
private fun ResetDialog(first: String, close: () -> Unit) {
    val app = LocalApp.current
    val work = rememberWork(isShown = false)
    var email by remember { mutableStateOf(first) }
    var isSent by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(if (isSent) "ایمیلتان را ببینید" else "بازیابی رمز") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(if (isSent) "اگر این ایمیل ثبت شده باشد، پیوند بازیابی برایش فرستاده می‌شود." else "پیوند انتخاب رمز تازه را به ایمیل شما می‌فرستیم.")
                if (!isSent) EmailField(email) { email = it }
                work.problem?.let { Text(it, color = colors.danger) }
            }
        },
        confirmButton = {
            if (isSent) {
                TextButton(close) { Text("باشه") }
            } else {
                TextButton({
                    work.problem = null
                    work.run {
                        app.server.perform("POST", "forgot", "email" to email.trim())
                        isSent = true
                    }
                }, enabled = "@" in email && !work.isBusy) { Text("فرستادن پیوند") }
            }
        },
        dismissButton = if (isSent) null else { { TextButton(close) { Text("انصراف") } } },
    )
}

/** [isFirst] right after signing up, when it can be skipped. */
@Composable
fun InterestsPage(isFirst: Boolean, close: () -> Unit) {
    val app = LocalApp.current
    val work = rememberWork()
    var categories by remember { mutableStateOf<Set<Int>?>(null) }
    var topics by remember { mutableStateOf<Set<Int>?>(null) }
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("به چه چیزهایی علاقه دارید؟", Modifier.weight(1f).padding(start = 8.dp).semantics { heading() }, style = Type.section, color = colors.ink)
            TextButton(close, Modifier.testTag("later")) { Text(if (isFirst) "بعداً" else "بستن") }
        }
        Loading("interests", load = { app.server.get<Interests>("me/interests") }) { all ->
            val chosen = categories ?: all.categories.filter { it.chosen }.map { it.id }.toSet()
            val followed = topics ?: all.topics.filter { it.chosen }.map { it.id }.toSet()
            Column {
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                    Centered(720.dp) {
                        Column(Modifier.padding(16.dp), Arrangement.spacedBy(18.dp)) {
                            Text("پیشنهادهای خانه از روی همین‌ها ساخته می‌شود.", color = colors.quiet)
                            Chips("دسته‌ها", all.categories.map { it.id to it.name }, chosen) { categories = it }
                            if (all.topics.isNotEmpty()) Chips("موضوع‌ها", all.topics.map { it.id to it.name }, followed) { topics = it }
                        }
                    }
                }
                Centered(492.dp) {
                    Box(Modifier.padding(16.dp)) {
                        MainButton("ذخیره", isBusy = work.isBusy, tag = "save-interests") {
                            work.run {
                                app.server.perform("PUT", "me/interests", "categories" to chosen, "topics" to followed)
                                app.session.changed()
                                close()
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Chips(title: String, items: List<Pair<Int, String>>, chosen: Set<Int>, choose: (Set<Int>) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(title, style = Type.strong, color = colors.ink)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            for ((id, name) in items) {
                val isOn = id in chosen
                Chip(name, isOn, modifier = Modifier.semantics { selected = isOn }) { choose(chosen.toggled(id)) }
            }
        }
    }
}
