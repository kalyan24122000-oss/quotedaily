package com.quotedaily.app.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CardGiftcard
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.quotedaily.app.data.remote.dto.QuotationDto
import com.quotedaily.app.ui.components.QuoteCard
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

@Composable
fun HomeScreen(
  uiState: QuoteDailyUiState,
  onRefresh: () -> Unit,
  onNavigateDaily: () -> Unit,
  onNavigateRedeemed: () -> Unit,
  onNavigateRedeemCode: () -> Unit,
  onNavigateProfile: () -> Unit,
  onAccessQuote: (String) -> Unit,
  onToggleFavorite: (QuotationDto) -> Unit,
) {
  val daily = uiState.dailyResponse
  val user = uiState.user

  LazyColumn(
    modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    item {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column {
          Text(
            text = "Hello, ${user?.fullName?.ifBlank { user.email } ?: "Reader"}",
            style = MaterialTheme.typography.titleLarge,
          )
          Text(
            text = "Today (IST): ${daily?.batchDate ?: "Loading..."}",
            style = MaterialTheme.typography.bodyMedium,
          )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
          IconButton(onClick = onRefresh) {
            Icon(Icons.Default.Refresh, contentDescription = "Refresh")
          }
          IconButton(onClick = onNavigateProfile) {
            val avatarSeed = user?.email ?: "quotedaily"
            AsyncImage(
              model = "https://api.dicebear.com/9.x/initials/png?seed=$avatarSeed",
              contentDescription = "Profile",
              modifier = Modifier.size(34.dp),
              error = null,
            )
            if (user == null) {
              Icon(Icons.Default.Person, contentDescription = "Profile")
            }
          }
        }
      }
    }

    item {
      Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        StatCard(
          title = "Free Daily Quota",
          value = "${daily?.dailyRemaining ?: user?.dailyRemaining ?: 5} / ${daily?.dailyQuotaLimit ?: 5}",
          subtitle = "Resets 12:00 AM IST",
          modifier = Modifier.weight(1f),
        )
        StatCard(
          title = "Redeemed Credits",
          value = "${daily?.redeemedBalance ?: user?.redeemedBalance ?: 0}",
          subtitle = "Never expire",
          modifier = Modifier.weight(1f),
        )
      }
    }

    item {
      Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilledTonalButton(onClick = onNavigateDaily, modifier = Modifier.weight(1f)) {
          Text("Daily 5")
        }
        FilledTonalButton(onClick = onNavigateRedeemed, modifier = Modifier.weight(1f)) {
          Icon(Icons.Default.AutoAwesome, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(Modifier.width(4.dp))
          Text("Redeemed")
        }
        FilledTonalButton(onClick = onNavigateRedeemCode, modifier = Modifier.weight(1f)) {
          Icon(Icons.Default.CardGiftcard, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(Modifier.width(4.dp))
          Text("Redeem")
        }
      }
    }

    item {
      Text("Today's Shared Collection", style = MaterialTheme.typography.titleMedium)
    }

    if (uiState.isLoading && daily == null) {
      item {
        Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
          CircularProgressIndicator()
        }
      }
    }

    val quotes = daily?.quotations.orEmpty()
    itemsIndexed(quotes, key = { _, q -> q.id }) { index, quote ->
      QuoteCard(
        quote = quote,
        badgeLabel = "Daily #${index + 1}",
        onFavoriteClick = { onToggleFavorite(quote) },
        onAccessClick = { onAccessQuote(quote.id) },
      )
    }
  }
}

@Composable
private fun StatCard(title: String, value: String, subtitle: String, modifier: Modifier = Modifier) {
  Card(
    modifier = modifier,
    shape = RoundedCornerShape(14.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
  ) {
    Column(modifier = Modifier.padding(14.dp)) {
      Text(title, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onPrimaryContainer)
      Spacer(Modifier.height(4.dp))
      Text(value, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
      Text(subtitle, style = MaterialTheme.typography.bodyMedium)
    }
  }
}
