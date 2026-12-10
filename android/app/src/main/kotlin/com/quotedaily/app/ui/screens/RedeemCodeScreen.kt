package com.quotedaily.app.ui.screens

import android.util.Patterns
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

private val PRESET_QUANTITIES = listOf(50, 100, 250, 500, 1000)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RedeemCodeScreen(
  uiState: QuoteDailyUiState,
  onRedeemCode: (String) -> Unit,
  onSubmitRedeemRequest: (fullName: String, email: String, quantity: Int) -> Unit,
) {
  var codeInput by remember { mutableStateOf("") }
  var showRequestForm by remember { mutableStateOf(false) }

  var reqName by remember(uiState.user) { mutableStateOf(uiState.user?.fullName.orEmpty()) }
  var reqEmail by remember(uiState.user) { mutableStateOf(uiState.user?.email.orEmpty()) }
  var selectedPreset by remember { mutableStateOf<Int?>(250) }
  var customQuantity by remember { mutableStateOf("") }
  var formError by remember { mutableStateOf<String?>(null) }

  LazyColumn(
    modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    // 1. Redeem Existing Code
    item {
      Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          Text("1. Redeem Existing Code", style = MaterialTheme.typography.titleMedium)
          Text(
            "Permanent credits never expire and stack across multiple licenses.",
            style = MaterialTheme.typography.bodyMedium,
          )
          OutlinedTextField(
            value = codeInput,
            onValueChange = { codeInput = it.uppercase() },
            label = { Text("License Code (e.g., QD-250-XXXX-XXXX)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          Button(
            onClick = { if (codeInput.isNotBlank()) onRedeemCode(codeInput) },
            enabled = !uiState.isLoading && codeInput.trim().length >= 6,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text("Activate Quotation Credits")
          }
        }
      }
    }

    // 2. Request Redeem Code
    item {
      Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          Text("2. Need a License Code?", style = MaterialTheme.typography.titleMedium)
          Text(
            "Submit a request to our admin team. Submitting a request does NOT automatically grant credits; credits activate only after you redeem an approved license code.",
            style = MaterialTheme.typography.bodyMedium,
          )
          OutlinedButton(
            onClick = { showRequestForm = !showRequestForm },
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text(if (showRequestForm) "Hide Request Form" else "Request Redeem Code")
          }

          if (showRequestForm) {
            OutlinedTextField(
              value = reqName,
              onValueChange = { reqName = it; formError = null },
              label = { Text("Full Name") },
              singleLine = true,
              modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
              value = reqEmail,
              onValueChange = { reqEmail = it; formError = null },
              label = { Text("Email Address") },
              singleLine = true,
              modifier = Modifier.fillMaxWidth(),
            )
            Text("Select Required Quotation Quantity:", style = MaterialTheme.typography.labelMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
              PRESET_QUANTITIES.forEach { qty ->
                FilterChip(
                  selected = selectedPreset == qty,
                  onClick = { selectedPreset = qty; customQuantity = ""; formError = null },
                  label = { Text("$qty quotes") },
                )
              }
              FilterChip(
                selected = selectedPreset == null,
                onClick = { selectedPreset = null; formError = null },
                label = { Text("Custom") },
              )
            }
            if (selectedPreset == null) {
              OutlinedTextField(
                value = customQuantity,
                onValueChange = { customQuantity = it.filter(Char::isDigit); formError = null },
                label = { Text("Custom Quantity") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
              )
            }
            if (formError != null) {
              Text(formError!!, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            }
            Button(
              onClick = {
                val qty = selectedPreset ?: customQuantity.toIntOrNull()
                when {
                  reqName.trim().length < 2 -> formError = "Please enter your full name."
                  !Patterns.EMAIL_ADDRESS.matcher(reqEmail.trim()).matches() -> formError = "Enter a valid email."
                  qty == null || qty < 1 -> formError = "Enter a positive quotation quantity."
                  else -> {
                    onSubmitRedeemRequest(reqName.trim(), reqEmail.trim(), qty)
                    showRequestForm = false
                  }
                }
              },
              enabled = !uiState.isLoading,
              modifier = Modifier.fillMaxWidth(),
            ) {
              Text("Submit License Request")
            }
          }
        }
      }
    }

    item {
      Text("Your License Requests", style = MaterialTheme.typography.titleMedium)
    }

    if (uiState.redeemRequests.isEmpty()) {
      item {
        Text("No license requests submitted yet.", style = MaterialTheme.typography.bodyMedium)
      }
    } else {
      items(uiState.redeemRequests, key = { it.id }) { req ->
        Card(modifier = Modifier.fillMaxWidth()) {
          Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
              Text("${req.requestedQuantity} Quotations", fontWeight = FontWeight.SemiBold)
              AssistChip(onClick = {}, label = { Text(req.status.uppercase()) })
            }
            Text("${req.fullName} · ${req.email}", style = MaterialTheme.typography.bodyMedium)
            if (!req.generatedLicenseMasked.isNullOrBlank()) {
              Text("Issued License: ${req.generatedLicenseMasked}", style = MaterialTheme.typography.bodyMedium)
            }
            if (!req.adminNotes.isNullOrBlank()) {
              Text("Admin Note: ${req.adminNotes}", style = MaterialTheme.typography.bodyMedium)
            }
          }
        }
      }
    }
  }
}
