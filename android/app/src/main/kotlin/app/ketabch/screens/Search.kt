package app.ketabch.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import app.ketabch.R
import app.ketabch.app.BookList
import app.ketabch.app.Chip
import app.ketabch.app.IconAction
import app.ketabch.app.Loading
import app.ketabch.app.LocalApp
import app.ketabch.app.Route
import app.ketabch.app.Screen
import app.ketabch.app.SectionTitle
import app.ketabch.app.Symbol
import app.ketabch.app.Type
import app.ketabch.app.colors
import app.ketabch.app.icon
import app.ketabch.app.keep
import app.ketabch.app.medium
import app.ketabch.server.Category
import app.ketabch.server.CategoryGroup
import app.ketabch.server.Home

@Composable
fun SearchPage() {
    val typed = keep("typed") { mutableStateOf("") }
    var text by typed
    val keyboard = LocalSoftwareKeyboardController.current
    Screen("جستجو") {
        Column {
            TextField(
                text, { text = it },
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp).testTag("search"),
                placeholder = { Text("نام کتاب یا نویسنده", color = colors.quiet) },
                leadingIcon = { Symbol(R.drawable.ic_search, tint = colors.quiet) },
                trailingIcon = if (text.isEmpty()) null else { { IconAction(R.drawable.ic_close, "پاک کردن") { text = "" } } },
                singleLine = true, shape = RoundedCornerShape(12.dp),
                keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions { keyboard?.hide() },
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = colors.card, unfocusedContainerColor = colors.card,
                    focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent,
                ),
            )
            val query = text.trim()
            if (query.isEmpty()) Subjects() else SearchResults(query)
        }
    }
}

@Composable
private fun Subjects() {
    val app = LocalApp.current
    Loading("subjects", load = { app.server.get<Home>("home") }) { home ->
        val groups = home.groups.takeIf { it.size > 1 } ?: listOf(CategoryGroup("", home.categories))
        LazyVerticalGrid(
            GridCells.Adaptive(158.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            wide { SectionTitle("دسته‌ها", modifier = Modifier) }
            for (group in groups) {
                if (group.name.isNotEmpty()) {
                    wide { Text(group.name, Modifier.padding(top = 8.dp).semantics { heading() }, style = Type.strong, color = colors.ink) }
                }
                items(group.categories) { CategoryButton(it) }
            }
            if (home.topics.isNotEmpty()) {
                wide {
                    Column(Modifier.padding(top = 16.dp), Arrangement.spacedBy(12.dp)) {
                        SectionTitle("موضوع‌ها", modifier = Modifier)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            for (item in home.topics) Chip(item.name) { app.router.open(Route.Books(BookList.of(item))) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CategoryButton(item: Category) {
    val router = LocalApp.current.router
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.card).clickable { router.open(Route.Books(BookList.of(item))) }
            .heightIn(min = 60.dp).padding(horizontal = 14.dp, vertical = 8.dp),
        Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
    ) {
        Symbol(item.icon, tint = colors.ink)
        Text(item.name, style = Type.small.medium, color = colors.ink, maxLines = 2)
    }
}
