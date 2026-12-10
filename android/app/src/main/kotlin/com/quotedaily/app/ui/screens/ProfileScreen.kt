package com.quotedaily.app.ui.screens

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.quotedaily.app.ui.viewmodel.QuoteDailyUiState

@Composable
fun ProfileScreen(
  uiState: QuoteDailyUiState,
  onUpdateProfile: (String) -> Unit,
  onSaveNotificationPrefs: (daily: Boolean, announcements: Boolean, timeIst: String) -> Unit,
  onLogout: () -> Unit,
) {
  val user = uiState.user
  val prefs = uiState.notificationPreferences

  var fullName by remember(user?.fullName) { mutableStateOf(user?.fullName.orEmpty()) }
  var dailyEnabled by remember(prefs?.dailyEnabled) { mutableStateOf(prefs?.dailyEnabled ?: true) }
  var announcementsEnabled by remember(prefs?.announcementsEnabled) { mutableStateOf(prefs?.announcementsEnabled ?: true) }
  var timeIst by remember(prefs?.preferredTimeIst) { mutableStateOf(prefs?.preferredTimeIst ?: "08:00") }
  var permissionStatus by remember { mutableStateOf<String?>(null) }

  val permissionLauncher = rememberLauncherForActivityResult(
    contract = ActivityResultContracts.RequestPermission(),
  ) { granted ->
    permissionStatus = if (granted) "Push notification permission granted." else "Notification permission denied."
  }

  LazyColumn(
    modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    item {
      Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text("User Profile", style = MaterialTheme.typography.titleLarge)
          Text("Email: ${user?.email ?: "-"}", fontWeight = FontWeight.Medium)
          Text("Created: ${user?.createdAt?.take(10) ?: "-"}", style = MaterialTheme.typography.bodyMedium)
          Text(
            "Daily Quota: ${user?.dailyRemaining ?: 0} / ${user?.dailyQuotaLimit ?: 5} free left today (IST)",
            style = MaterialTheme.typography.bodyMedium,
          )
          Text(
            "Redeemed Balance: ${user?.redeemedBalance ?: 0} permanent credits (Granted: ${user?.totalGranted ?: 0}, Used: ${user?.totalConsumed ?: 0})",
            style = MaterialTheme.typography.bodyMedium,
          )
          Text(
            "Favorites: ${uiState.favorites.size} | Redeemed Quotes Saved: ${uiState.redeemedHistory.size}",
            style = MaterialTheme.typography.bodyMedium,
          )

          OutlinedTextField(
            value = fullName,
            onValueChange = { fullName = it },
            label = { Text("Full Name") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          Button(
            onClick = { if (fullName.isNotBlank()) onUpdateProfile(fullName) },
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text("Save Profile Name")
          }
        }
      }
    }

    item {
      Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          Text("Notifications & Daily Reminders (WorkManager)", style = MaterialTheme.typography.titleMedium)

          if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            OutlinedButton(
              onClick = { permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS) },
              modifier = Modifier.fillMaxWidth(),
            ) {
              Text("Grant Android Notification Permission")
            }
            if (permissionStatus != null) {
              Text(permissionStatus!!, style = MaterialTheme.typography.bodyMedium)
            }
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text("Daily Quotation Notification")
            Switch(checked = dailyEnabled, onCheckedChange = { dailyEnabled = it })
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text("Admin Announcements")
            Switch(checked = announcementsEnabled, onCheckedChange = { announcementsEnabled = it })
          }

          OutlinedTextField(
            value = timeIst,
            onValueChange = { timeIst = it },
            label = { Text("Preferred Notification Time (HH:MM IST)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )

          Button(
            onClick = { onSaveNotificationPrefs(dailyEnabled, announcementsEnabled, timeIst.trim()) },
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text("Save Notification Settings")
          }
        }
      }
    }

    item {
      Text("License Redemption History (${uiState.licenseHistory.size})", style = MaterialTheme.typography.titleMedium)
    }
    if (uiState.licenseHistory.isEmpty()) {
      item { Text("No licenses redeemed yet.", style = MaterialTheme.typography.bodyMedium) }
    } else {
      items(uiState.licenseHistory, key = { it.id }) { item ->
        Card(modifier = Modifier.fillMaxWidth()) {
          Row(
            modifier = Modifier.fillMaxWidth().padding(14.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
          ) {
            Column {
              Text(item.codeMasked, fontWeight = FontWeight.SemiBold)
              Text("Redeemed: ${item.redeemedAt.take(10)}", style = MaterialTheme.typography.bodyMedium)
            }
            Text("+${item.creditsGranted} credits", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
          }
        }
      }
    }

    item {
      Text("Notification History (${uiState.notificationHistory.size})", style = MaterialTheme.typography.titleMedium)
    }
    if (uiState.notificationHistory.isEmpty()) {
      item { Text("No notifications received yet.", style = MaterialTheme.typography.bodyMedium) }
    } else {
      items(uiState.notificationHistory, key = { it.id }) { notif ->
        Card(modifier = Modifier.fillMaxWidth()) {
          Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(notif.title, fontWeight = FontWeight.SemiBold)
            Text(notif.body, style = MaterialTheme.typography.bodyMedium)
            Text("${notif.notificationType} · ${notif.createdAt.take(16)}", style = MaterialTheme.typography.labelMedium)
          }
        }
      }
    }

    item {
      Spacer(Modifier.height(6.dp))
      OutlinedButton(
        onClick = onLogout,
        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
        modifier = Modifier.fillMaxWidth(),
      ) {
        Text("Log Out")
      }
    }
  }
}
