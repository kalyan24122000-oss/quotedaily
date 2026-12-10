package com.quotedaily.app.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.quotedaily.app.data.remote.dto.QuotationDto
import com.quotedaily.app.ui.components.QuoteCard
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

@Composable
fun DailyQuotesScreen(
  uiState: QuoteDailyUiState,
  onAccessQuote: (String) -> Unit,
  onToggleFavorite: (QuotationDto) -> Unit,
  onGoToRedeemed: () -> Unit,
) {
  val daily = uiState.dailyResponse
  val remaining = daily?.dailyRemaining ?: uiState.user?.dailyRemaining ?: 0
  val limit = daily?.dailyQuotaLimit ?: 5

  LazyColumn(
    modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    item {
      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
          Text("Daily Shared Quotations (${daily?.batchDate ?: "-"})", style = MaterialTheme.typography.titleMedium)
          Text(
            "Free daily accesses remaining: $remaining of $limit (resets at 12:00 AM IST).",
            style = MaterialTheme.typography.bodyMedium,
          )
          if (remaining == 0) {
            Button(onClick = onGoToRedeemed) {
              Text("Daily Free Quota Used — Generate via Redeemed Credits")
            }
          }
        }
      }
    }

    val quotes = daily?.quotations.orEmpty()
    itemsIndexed(quotes, key = { _, q -> q.id }) { idx, quote ->
      QuoteCard(
        quote = quote,
        badgeLabel = "Shared #${idx + 1}",
        onFavoriteClick = { onToggleFavorite(quote) },
        onAccessClick = { onAccessQuote(quote.id) },
      )
    }
  }
}
