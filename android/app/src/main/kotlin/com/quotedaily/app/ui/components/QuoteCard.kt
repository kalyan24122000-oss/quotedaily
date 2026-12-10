package com.quotedaily.app.ui.components

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.quotedaily.app.data.remote.dto.QuotationDto

@Composable
fun QuoteCard(
  quote: QuotationDto,
  badgeLabel: String? = null,
  onFavoriteClick: () -> Unit,
  onAccessClick: (() -> Unit)? = null,
  modifier: Modifier = Modifier,
) {
  val context = LocalContext.current
  Card(
    modifier = modifier.fillMaxWidth(),
    shape = RoundedCornerShape(16.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
  ) {
    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        AssistChip(
          onClick = {},
          label = { Text(quote.category, style = MaterialTheme.typography.labelMedium) },
        )
        if (badgeLabel != null) {
          Text(
            text = badgeLabel,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.primary,
          )
        }
      }

      Text(
        text = "“${quote.quotationText}”",
        style = MaterialTheme.typography.bodyLarge,
        color = MaterialTheme.colorScheme.onSurface,
      )

      Text(
        text = "— ${quote.author}",
        style = MaterialTheme.typography.bodyMedium,
        fontStyle = FontStyle.Italic,
        fontWeight = FontWeight.Medium,
      )

      HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant)

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
          IconButton(onClick = {
            copyQuoteToClipboard(context, quote)
            onAccessClick?.invoke()
          }) {
            Icon(Icons.Default.ContentCopy, contentDescription = "Copy quotation")
          }
          IconButton(onClick = {
            shareQuote(context, quote)
            onAccessClick?.invoke()
          }) {
            Icon(Icons.Default.Share, contentDescription = "Share quotation")
          }
          IconButton(onClick = {
            onFavoriteClick()
            onAccessClick?.invoke()
          }) {
            Icon(
              imageVector = if (quote.isFavorite) Icons.Default.Favorite else Icons.Default.FavoriteBorder,
              contentDescription = "Favorite quotation",
              tint = if (quote.isFavorite) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }
        }
        if (onAccessClick != null) {
          TextButton(onClick = onAccessClick) {
            Text(if (quote.isAccessedToday) "Accessed" else "Log Free Read")
          }
        }
      }
    }
  }
}

fun copyQuoteToClipboard(context: Context, quote: QuotationDto) {
  val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
  val text = "“${quote.quotationText}” — ${quote.author}"
  clipboard.setPrimaryClip(ClipData.newPlainText("QuoteDaily", text))
}

fun shareQuote(context: Context, quote: QuotationDto) {
  val text = "“${quote.quotationText}”\n— ${quote.author}\n\nShared via QuoteDaily"
  val intent = Intent(Intent.ACTION_SEND).apply {
    type = "text/plain"
    putExtra(Intent.EXTRA_TEXT, text)
  }
  context.startActivity(Intent.createChooser(intent, "Share Quotation"))
}
