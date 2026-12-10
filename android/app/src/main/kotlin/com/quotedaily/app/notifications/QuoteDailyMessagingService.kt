package com.quotedaily.app.notifications

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import com.quotedaily.app.QuoteDailyApp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class QuoteDailyMessagingService : FirebaseMessagingService() {
  override fun onNewToken(token: String) {
    super.onNewToken(token)
    val app = application as? QuoteDailyApp ?: return
    CoroutineScope(Dispatchers.IO).launch {
      app.repository.syncFcmToken(token)
    }
  }

  override fun onMessageReceived(message: RemoteMessage) {
    super.onMessageReceived(message)
    val title = message.notification?.title ?: message.data["title"] ?: "QuoteDaily"
    val body = message.notification?.body ?: message.data["body"] ?: "Today's quotations are ready."
    NotificationHelper.showNotification(applicationContext, title, body)
  }
}
