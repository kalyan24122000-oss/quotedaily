package com.quotedaily.app.ui.screens

import android.util.Patterns
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.FormatQuote
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

@Composable
fun LoginScreen(
  uiState: QuoteDailyUiState,
  onLogin: (email: String, fullName: String, serverUrl: String) -> Unit,
) {
  var email by remember { mutableStateOf("") }
  var fullName by remember { mutableStateOf("") }
  var serverUrl by remember(uiState.serverUrl) { mutableStateOf(uiState.serverUrl) }
  var showServerConfig by remember { mutableStateOf(false) }
  var localError by remember { mutableStateOf<String?>(null) }

  Column(
    modifier = Modifier
      .fillMaxSize()
      .verticalScroll(rememberScrollState())
      .padding(24.dp),
    verticalArrangement = Arrangement.Center,
    horizontalAlignment = Alignment.CenterHorizontally,
  ) {
    Surface(
      shape = RoundedCornerShape(20.dp),
      color = MaterialTheme.colorScheme.primaryContainer,
      modifier = Modifier.size(72.dp),
    ) {
      Box(contentAlignment = Alignment.Center) {
        Icon(
          imageVector = Icons.Default.FormatQuote,
          contentDescription = null,
          tint = MaterialTheme.colorScheme.primary,
          modifier = Modifier.size(40.dp),
        )
      }
    }

    Spacer(modifier = Modifier.height(16.dp))
    Text("QuoteDaily", style = MaterialTheme.typography.headlineMedium)
    Text(
      "AI-Powered Daily & Permanent Quotations",
      style = MaterialTheme.typography.bodyMedium,
    )
    Spacer(modifier = Modifier.height(24.dp))

    Card(
      modifier = Modifier.fillMaxWidth(),
      shape = RoundedCornerShape(16.dp),
    ) {
      Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(
          value = email,
          onValueChange = { email = it; localError = null },
          label = { Text("Email Address") },
          placeholder = { Text("you@example.com") },
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )

        OutlinedTextField(
          value = fullName,
          onValueChange = { fullName = it },
          label = { Text("Full Name (optional for existing users)") },
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )

        TextButton(onClick = { showServerConfig = !showServerConfig }) {
          Text(if (showServerConfig) "Hide Backend URL" else "Configure Backend Server URL")
        }

        if (showServerConfig) {
          OutlinedTextField(
            value = serverUrl,
            onValueChange = { serverUrl = it },
            label = { Text("Backend Base URL (Render / Local)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
        }

        val error = localError ?: uiState.errorMessage
        if (!error.isNullOrBlank()) {
          Text(
            text = error,
            color = MaterialTheme.colorScheme.error,
            style = MaterialTheme.typography.bodyMedium,
          )
        }

        Button(
          onClick = {
            val trimmed = email.trim()
            if (!Patterns.EMAIL_ADDRESS.matcher(trimmed).matches()) {
              localError = "Please enter a valid email address."
              return@Button
            }
            if (serverUrl.isBlank()) {
              localError = "Backend URL is required."
              return@Button
            }
            onLogin(trimmed, fullName.trim(), serverUrl.trim())
          },
          enabled = !uiState.isLoading,
          modifier = Modifier.fillMaxWidth().height(50.dp),
        ) {
          if (uiState.isLoading) {
            CircularProgressIndicator(modifier = Modifier.size(22.dp), strokeWidth = 2.dp)
          } else {
            Text("Continue", fontWeight = FontWeight.SemiBold)
          }
        }
      }
    }

    Spacer(modifier = Modifier.height(16.dp))
    Surface(
      color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.6f),
      shape = RoundedCornerShape(12.dp),
      modifier = Modifier.fillMaxWidth(),
    ) {
      Text(
        text = "Notice: Email-only sign-in identifies your account by email address without OTP, password, or external email verification. Possession of an email address is not treated as cryptographic proof of ownership.",
        style = MaterialTheme.typography.bodyMedium,
        modifier = Modifier.padding(14.dp),
      )
    }
  }
}
