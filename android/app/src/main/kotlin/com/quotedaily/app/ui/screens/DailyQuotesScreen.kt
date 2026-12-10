package com.quotedaily.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.quotedaily.app.data.remote.dto.QuotationDto
import com.quotedaily.app.ui.components.copyQuoteToClipboard
import com.quotedaily.app.ui.components.shareQuote
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState
import kotlinx.coroutines.launch

@Composable
fun DailyQuotesScreen(
  uiState: QuoteDailyUiState,
  onAccessQuote: (String) -> Unit,
  onToggleFavorite: (QuotationDto) -> Unit,
  onGoToRedeemed: () -> Unit,
) {
  val daily = uiState.dailyResponse
  val quotes = daily?.quotations.orEmpty()
  val remaining = daily?.dailyRemaining ?: uiState.user?.dailyRemaining ?: 0
  val used = daily?.dailyUsed ?: uiState.user?.dailyUsed ?: 0
  val limit = daily?.dailyQuotaLimit ?: 5

  Column(
    modifier = Modifier
      .fillMaxSize()
      .verticalScroll(rememberScrollState())
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp),
  ) {
    Card(
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
      shape = RoundedCornerShape(16.dp),
      modifier = Modifier.fillMaxWidth(),
    ) {
      Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
          "Daily 5 Shared Quotations (${daily?.batchDate ?: "-"})",
          style = MaterialTheme.typography.titleMedium,
        )
        Text(
          "Daily reads used: $used / $limit · Remaining free: $remaining (resets 12:00 AM IST).",
          style = MaterialTheme.typography.bodyMedium,
        )
        Text(
          "Swipe to view each quotation. Every newly viewed quote automatically counts as 1 daily free read.",
          style = MaterialTheme.typography.labelMedium,
          color = MaterialTheme.colorScheme.primary,
        )
      }
    }

    if (quotes.isEmpty()) {
      Box(
        modifier = Modifier.fillMaxWidth().padding(32.dp),
        contentAlignment = Alignment.Center,
      ) {
        if (uiState.isLoading) {
          CircularProgressIndicator()
        } else {
          Text("No daily quotations available yet.", style = MaterialTheme.typography.bodyMedium)
        }
      }
      return
    }

    val pagerState = rememberPagerState(pageCount = { quotes.size })
    val scope = rememberCoroutineScope()

    // Automatically log 1 free read whenever a new square quote page appears on screen.
    LaunchedEffect(pagerState.currentPage, quotes.size) {
      val currentQuote = quotes.getOrNull(pagerState.currentPage) ?: return@LaunchedEffect
      if (!currentQuote.isAccessedToday && remaining > 0) {
        onAccessQuote(currentQuote.id)
      }
    }

    HorizontalPager(
      state = pagerState,
      modifier = Modifier.fillMaxWidth(),
      pageSpacing = 12.dp,
    ) { page ->
      val quote = quotes[page]
      val isUnlocked = quote.isAccessedToday || remaining > 0
      SquareQuoteCard(
        quote = quote,
        index = page + 1,
        total = quotes.size,
        isUnlocked = isUnlocked,
        onFavoriteClick = { onToggleFavorite(quote) },
        onGoToRedeemed = onGoToRedeemed,
      )
    }

    // Page indicators + Prev/Next navigation helpers
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      IconButton(
        onClick = {
          if (pagerState.currentPage > 0) {
            scope.launch { pagerState.animateScrollToPage(pagerState.currentPage - 1) }
          }
        },
        enabled = pagerState.currentPage > 0,
      ) {
        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Previous quote")
      }

      Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        repeat(quotes.size) { idx ->
          val active = pagerState.currentPage == idx
          Box(
            modifier = Modifier
              .size(if (active) 10.dp else 8.dp)
              .clip(CircleShape)
              .background(
                if (active) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant,
              ),
          )
        }
      }

      IconButton(
        onClick = {
          if (pagerState.currentPage < quotes.lastIndex) {
            scope.launch { pagerState.animateScrollToPage(pagerState.currentPage + 1) }
          }
        },
        enabled = pagerState.currentPage < quotes.lastIndex,
      ) {
        Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = "Next quote")
      }
    }

    if (remaining == 0) {
      Button(onClick = onGoToRedeemed, modifier = Modifier.fillMaxWidth()) {
        Text("All 5 Free Reads Used — Generate via Redeemed Credits")
      }
    }
  }
}

@Composable
private fun SquareQuoteCard(
  quote: QuotationDto,
  index: Int,
  total: Int,
  isUnlocked: Boolean,
  onFavoriteClick: () -> Unit,
  onGoToRedeemed: () -> Unit,
) {
  val context = LocalContext.current

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .aspectRatio(1f),
    shape = RoundedCornerShape(22.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
  ) {
    if (!isUnlocked) {
      Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
      ) {
        Icon(
          Icons.Default.Lock,
          contentDescription = "Quota exhausted",
          tint = MaterialTheme.colorScheme.primary,
          modifier = Modifier.size(40.dp),
        )
        Spacer(Modifier.height(12.dp))
        Text("Daily Free Quota Used", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
        Spacer(Modifier.height(8.dp))
        Text(
          "You have reached your 5 free reads for today (IST). Use redeemed credits for more quotations.",
          style = MaterialTheme.typography.bodyMedium,
          textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(16.dp))
        Button(onClick = onGoToRedeemed) {
          Text("Go to Redeemed Quotes")
        }
      }
      return@Card
    }

    Column(
      modifier = Modifier
        .fillMaxSize()
        .padding(20.dp),
      verticalArrangement = Arrangement.SpaceBetween,
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        AssistChip(onClick = {}, label = { Text(quote.category) })
        Text(
          text = "Quote $index of $total",
          style = MaterialTheme.typography.labelMedium,
          color = MaterialTheme.colorScheme.primary,
        )
      }

      Column(
        modifier = Modifier.fillMaxWidth().weight(1f),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
      ) {
        Text(
          text = "“${quote.quotationText}”",
          style = MaterialTheme.typography.bodyLarge,
          textAlign = TextAlign.Center,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Spacer(Modifier.height(14.dp))
        Text(
          text = "— ${quote.author}",
          style = MaterialTheme.typography.bodyMedium,
          fontStyle = FontStyle.Italic,
          fontWeight = FontWeight.SemiBold,
          textAlign = TextAlign.Center,
        )
      }

      Column {
        HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant)
        Spacer(Modifier.height(4.dp))
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Row {
            IconButton(onClick = { copyQuoteToClipboard(context, quote) }) {
              Icon(Icons.Default.ContentCopy, contentDescription = "Copy quotation")
            }
            IconButton(onClick = { shareQuote(context, quote) }) {
              Icon(Icons.Default.Share, contentDescription = "Share quotation")
            }
            IconButton(onClick = onFavoriteClick) {
              Icon(
                imageVector = if (quote.isFavorite) Icons.Default.Favorite else Icons.Default.FavoriteBorder,
                contentDescription = "Favorite quotation",
                tint = if (quote.isFavorite) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
          }
          Text(
            text = if (quote.isAccessedToday) "Read counted" else "Counting...",
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.primary,
          )
        }
      }
    }
  }
}
