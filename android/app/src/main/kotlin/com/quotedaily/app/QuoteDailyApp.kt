package com.quotedaily.app

import android.app.Application
import com.quotedaily.app.data.preferences.SessionPreferences
import com.quotedaily.app.data.remote.ApiClientFactory
import com.quotedaily.app.data.repository.QuoteDailyRepository
import com.quotedaily.app.notifications.NotificationHelper

class QuoteDailyApp : Application() {
  lateinit var sessionPreferences: SessionPreferences
    private set
  lateinit var repository: QuoteDailyRepository
    private set

  override fun onCreate() {
    super.onCreate()
    NotificationHelper.ensureChannel(this)
    sessionPreferences = SessionPreferences(this)
    val apiClientFactory = ApiClientFactory(sessionPreferences)
    repository = QuoteDailyRepository(sessionPreferences, apiClientFactory)
  }
}
