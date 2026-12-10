package com.quotedaily.app.data.preferences

import android.content.Context
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.quotedaily.app.BuildConfig
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "quotedaily_session")

data class SessionData(
  val token: String = "",
  val email: String = "",
  val fullName: String = "",
  val apiBaseUrl: String = BuildConfig.DEFAULT_API_BASE_URL,
  val fcmToken: String = "",
)

class SessionPreferences(private val context: Context) {
  private object Keys {
    val TOKEN = stringPreferencesKey("auth_token")
    val EMAIL = stringPreferencesKey("user_email")
    val FULL_NAME = stringPreferencesKey("user_full_name")
    val API_BASE_URL = stringPreferencesKey("api_base_url")
    val FCM_TOKEN = stringPreferencesKey("fcm_token")
  }

  val sessionFlow: Flow<SessionData> = context.dataStore.data.map { prefs: Preferences ->
    SessionData(
      token = prefs[Keys.TOKEN].orEmpty(),
      email = prefs[Keys.EMAIL].orEmpty(),
      fullName = prefs[Keys.FULL_NAME].orEmpty(),
      apiBaseUrl = prefs[Keys.API_BASE_URL].orEmpty().ifBlank { BuildConfig.DEFAULT_API_BASE_URL },
      fcmToken = prefs[Keys.FCM_TOKEN].orEmpty(),
    )
  }

  suspend fun currentSession(): SessionData = sessionFlow.first()

  suspend fun saveAuth(token: String, email: String, fullName: String) {
    context.dataStore.edit { prefs ->
      prefs[Keys.TOKEN] = token
      prefs[Keys.EMAIL] = email
      prefs[Keys.FULL_NAME] = fullName
    }
  }

  suspend fun updateApiBaseUrl(url: String) {
    val normalized = url.trim().let { if (it.endsWith("/")) it else "$it/" }
    context.dataStore.edit { prefs ->
      prefs[Keys.API_BASE_URL] = normalized
    }
  }

  suspend fun saveFcmToken(token: String) {
    context.dataStore.edit { prefs ->
      prefs[Keys.FCM_TOKEN] = token
    }
  }

  suspend fun clearAuth() {
    context.dataStore.edit { prefs ->
      prefs.remove(Keys.TOKEN)
      prefs.remove(Keys.EMAIL)
      prefs.remove(Keys.FULL_NAME)
    }
  }
}
