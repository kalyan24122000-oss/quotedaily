package com.quotedaily.app.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.quotedaily.app.data.remote.dto.QuotationDto
import com.quotedaily.app.ui.components.QuoteCard
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

@Composable
fun RedeemedQuotesScreen(
  uiState: QuoteDailyUiState,
  onGenerateRedeemed: (theme: String?) -> Unit,
  onToggleFavorite: (QuotationDto) -> Unit,
  onGoToRedeemCode: () -> Unit,
) {
  val balance = uiState.user?.redeemedBalance ?: uiState.dailyResponse?.redeemedBalance ?: 0
  var themeInput by remember { mutableStateOf("") }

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
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          Text("Redeemed Quotations", style = MaterialTheme.typography.titleLarge)
          Text(
            "Permanent Balance: $balance credits (Never expire). Each generation makes 1 dedicated Gemini API request and deducts 1 credit only after success.",
            style = MaterialTheme.typography.bodyMedium,
          )

          OutlinedTextField(
            value = themeInput,
            onValueChange = { themeInput = it },
            label = { Text("Optional Theme (e.g., Discipline, Leadership)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )

          if (balance > 0) {
            Button(
              onClick = { onGenerateRedeemed(themeInput.trim().ifBlank { null }) },
              enabled = !uiState.isGeneratingRedeemed,
              modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
              if (uiState.isGeneratingRedeemed) {
                CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                Spacer(Modifier.width(8.dp))
                Text("Generating with Gemini...")
              } else {
                Icon(Icons.Default.AutoAwesome, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Text("Generate 1 New Quotation (1 Credit)")
              }
            }
          } else {
            Button(onClick = onGoToRedeemCode, modifier = Modifier.fillMaxWidth()) {
              Text("No Credits Left — Redeem or Request a Code")
            }
          }
        }
      }
    }

    item {
      Text(
        "Your Permanent Redeemed History (${uiState.redeemedHistory.size})",
        style = MaterialTheme.typography.titleMedium,
      )
    }

    if (uiState.redeemedHistory.isEmpty()) {
      item {
        Text(
          "No redeemed quotations generated yet. Generated quotations are preserved permanently in your account.",
          style = MaterialTheme.typography.bodyMedium,
        )
      }
    } else {
      items(uiState.redeemedHistory, key = { it.id }) { quote ->
        QuoteCard(
          quote = quote,
          badgeLabel = "Redeemed",
          onFavoriteClick = { onToggleFavorite(quote) },
        )
      }
    }
  }
}
